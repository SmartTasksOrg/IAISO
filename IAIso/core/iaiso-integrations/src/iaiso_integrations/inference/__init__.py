"""Inference-server signals for the governor (battle 3 round 3, GPU-D01): vLLM and llama.cpp Prometheus metrics become
backpressure and token counts, so a governed agent slows down or escalates when the local model server is saturated.

Read-only. Metrics are fetched over plain HTTP from an allowlisted host:port (loopback and private LAN addresses only by
default), with a timeout, a size cap and no redirects. Metric names come from the pinned server docs
(config/b3/corpus_pins.txt): vLLM docs/design/metrics.md and llama.cpp tools/server/README.md."""
from __future__ import annotations

import ipaddress
import math
import re
import threading
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable

from ..core.actions import Action, CheckResult
from ..core.governor import SignalWatch

MAX_BYTES = 2_000_000
MAX_SERIES = 20_000
_LINE = re.compile(r'^([a-zA-Z_:][a-zA-Z0-9_:]*)(\{[^}]*\})?\s+(\S+)(?:\s+-?[0-9]+)?$')


class MetricsError(RuntimeError):
    pass


def parse_prometheus_max(text: str) -> dict[str, float]:
    """{name: max over label sets}: the right aggregate for per-engine gauges such as KV-cache use (B3 verifier F10)."""
    out: dict[str, float] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _LINE.match(line)
        if not m:
            raise MetricsError(f"malformed metrics line: {line[:80]!r}")
        try:
            v = float(m.group(3))
        except ValueError:
            raise MetricsError(f"malformed value: {line[:80]!r}") from None
        if math.isfinite(v):
            out[m.group(1)] = max(out.get(m.group(1), v), v)
    return out


def parse_prometheus(text: str) -> dict[str, float]:
    """Prometheus text format to {name: sum over label sets}. Comments and HELP/TYPE lines are skipped; NaN and
    infinities are dropped; a malformed sample line raises (a corrupted scrape must not read as zero)."""
    if len(text) > MAX_BYTES:
        raise MetricsError("metrics body too large")
    out: dict[str, float] = {}
    n = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _LINE.match(line)
        if not m:
            raise MetricsError(f"malformed metrics line: {line[:80]!r}")
        try:
            v = float(m.group(3))
        except ValueError:
            raise MetricsError(f"malformed value: {line[:80]!r}") from None
        n += 1
        if n > MAX_SERIES:
            raise MetricsError("too many series")
        if math.isfinite(v):
            out[m.group(1)] = out.get(m.group(1), 0.0) + v
    return out


def _host_allowed(host: str, allow_public: bool) -> bool:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host in ("localhost",)
    return allow_public or ip.is_loopback or ip.is_private or ip.is_link_local


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def fetch_metrics(url: str, *, timeout: float = 2.0, allow_public: bool = False) -> dict[str, float]:
    return parse_prometheus(fetch_text(url, timeout=timeout, allow_public=allow_public))


def fetch_text(url: str, *, timeout: float = 2.0, allow_public: bool = False) -> str:
    """The raw metrics text, under the same rules as fetch_metrics (LAN only, no redirects, size cap)."""
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        raise MetricsError("metrics URL must be http(s)://host:port/path without credentials")
    if not _host_allowed(u.hostname, allow_public):
        raise MetricsError(f"host {u.hostname} is not loopback or a private LAN address (set allow_public to override)")
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={"Accept": "text/plain"})
    try:
        with opener.open(req, timeout=timeout) as r:
            if r.status != 200:
                raise MetricsError(f"metrics endpoint returned HTTP {r.status}")
            body = r.read(MAX_BYTES + 1)
    except MetricsError:
        raise
    except Exception as e:
        raise MetricsError(f"cannot read {url}: {type(e).__name__}: {e}") from None
    if len(body) > MAX_BYTES:
        raise MetricsError("metrics body too large")
    return body.decode("utf-8", errors="replace")


_default_fetch_text = fetch_text   # InferenceMonitor's keyword parameter of the same name shadows it


@dataclass(frozen=True)
class ServerProfile:
    name: str
    running: str
    waiting: str | None
    kv_usage: str | None         # 0..1 fraction
    prompt_tokens: str
    generated_tokens: str


