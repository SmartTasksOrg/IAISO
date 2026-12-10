"""GPU backends: NVML (real), simulated (labelled) and replayed (labelled). Battle 3 round 3, GPU-D01.

Every backend says what its readings are: `label` is "measured", "simulated" or "replayed". A backend never fills a
missing value with a guess: an optional reading it cannot get is None, and a failed energy or power read raises, so
the monitor fails closed."""
from __future__ import annotations

import csv
import math
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from . import nvml as _nvml


@dataclass(frozen=True)
class GpuDevice:
    index: int
    uuid: str
    name: str
    energy_counter: bool                       # nvmlDeviceGetTotalEnergyConsumption works (Volta and later)
    power_limit_range_mw: tuple[int, int] | None
    default_power_limit_mw: int | None
    mig_enabled: bool | None                   # None = not supported (consumer GPUs)


@dataclass(frozen=True)
class GpuProcess:
    pid: int
    sm_util: int | None                        # % of SM time in the last sample window, None = not reported
    used_memory: int | None                    # bytes; None under WDDM (Windows) or when not reported
    gpu_instance: int | None = None            # MIG instance ids, None when MIG is off
    compute_instance: int | None = None


@dataclass(frozen=True)
class GpuSample:
    index: int
    t: float                                   # monotonic seconds
    energy_mj: int | None                      # cumulative millijoules, None without an energy counter
    power_mw: int | None
    temp_c: int | None = None
    util_gpu: int | None = None
    mem_used: int | None = None
    mem_total: int | None = None
    processes: tuple[GpuProcess, ...] = ()


class GpuBackend(Protocol):
    label: str
    signal_prefix: str          # GPU-D06: names this backend's signals (gpu.<i> for NVIDIA, amdgpu.<i> for AMD)

    def devices(self) -> list[GpuDevice]: ...
    def sample(self, index: int) -> GpuSample: ...
    def power_limit_mw(self, index: int) -> int: ...
    def set_power_limit_mw(self, index: int, mw: int) -> None: ...
    def close(self) -> None: ...


def _opt(fn: Callable, *a):
    """Optional NVML reading: NOT_SUPPORTED / NO_PERMISSION become None; other errors propagate."""
    try:
        return fn(*a)
    except _nvml.NvmlError as e:
        if e.code in (_nvml.ERROR_NOT_SUPPORTED, _nvml.ERROR_NO_PERMISSION, _nvml.ERROR_NOT_FOUND):
            return None
        raise


