"""Accelerator contract for the Pressure Gauge (battle 4 round 5, B4-XPU-D01..D04).

Custom AI accelerators (Broadcom XPUs and any other NPU) have no public telemetry documents, so IAIso defines what an
accelerator exporter must provide instead of guessing registers: an **accelerator report**, version 1:

    {"device": "xpu0", "ts": 1765440000.0, "provenance": "measured",
     "energy_uj": "123456789",            # cumulative counter (string or integer), optional
     "utilisation": 0.83,                  # fraction of busy time, optional
     "memory_used": 70e9, "memory_total": 80e9,   # bytes, optional
     "thermal_state": "normal",            # normal | throttled | critical, optional
     "power_capped": false,                # optional
     "temperature_c": 64.0,                # optional, metadata
     "links": {"port0": {"congestion": "4521"}}}   # cumulative congestion events per link, optional

Absent fields are listed unavailable, never zero. NVIDIA and AMD GPUs (`GpuSample` from iaiso_integrations.gpu) are the
first implementers (`report_from_gpu_sample`), so the contract runs on real code paths before custom silicon fills it.
Thresholds and weights are placeholders until calibrated (B4-IPG-Q01).
"""
from __future__ import annotations

import re
from typing import Any

from iaiso_integrations.gauge import AdapterReading, finite, strict_input

__all__ = ["AcceleratorSampler", "report_from_gpu_sample", "PROVENANCE"]

PROVENANCE = ("measured", "simulated", "replayed", "emulated")
THERMAL = {"normal": 0.0, "throttled": 0.7, "critical": 1.0}
_DEV = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
_DEC = re.compile(r"[0-9]{1,20}")


def _num(x: Any) -> bool:
    return finite(x)                       # B4-VER-M6: math.isfinite(10**400) raised OverflowError


def _counter(x: Any) -> int | None:
    if isinstance(x, int) and not isinstance(x, bool) and 0 <= x < 2 ** 64:
        return x
    if isinstance(x, str) and _DEC.fullmatch(x) and int(x) < 2 ** 64:
        return int(x)
    return None


def _lower(claimed: str, ceiling: str) -> str:
    """A report can only lower its own provenance (B4-XPU-D04)."""
    return PROVENANCE[max(PROVENANCE.index(claimed), PROVENANCE.index(ceiling))]


@strict_input
def report_from_gpu_sample(sample: Any, label: str, prefix: str, wall_ts: float) -> dict:
    """An accelerator report from iaiso_integrations.gpu's GpuSample (B4-XPU-D03). wall_ts: wall-clock seconds (the
    sample's own `t` is monotonic)."""
    rep: dict = {"device": f"{prefix}.{sample.index}", "ts": wall_ts, "provenance": label}
    if sample.energy_mj is not None:
        rep["energy_uj"] = str(int(sample.energy_mj) * 1000)
    if sample.util_gpu is not None:
        rep["utilisation"] = sample.util_gpu / 100.0
    if sample.mem_used is not None and sample.mem_total:
        rep["memory_used"], rep["memory_total"] = sample.mem_used, sample.mem_total
    if sample.temp_c is not None:
        rep["temperature_c"] = float(sample.temp_c)
    return rep


class AcceleratorSampler:
    """Gauge signals from accelerator reports; link congestion rates need the previous report (first one primes).
    ceiling: the most trusted provenance the caller allows for this source ('simulated' for a lab exporter)."""

    def __init__(self, ceiling: str = "measured", mem_low: float = 0.9, mem_high: float = 0.98, link_scale: float = 1000.0):
        if ceiling not in PROVENANCE:
            raise ValueError("unknown provenance ceiling")
        self.ceiling, self.mem_low, self.mem_high, self.link_scale = ceiling, mem_low, mem_high, link_scale
        self._prev: dict[str, tuple[int, float]] = {}

    def sample(self, report: dict) -> AdapterReading:
        out = AdapterReading()
        if not isinstance(report, dict):                                     # B4-VER-M6
            out.unavailable["accelerator"] = "report must be an object"
            return out
        dev, ts, prov = report.get("device"), report.get("ts"), report.get("provenance")
        if not (isinstance(dev, str) and _DEV.fullmatch(dev) and _num(ts) and prov in PROVENANCE):
            out.unavailable["accelerator"] = "report needs device (safe name), ts (number) and a known provenance"
            return out
        p = _lower(prov, self.ceiling)
        base = f"accel.{dev}"

        def sig(suffix: str, **kw: Any) -> None:
            out.signals.append({"id": f"{base}.{suffix}", "provenance": p, "ts": ts, "layer": "accelerator", **kw})

        used, total = report.get("memory_used"), report.get("memory_total")
        if _num(used) and _num(total) and float(total) > 0 and float(used) >= 0:
            sig("memory", **{"class": "occupancy", "value": used, "capacity": total, "low": self.mem_low, "high": self.mem_high, "unit": "bytes"})
        else:
            out.unavailable[f"{base}.memory"] = "memory_used/memory_total missing or invalid"
        u = report.get("utilisation")
        if _num(u) and 0 <= u <= 1:
            sig("utilisation", **{"class": "occupancy", "value": u, "capacity": 1.0, "low": 0.9, "high": 1.0, "weight": 0.5})
        else:
            out.unavailable[f"{base}.utilisation"] = "utilisation missing or outside [0, 1]"
        th = report.get("thermal_state")
        if th is None:
            out.unavailable[f"{base}.thermal"] = "thermal_state not reported"
        else:
            sig("thermal", **{"class": "state", "value": th if isinstance(th, str) else "invalid", "states": THERMAL})
        pc = report.get("power_capped")
        if isinstance(pc, bool):
            sig("power_capped", **{"class": "state", "value": "yes" if pc else "no", "states": {"no": 0.0, "yes": 0.5}})
        else:
            out.unavailable[f"{base}.power_capped"] = "power_capped not reported"
        e = _counter(report.get("energy_uj"))
        if e is not None:
            sig("energy", **{"class": "work", "value": str(e), "unit": "uJ"})
        t = report.get("temperature_c")
        if _num(t):
            sig("temperature", **{"class": "metadata", "value": float(t), "unit": "C"})
        links = report.get("links") or {}
        if not isinstance(links, dict):
            links = {}
            out.unavailable[f"{base}.links"] = "links must be an object"
        bad_names = [n for n in links if not (isinstance(n, str) and _DEV.fullmatch(n))]
        if bad_names:                                                        # B4-VER-M6 / m1: reported, not dropped
            out.unavailable[f"{base}.links"] = f"{len(bad_names)} link name(s) not safe names"
        for name, l in sorted((n, v) for n, v in links.items() if n not in bad_names):
            sid = f"{base}.link.{name}.congestion"
            c = _counter(l.get("congestion")) if isinstance(l, dict) else None
            if c is None:
                out.unavailable[sid] = "congestion counter missing or invalid"
                self._prev.pop(sid, None)
                continue
            prev = self._prev.get(sid)
            self._prev[sid] = (c, ts)
            if prev is None:
                out.unavailable[sid] = "priming: first report"
                continue
            sig(f"link.{name}.congestion", **{"class": "rate", "prev_ts": prev[1], "prev_count": str(prev[0]), "count": str(c),
                                              "width": 64, "scale": self.link_scale, "unit": "events/s"})
        return out