VLLM = ServerProfile("vllm", "vllm:num_requests_running", "vllm:num_requests_waiting", "vllm:kv_cache_usage_perc",
                     "vllm:prompt_tokens_total", "vllm:generation_tokens_total")
LLAMACPP = ServerProfile("llama.cpp", "llamacpp:requests_processing", "llamacpp:requests_deferred", None,
                         "llamacpp:prompt_tokens_total", "llamacpp:tokens_predicted_total")


@dataclass(frozen=True)
class InferenceReading:
    server: str
    running: float
    waiting: float | None
    kv_usage: float | None
    prompt_tokens_delta: float
    generated_tokens_delta: float


class InferenceMonitor:
    """Polls one model server. The first poll sets the token baseline (deltas 0). A failed poll is raised and the
    server's signal goes stale, so watched actions lock until metrics return (fail closed). A counter that goes down
    (server restart) re-baselines and is reported, not turned into negative tokens."""

    def __init__(self, url: str, profile: ServerProfile, *, signals: SignalWatch | None = None, signal: str | None = None,
                 fetch: Callable[[str], dict[str, float]] | None = None, fetch_text: Callable[[str], str] | None = None,
                 allow_public: bool = False):
        """fetch_text (default: the LAN-only fetch) returns the metrics text: counters and queue gauges are summed over
        label sets, the KV-cache gauge is the busiest engine's (max). fetch (summed dict) is kept for callers that
        already aggregate."""
        self.url, self.profile, self.signals = url, profile, signals
        self.signal = signal or f"inference.{profile.name.replace('.', '')}"
        self._fetch = fetch
        self._fetch_text = fetch_text or (lambda u: _default_fetch_text(u, allow_public=allow_public))
        self._base: tuple[float, float] | None = None
        self.latest: InferenceReading | None = None
        self.restarts = 0
        self._lock = threading.Lock()
        if signals is not None:
            signals.watch(self.signal)

    def poll(self) -> InferenceReading:
        if self._fetch is not None:
            m = self._fetch(self.url)
            peak = m
        else:
            text = self._fetch_text(self.url)
            m, peak = parse_prometheus(text), parse_prometheus_max(text)
        p = self.profile
        if p.running not in m or p.prompt_tokens not in m or p.generated_tokens not in m:
            missing = [k for k in (p.running, p.prompt_tokens, p.generated_tokens) if k not in m]
            raise MetricsError(f"{p.name} metrics missing {missing} (is the metrics endpoint enabled?)")
        with self._lock:
            pt, gt = m[p.prompt_tokens], m[p.generated_tokens]
            dp = dg = 0.0
            if self._base is not None:
                if pt < self._base[0] or gt < self._base[1]:
                    self.restarts += 1
                else:
                    dp, dg = pt - self._base[0], gt - self._base[1]
            self._base = (pt, gt)
            r = InferenceReading(p.name, m[p.running], m.get(p.waiting) if p.waiting else None,
                                 peak.get(p.kv_usage) if p.kv_usage else None, dp, dg)
            self.latest = r
        if self.signals is not None:
            self.signals.touch(self.signal)
        return r


def backpressure_check(monitor: InferenceMonitor, *, max_waiting: float = 8.0, kv_escalate: float = 0.95):
    """Risk from the server's queue and KV-cache use; a full KV cache (>= kv_escalate) is an intervention point."""

    def inference_backpressure(action: Action) -> CheckResult:
        r = monitor.latest
        if r is None:
            return CheckResult()
        risk, why, esc = 0.0, [], False
        if r.waiting is not None and max_waiting > 0:
            risk = max(risk, min(1.0, r.waiting / max_waiting))
            if r.waiting >= max_waiting:
                why.append(f"{r.server}: {r.waiting:.0f} requests waiting")
        if r.kv_usage is not None:
            risk = max(risk, max(0.0, (r.kv_usage - 0.7) / 0.3))
            if r.kv_usage >= kv_escalate:
                esc = True
                why.append(f"{r.server}: KV cache {r.kv_usage:.0%} full")
        return CheckResult(False, "; ".join(why), min(1.0, risk), esc)
    return inference_backpressure


__all__ = ["MetricsError", "parse_prometheus", "parse_prometheus_max", "fetch_metrics", "fetch_text", "ServerProfile", "VLLM", "LLAMACPP", "InferenceReading",
           "InferenceMonitor", "backpressure_check"]
