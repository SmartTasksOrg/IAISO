"""NVIDIA dcgm-exporter metrics with Kubernetes pod labels (K8S-D01): per-pod GPU energy, power, temperature.

Metric names, both generations (pinned dcgm-exporter etc/default-counters.csv uses the new names):
  energy       DCGM_FI_DEV_GPU_ENERGY_JOULES_TOTAL (J)      | DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION (mJ, older)
  power        DCGM_FI_DEV_BOARD_POWER_WATTS (W)            | DCGM_FI_DEV_POWER_USAGE (W, older)
  temperature  DCGM_FI_DEV_GPU_TEMP_CELSIUS                 | DCGM_FI_DEV_GPU_TEMP (older)
  utilisation  DCGM_FI_DEV_GPU_UTIL_RATIO (0..1)            | DCGM_FI_DEV_GPU_UTIL (%, older)
Pod attribution comes from the exporter's own pod/namespace/container labels (its Kubernetes mapping must be on);
a GPU with no pod label is reported as unassigned. Energy is per physical GPU: a GPU shared by several pods
(time-slicing) is not split here, and such GPUs are flagged shared. Read-only, LAN-only fetch."""
from __future__ import annotations

import math
import re
import threading
from dataclasses import dataclass, field
from typing import Callable

from ..core.governor import SignalWatch
from ..inference import MetricsError, fetch_text

_SAMPLE = re.compile(r'^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{(.*)\})?\s+(\S+)(?:\s+-?[0-9]+)?$')
_LABEL = re.compile(r'\s*([a-zA-Z_][a-zA-Z0-9_]*)="((?:[^"\\]|\\.)*)"\s*(,|$)')
MAX_SERIES = 50_000

ENERGY = (("DCGM_FI_DEV_GPU_ENERGY_JOULES_TOTAL", 1.0), ("DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION", 0.001))
POWER = (("DCGM_FI_DEV_BOARD_POWER_WATTS", 1.0), ("DCGM_FI_DEV_POWER_USAGE", 1.0))
TEMP = (("DCGM_FI_DEV_GPU_TEMP_CELSIUS", 1.0), ("DCGM_FI_DEV_GPU_TEMP", 1.0))
UTIL = (("DCGM_FI_DEV_GPU_UTIL_RATIO", 1.0), ("DCGM_FI_DEV_GPU_UTIL", 0.01))


def parse_series(text: str) -> list[tuple[str, dict[str, str], float]]:
    """Prometheus text format with labels kept. Malformed sample lines raise MetricsError."""
    out = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _SAMPLE.match(line)
        if not m:
            raise MetricsError(f"malformed metrics line: {line[:80]!r}")
        labels: dict[str, str] = {}
        body = m.group(2) or ""
        pos = 0
        while pos < len(body):
            lm = _LABEL.match(body, pos)
            if not lm:
                raise MetricsError(f"malformed labels: {line[:80]!r}")
            labels[lm.group(1)] = lm.group(2).replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")
            pos = lm.end()
        try:
            v = float(m.group(3))
        except ValueError:
            raise MetricsError(f"malformed value: {line[:80]!r}") from None
        if math.isfinite(v):
            out.append((m.group(1), labels, v))
        if len(out) > MAX_SERIES:
            raise MetricsError("too many series")
    return out


@dataclass
class DcgmGpu:
    gpu: str                       # the exporter's gpu label (index)
    uuid: str
    model: str
    hostname: str
    pods: list[str] = field(default_factory=list)   # namespace/pod
    energy_j: float | None = None
    power_w: float | None = None
    temp_c: float | None = None
    util: float | None = None      # 0..1

    @property
    def shared(self) -> bool:
        return len(self.pods) > 1


def _pick(series, names) -> dict[tuple, tuple[float, dict]]:
    for name, scale in names:
        found = {}
        for n, labels, v in series:
            if n == name:
                key = (labels.get("Hostname", ""), labels.get("UUID", labels.get("gpu", "")))
                found.setdefault(key, []).append((v * scale, labels))
        if found:
            return found
    return {}


def gpus_from(series) -> list[DcgmGpu]:
    out: dict[tuple, DcgmGpu] = {}
    for metric, attr in ((ENERGY, "energy_j"), (POWER, "power_w"), (TEMP, "temp_c"), (UTIL, "util")):
        for key, rows in _pick(series, metric).items():
            v, lab = rows[0]
            g = out.setdefault(key, DcgmGpu(lab.get("gpu", ""), lab.get("UUID", ""), lab.get("modelName", ""),
                                            lab.get("Hostname", "")))
            setattr(g, attr, v)
            for _v, l in rows:
                if l.get("pod"):
                    p = f"{l.get('namespace', '')}/{l['pod']}"
                    if p not in g.pods:
                        g.pods.append(p)
    return sorted(out.values(), key=lambda g: (g.hostname, g.gpu))


class DcgmMonitor:
    """Polls a dcgm-exporter endpoint. Per-pod energy accumulates from each GPU's energy counter deltas, credited to
    the GPU's single pod; GPUs shared by several pods credit nothing and are listed in `shared` (no guessing)."""

    def __init__(self, url: str, *, signals: SignalWatch | None = None, signal: str = "dcgm",
                 fetch: Callable[[str], str] | None = None, allow_public: bool = False):
        self.url, self.signals, self.signal = url, signals, signal
        self._fetch = fetch or (lambda u: fetch_text(u, allow_public=allow_public))
        self._last: dict[str, float] = {}
        self.pod_j: dict[str, float] = {}
        self.shared: set[str] = set()
        self.latest: list[DcgmGpu] = []
        self._lock = threading.Lock()
        if signals is not None:
            signals.watch(signal)

    def poll(self) -> list[DcgmGpu]:
        gpus = gpus_from(parse_series(self._fetch(self.url)))
        if not gpus:
            raise MetricsError("no DCGM GPU metrics found (is dcgm-exporter running with its default counters?)")
        with self._lock:
            for g in gpus:
                key = g.uuid or f"{g.hostname}/{g.gpu}"
                if g.energy_j is None:
                    continue
                prev = self._last.get(key)
                self._last[key] = g.energy_j
                if prev is None or g.energy_j < prev:     # first sample, or the driver reloaded: re-baseline
                    continue
                if g.shared:
                    self.shared.add(key)
                elif g.pods:
                    self.pod_j[g.pods[0]] = self.pod_j.get(g.pods[0], 0.0) + (g.energy_j - prev)
            self.latest = gpus
        if self.signals is not None:
            self.signals.touch(self.signal)
        return gpus
