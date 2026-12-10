"""GPU monitor: energy accounting, per-process attribution and governor checks (battle 3 round 3, GPU-D01).

Energy quality is explicit on every reading:
  "counter"     cumulative energy counter (nvmlDeviceGetTotalEnergyConsumption; Volta and later)
  "estimated"   trapezoid integral of power samples (GPUs without the counter, such as Pascal's GTX 1080 Ti); its error
                grows with the poll interval and with bursty load, so poll at 1 s or faster
Per-process energy is an attribution, not a measurement: a device's energy in a window is split by each process's
share of SM utilisation in that window. Processes with no SM sample get no share. When no process reports
utilisation the window's energy stays unattributed (it is never spread evenly).
A failed poll is raised to the caller and the GPU's signal goes stale, so a SignalWatch locks governed actions until
readings return (fail closed). The other GPUs are still read in that poll (GPU-D05).
An estimate is never integrated across a gap longer than max_estimate_gap_s (sleep, a stalled loop): that window is
reported with quality "gap" and 0 J, and counted in `gaps` (GPU-D04). A real energy counter is trusted across gaps."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Iterable

from ..core.actions import Action, CheckResult
from ..core.governor import SignalWatch
from .backends import GpuBackend, GpuDevice, GpuSample


@dataclass(frozen=True)
class GpuReading:
    index: int
    uuid: str
    label: str                    # measured | simulated | replayed (the backend's)
    energy_quality: str           # counter | estimated | gap (estimate refused) | none (first sample)
    window_s: float
    delta_j: float
    total_j: float
    power_w: float | None
    temp_c: int | None
    util_gpu: int | None
    attributed_j: dict[int, float] = field(default_factory=dict)   # pid -> joules in this window (estimate)


class GpuMonitor:
    def __init__(self, backend: GpuBackend, signals: SignalWatch | None = None, signal_prefix: str | None = None,
                 max_estimate_gap_s: float = 10.0):
        self.backend, self.signals = backend, signals
        self.prefix = signal_prefix or getattr(backend, "signal_prefix", None) or "gpu"
        self.max_gap, self.gaps = max_estimate_gap_s, 0
        self.devices: dict[int, GpuDevice] = {d.index: d for d in backend.devices()}
        self._last: dict[int, GpuSample] = {}
        self._total_j: dict[int, float] = {i: 0.0 for i in self.devices}
        self._pid_j: dict[int, float] = {}
        self.latest: dict[int, GpuReading] = {}
        self._lock = threading.Lock()
        if signals is not None:
            names = [self.signal_name(i) for i in self.devices]
            taken = [n for n in names if signals.watching(n)]
            if taken:   # GPU-D06: a second monitor touching the same names would keep a dead GPU looking fresh
                raise ValueError(f"signals {taken} are already watched; give this monitor its own signal_prefix")
            signals.watch(*names)

    def signal_name(self, index: int) -> str:
        return f"{self.prefix}.{index}"

    def poll(self) -> list[GpuReading]:
        out, errors = [], []
        with self._lock:
            for i, dev in self.devices.items():
                try:
                    out.append(self._poll_one(i, dev))
                except Exception as e:          # this GPU's signal is not touched and goes stale
                    errors.append(e)
        if errors:   # the first failure keeps its type (NvmlError, EOFError, ...); the others ride along as notes
            first = errors[0]
            if len(errors) > 1 and hasattr(first, "add_note"):
                first.add_note("also failed: " + "; ".join(f"{type(e).__name__}: {e}" for e in errors[1:]))
            raise first
        return out

    def _poll_one(self, i: int, dev: GpuDevice) -> GpuReading:
        s = self.backend.sample(i)
        prev = self._last.get(i)
        quality, delta = "none", 0.0
        if prev is not None:
            dt = s.t - prev.t
            if dt < 0:
                raise ValueError(f"GPU {i}: sample time went backwards")
            if s.energy_mj is not None and prev.energy_mj is not None:
                if s.energy_mj < prev.energy_mj:
                    raise ValueError(f"GPU {i}: energy counter went backwards (driver reload?)")
                delta, quality = (s.energy_mj - prev.energy_mj) / 1000.0, "counter"
            elif s.power_mw is not None and prev.power_mw is not None:
                if dt > self.max_gap:
                    delta, quality = 0.0, "gap"
                    self.gaps += 1
                else:
                    delta, quality = (s.power_mw + prev.power_mw) / 2.0 / 1000.0 * dt, "estimated"
            else:
                raise ValueError(f"GPU {i}: no energy counter and no power reading")
            window = dt
        else:
            window = 0.0
        self._last[i] = s
        self._total_j[i] += delta
        attributed: dict[int, float] = {}
        sm = {p.pid: p.sm_util for p in s.processes if p.sm_util}
        tot = sum(sm.values())
        if delta > 0 and tot > 0:
            for pid, u in sm.items():
                attributed[pid] = delta * u / tot
                self._pid_j[pid] = self._pid_j.get(pid, 0.0) + attributed[pid]
        r = GpuReading(i, dev.uuid, self.backend.label, quality, window, delta, self._total_j[i],
                       None if s.power_mw is None else s.power_mw / 1000.0, s.temp_c, s.util_gpu, attributed)
        self.latest[i] = r
        if self.signals is not None:
            self.signals.touch(self.signal_name(i))
        return r

    def total_j(self, index: int | None = None) -> float:
        with self._lock:
            return sum(self._total_j.values()) if index is None else self._total_j[index]

    def attributed_j(self, pids: Iterable[int]) -> float:
        with self._lock:
            return sum(self._pid_j.get(p, 0.0) for p in pids)

    def label(self) -> str:
        return self.backend.label


# ---------------------------------------------------------------------- checks for ActionGovernor
def thermal_power_check(monitor: GpuMonitor, max_temp_c: int = 85, power_fraction: float = 0.95):
    """Risk rises as any GPU nears max_temp_c or its power limit; at or above max_temp_c a person must approve the
    action (intervention point). Metadata only: it never changes the GPU."""

    def gpu_thermal_power(action: Action) -> CheckResult:
        risk, why, escalate = 0.0, [], False
        for i, r in monitor.latest.items():
            dev = monitor.devices[i]
            if r.temp_c is not None:
                if r.temp_c >= max_temp_c:
                    escalate = True
                    why.append(f"GPU {i} at {r.temp_c} C (limit {max_temp_c} C)")
                risk = max(risk, max(0.0, (r.temp_c - (max_temp_c - 15)) / 15.0))
            if r.power_w is not None and dev.default_power_limit_mw:
                frac = r.power_w * 1000.0 / dev.default_power_limit_mw
                if frac >= power_fraction:
                    why.append(f"GPU {i} at {frac:.0%} of its power limit")
                risk = max(risk, max(0.0, (frac - 0.7) / 0.3))
        return CheckResult(False, "; ".join(why), min(1.0, risk), escalate)
    return gpu_thermal_power


def energy_budget_check(monitor: GpuMonitor, budget_j: float, pids: Iterable[int] | None = None):
    """Deny once the governed workload has used budget_j joules: the attributed energy of `pids` when given (an
    estimate), otherwise every monitored GPU's total. Risk ramps from 80% of the budget."""
    if budget_j <= 0:
        raise ValueError("budget_j must be positive")
    pid_list = list(pids) if pids is not None else None

    def gpu_energy_budget(action: Action) -> CheckResult:
        used = monitor.attributed_j(pid_list) if pid_list is not None else monitor.total_j()
        frac = used / budget_j
        if frac >= 1.0:
            return CheckResult(True, f"GPU energy budget spent: {used:.1f} J of {budget_j:.1f} J ({monitor.label()})", 1.0)
        return CheckResult(False, "", max(0.0, (frac - 0.8) / 0.2))
    return gpu_energy_budget