class NvmlBackend:
    """Reads NVIDIA GPUs through NVML. `indices` limits which GPUs are used (None = all)."""

    def __init__(self, lib_path: str | None = None, indices: list[int] | None = None,
                 clock: Callable[[], float] = time.monotonic):
        self.nv = _nvml.Nvml(lib_path)
        self.label, self.clock = self.nv.label, clock
        self.signal_prefix = "gpu"
        n = self.nv.count()
        self._idx = [i for i in (indices if indices is not None else range(n)) if 0 <= i < n]
        if not self._idx:
            self.nv.close()
            raise _nvml.NvmlError("devices", _nvml.ERROR_NOT_FOUND, "no GPU visible")
        self._h = {i: self.nv.handle(i) for i in self._idx}
        self._last_util_us: dict[int, int] = {}

    def devices(self) -> list[GpuDevice]:
        out = []
        for i in self._idx:
            h = self._h[i]
            mig = _opt(self.nv.mig_mode, h)
            out.append(GpuDevice(i, self.nv.uuid(h), self.nv.name(h), _opt(self.nv.total_energy_mj, h) is not None,
                                 _opt(self.nv.power_limit_constraints_mw, h), _opt(self.nv.default_power_limit_mw, h),
                                 None if mig is None else bool(mig[0])))
        return out

    def sample(self, index: int) -> GpuSample:
        h = self._h[index]
        t = self.clock()
        energy = _opt(self.nv.total_energy_mj, h)
        power = _opt(self.nv.power_mw, h)
        if energy is None and power is None:
            raise _nvml.NvmlError("sample", _nvml.ERROR_NOT_SUPPORTED, f"GPU {index} reports neither energy nor power")
        util = _opt(self.nv.utilization, h)
        mem = _opt(self.nv.memory, h)
        procs = {p.pid: p for p in (_opt(self.nv.compute_processes, h) or [])}
        since = self._last_util_us.get(index, 0)
        samples = _opt(self.nv.process_utilization, h, since) or []
        sm: dict[int, int] = {}
        for s in samples:
            sm[s.pid] = max(sm.get(s.pid, 0), s.smUtil)
            self._last_util_us[index] = max(self._last_util_us.get(index, 0), s.timeStamp)
        rows = []
        for pid in sorted(set(procs) | set(sm)):
            p = procs.get(pid)
            used = None if p is None or p.usedGpuMemory == _nvml.VALUE_NOT_AVAILABLE else int(p.usedGpuMemory)
            gi = None if p is None or p.gpuInstanceId == _nvml.NO_INSTANCE else int(p.gpuInstanceId)
            ci = None if p is None or p.computeInstanceId == _nvml.NO_INSTANCE else int(p.computeInstanceId)
            rows.append(GpuProcess(pid, sm.get(pid), used, gi, ci))
        return GpuSample(index, t, energy, power, _opt(self.nv.temperature_c, h), util[0] if util else None,
                         mem[0] if mem else None, mem[1] if mem else None, tuple(rows))

    def power_limit_mw(self, index: int) -> int:
        return self.nv.power_limit_mw(self._h[index])

    def set_power_limit_mw(self, index: int, mw: int) -> None:
        self.nv.set_power_limit_mw(self._h[index], mw)

    def close(self) -> None:
        self.nv.close()


@dataclass
class _SimGpu:
    dev: GpuDevice
    limit_mw: int
    idle_mw: int
    energy_mj: float = 0.0
    last_t: float | None = None
    load: float = 0.0
    pids: dict = field(default_factory=dict)


