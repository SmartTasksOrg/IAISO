"""NvmlBackend: NVIDIA GPUs through NVML (moved from gpu/backends.py in 0.3.0, unchanged)."""
from __future__ import annotations

import csv
import math
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from ..backends import GpuDevice, GpuProcess, GpuSample
from . import nvml as _nvml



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
