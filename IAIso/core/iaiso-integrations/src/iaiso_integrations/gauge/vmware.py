"""VMware vSphere adapter for the Pressure Gauge (battle 4 round 5, B4-VM-D01..D03): Broadcom's virtualisation layer.

Input: govmomi's EntityMetric JSON, as `govc metric.sample -json` prints it: a list (or {"sample": [...]}) of
    {"entity": {"Type": "VirtualMachine", "Value": "vm-42"}, "sampleInfo": [{"timestamp": ..., "interval": 20}, ...],
     "value": [{"name": "cpu.ready.summation", "unit": "millisecond", "instance": "", "value": [..]}, ...]}
Only the latest sample of each series is used, with the interval of the matching sampleInfo entry.

Counters (units from the ESX counter catalogue; placeholders for thresholds, B4-IPG-Q01):
    cpu.ready.summation        ms ready-but-not-running in the interval -> occupancy of interval*1000*vCPUs (aggregate)
                               or interval*1000 (one vCPU instance); low 0.05, high 0.20
    cpu.usage.average          percent in hundredths (govmomi divides by 100 to print) -> occupancy of 10000
    mem.vmmemctl.average       KB ballooned -> state none 0 / ballooning 0.7
    disk.maxTotalLatency.latest ms -> occupancy of 100 ms, low 0.2, high 0.5
    net.droppedRx/Tx.summation packets in the interval -> rate over that interval, scale 10/s
Captured JSON is "replayed" (default). No live vCenter reader here (B4-VM-D01: deferred).
"""
from __future__ import annotations

import re
from typing import Any

from iaiso_integrations.gauge import AdapterReading, finite, strict_input

__all__ = ["vsphere_signals", "COUNTERS"]

COUNTERS = ("cpu.ready.summation", "cpu.usage.average", "mem.vmmemctl.average", "disk.maxTotalLatency.latest",
            "net.droppedRx.summation", "net.droppedTx.summation")
_SAFE = re.compile(r"[A-Za-z0-9_.:-]{1,80}")


def _entity_id(e: Any) -> str | None:
    if isinstance(e, dict):
        t, v = e.get("Type", e.get("type")), e.get("Value", e.get("value"))
        if isinstance(t, str) and isinstance(v, str) and _SAFE.fullmatch(t) and _SAFE.fullmatch(v):
            return f"{t}.{v}"
    return None


def _interval(info: Any) -> float | None:
    if isinstance(info, list) and info:
        last = info[-1]
        if isinstance(last, dict):
            iv = last.get("interval", last.get("Interval"))
            if finite(iv) and iv > 0:                                         # B4-VER-M6: no OverflowError
                return float(iv)
    return None


@strict_input
def vsphere_signals(samples: Any, ts: float, vcpus: dict[str, int] | None = None, provenance: str = "replayed") -> AdapterReading:
    """Signals from EntityMetric JSON (already parsed). vcpus: entity id -> vCPU count, for the cpu.ready aggregate.
    Malformed parts are listed in `unavailable`; only a wrong-typed `vcpus` raises (ValueError, B4-VER-M6)."""
    out = AdapterReading()
    if vcpus is not None and not isinstance(vcpus, dict):
        raise ValueError("vcpus must map entity ids to vCPU counts")
    if isinstance(samples, dict):
        samples = samples.get("sample", samples.get("Sample"))
    if not isinstance(samples, list):
        out.unavailable["vsphere"] = "expected a list of EntityMetric objects"
        return out
    for em in samples:
        eid = _entity_id(em.get("entity") if isinstance(em, dict) else None)
        if eid is None:
            out.unavailable["vsphere.entity"] = "entity without a safe Type/Value"
            continue
        interval = _interval(em.get("sampleInfo"))
        base = f"vsphere.{eid}"
        series = em.get("value") if isinstance(em.get("value"), list) else []
        ready_instances: list[tuple[str, int]] = []
        for s in series:
            if not isinstance(s, dict) or s.get("name") not in COUNTERS:
                continue
            vals = s.get("value")
            if not (isinstance(vals, list) and vals and isinstance(vals[-1], int) and not isinstance(vals[-1], bool)
                    and 0 <= vals[-1] < 2 ** 53):                            # B4-VER-M6: a binary64-exact counter
                out.unavailable[f"{base}.{s.get('name')}"] = "no latest non-negative integer value"
                continue
            v, name, inst = vals[-1], s["name"], s.get("instance") or ""
            if not isinstance(inst, str) or (inst and not _SAFE.fullmatch(inst)):
                out.unavailable[f"{base}.{name}.instance"] = "instance is not a safe name"      # B4-VER-m1
                continue
            sig: dict = {"provenance": provenance, "ts": ts, "layer": "virtualisation", "source": f"{name}[{inst}]"}
            if name == "cpu.ready.summation":
                ready_instances.append((inst, v))
                continue
            if name == "cpu.usage.average" and not inst:
                out.signals.append({**sig, "id": f"{base}.cpu_usage", "class": "occupancy", "value": v, "capacity": 10000,
                                    "unit": "percent/100"})
            elif name == "mem.vmmemctl.average" and not inst:
                out.signals.append({**sig, "id": f"{base}.balloon", "class": "state", "value": "ballooning" if v > 0 else "none",
                                    "states": {"none": 0.0, "ballooning": 0.7}})
            elif name == "disk.maxTotalLatency.latest" and not inst:
                out.signals.append({**sig, "id": f"{base}.disk_latency", "class": "occupancy", "value": v, "capacity": 100,
                                    "low": 0.2, "high": 0.5, "unit": "ms"})
            elif name.startswith("net.dropped") and not inst:
                if interval is None:
                    out.unavailable[f"{base}.{name}"] = "no sample interval"
                    continue
                suffix = "net_dropped_rx" if "Rx" in name else "net_dropped_tx"
                out.signals.append({**sig, "id": f"{base}.{suffix}", "class": "rate", "prev_ts": ts - interval,
                                    "prev_count": 0, "count": v, "width": 64, "scale": 10.0, "unit": "packets/s"})
        if ready_instances:
            if interval is None:
                out.unavailable[f"{base}.cpu_ready"] = "no sample interval"
                continue
            agg = [v for i, v in ready_instances if i == ""]
            n = (vcpus or {}).get(eid)
            if agg and isinstance(n, int) and not isinstance(n, bool) and 0 < n <= 4096:
                value, cap, src = agg[0], interval * 1000.0 * n, f"aggregate over {n} vCPUs"
            else:
                per = [(v, i) for i, v in ready_instances if i != ""]
                if not per:
                    out.unavailable[f"{base}.cpu_ready"] = "aggregate only and vCPU count unknown"
                    continue
                value, inst = max(per)
                cap, src = interval * 1000.0, f"busiest vCPU {inst}"
            out.signals.append({"id": f"{base}.cpu_ready", "class": "occupancy", "provenance": provenance, "ts": ts,
                                "value": value, "capacity": cap, "low": 0.05, "high": 0.20, "unit": "ms",
                                "layer": "virtualisation", "source": src})
    return out