class SimulatedBackend:
    """Deterministic simulated GPUs for tests, demos and CI. Readings are labelled "simulated"; nothing pretends to be a
    measurement. set_load(index, 0..1, pids={pid: share}) drives power between idle and the current limit."""

    label = "simulated"
    signal_prefix = "gpu"
    PRESETS = {   # name: (energy counter, (min, max) limit mW, default mW, idle mW) - public board-power figures, rounded
        "Quadro RTX 8000": (True, (125000, 260000), 260000, 20000),
        "RTX A4500": (True, (100000, 200000), 200000, 15000),
        "GeForce RTX 3090": (True, (100000, 350000), 350000, 25000),
        "GeForce GTX 1080 Ti": (False, (125000, 300000), 250000, 15000),
    }

    def __init__(self, names: list[str] | None = None, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        names = names or ["Quadro RTX 8000"]
        self._g: list[_SimGpu] = []
        for i, n in enumerate(names):
            ec, rng, dflt, idle = self.PRESETS[n]
            self._g.append(_SimGpu(GpuDevice(i, f"GPU-sim-{i:04d}", n, ec, rng, dflt, None), dflt, idle))

    def devices(self) -> list[GpuDevice]:
        return [g.dev for g in self._g]

    def set_load(self, index: int, load: float, pids: dict[int, float] | None = None) -> None:
        g = self._g[index]
        self._advance(g, self.clock())
        g.load, g.pids = max(0.0, min(1.0, load)), dict(pids or {})

    def _power(self, g: _SimGpu) -> float:
        return g.idle_mw + (g.limit_mw - g.idle_mw) * g.load

    def _advance(self, g: _SimGpu, t: float) -> None:
        if g.last_t is not None and t > g.last_t:
            g.energy_mj += self._power(g) * (t - g.last_t)   # mW * s = mJ
        g.last_t = t

    def sample(self, index: int) -> GpuSample:
        g = self._g[index]
        t = self.clock()
        self._advance(g, t)
        procs = tuple(GpuProcess(pid, int(round(100 * g.load * share)), 1 << 30) for pid, share in sorted(g.pids.items()))
        return GpuSample(index, t, int(g.energy_mj) if g.dev.energy_counter else None, int(self._power(g)), 40 + int(40 * g.load),
                         int(100 * g.load), (8 << 30) if g.load else 0, 48 << 30, procs)

    def power_limit_mw(self, index: int) -> int:
        return self._g[index].limit_mw

    def set_power_limit_mw(self, index: int, mw: int) -> None:
        g = self._g[index]
        lo, hi = g.dev.power_limit_range_mw
        if not lo <= mw <= hi:
            raise _nvml.NvmlError("nvmlDeviceSetPowerManagementLimit", 2, "invalid argument")
        self._advance(g, self.clock())
        g.limit_mw = int(mw)

    def close(self) -> None:
        pass


_INT = re.compile(r"^(0|[1-9][0-9]{0,18})$")


class ReplayBackend:
    """Replays a recorded CSV (header: t,index,uuid,name,energy_mj,power_mw,temp_c,util_gpu). Labelled "replayed".
    Strict: integers only (empty = not reported), t must not go backwards per GPU, at most 1,000,000 rows."""

    label = "replayed"
    signal_prefix = "gpu"
    COLS = ["t", "index", "uuid", "name", "energy_mj", "power_mw", "temp_c", "util_gpu"]

    def __init__(self, path: str | Path, clock: Callable[[], float] | None = None):
        self._rows: dict[int, list[GpuSample]] = {}
        self._dev: dict[int, GpuDevice] = {}
        with open(path, newline="", encoding="utf-8") as f:
            r = csv.reader(f)
            head = next(r, None)
            if head != self.COLS:
                raise ValueError(f"replay header must be {','.join(self.COLS)}")
            for n, row in enumerate(r, start=2):
                if n > 1_000_001:
                    raise ValueError("replay trace longer than 1,000,000 rows")
                if len(row) != len(self.COLS):
                    raise ValueError(f"line {n}: expected {len(self.COLS)} columns")
                t = float(row[0])
                if not math.isfinite(t) or t < 0:
                    raise ValueError(f"line {n}: bad time")
                ints = []
                for c in (row[1], row[4], row[5], row[6], row[7]):
                    if c == "":
                        ints.append(None)
                    elif _INT.match(c):
                        ints.append(int(c))
                    else:
                        raise ValueError(f"line {n}: {c!r} is not a non-negative integer")
                idx, energy, power, temp, util = ints
                if idx is None:
                    raise ValueError(f"line {n}: index is required")
                rows = self._rows.setdefault(idx, [])
                if rows and t < rows[-1].t:
                    raise ValueError(f"line {n}: time goes backwards for GPU {idx}")
                rows.append(GpuSample(idx, t, energy, power, temp, util))
                self._dev.setdefault(idx, GpuDevice(idx, row[2], row[3], energy is not None, None, None, None))
        if not self._rows:
            raise ValueError("replay trace has no rows")
        self._pos = {i: 0 for i in self._rows}

    def devices(self) -> list[GpuDevice]:
        return [self._dev[i] for i in sorted(self._dev)]

    def sample(self, index: int) -> GpuSample:
        rows, p = self._rows[index], self._pos[index]
        if p >= len(rows):
            raise EOFError(f"replay trace for GPU {index} is exhausted")
        self._pos[index] = p + 1
        return rows[p]

    def power_limit_mw(self, index: int) -> int:
        raise NotImplementedError("a replayed trace has no power limit")

    def set_power_limit_mw(self, index: int, mw: int) -> None:
        raise NotImplementedError("a replayed trace cannot be actuated")

    def close(self) -> None:
        pass
