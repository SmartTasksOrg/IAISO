"""AMD Radeon/Instinct GPUs through AMD SMI (battle 3 round 4, decision GPU-D02). Linux bare metal only; not validated
on Radeon hardware.

libamd_smi.so is loaded at run time (ctypes) and never bundled. Readings are "measured" only when the library is
root-owned and not writable by others, and it is not the test stub (marker symbol iaiso_fake_amdsmi); otherwise they
are "simulated". Only the energy counter is read (amdsmi_get_energy_count: accumulator x resolution in microjoules):
struct-based queries (power, temperature, board names) are left out until they can be checked on a real board, so
those fields stay None. Power limits are not exposed: the actuator refuses AMD GPUs. Windows Radeon (ADLX) is not
built in this release."""
from __future__ import annotations

import ctypes
import os
import sys
import time
from pathlib import Path
from typing import Callable

from ..backends import GpuDevice, GpuSample
from ..nvidia.nvml import NvmlError, _loaded_path, posix_file_trusted

INIT_AMD_GPUS = 1 << 1
PROCESSOR_AMD_GPU = 1


class AmdSmiBackend:
    def __init__(self, lib_path: str | None = None, indices: list[int] | None = None,
                 clock: Callable[[], float] = time.monotonic):
        if not sys.platform.startswith("linux"):
            raise NvmlError("amdsmi", -1, "AMD SMI energy is Linux only (Windows Radeon through ADLX is not built yet)")
        path = lib_path or os.environ.get("IAISO_AMDSMI_LIB") or None
        if path and not Path(path).is_absolute():
            raise NvmlError("amdsmi", -1, f"library path must be absolute: {path!r}")
        try:
            self.lib = ctypes.CDLL(path or "libamd_smi.so", mode=getattr(os, "RTLD_LOCAL", 0))
        except OSError as e:
            raise NvmlError("amdsmi", -1, f"cannot load {path or 'libamd_smi.so'} (no ROCm / AMD SMI installed?) ({e})") from None
        for name in ("amdsmi_init", "amdsmi_shut_down", "amdsmi_get_socket_handles", "amdsmi_get_processor_handles",
                     "amdsmi_get_processor_type", "amdsmi_get_energy_count"):
            if not hasattr(self.lib, name):
                raise NvmlError("amdsmi", -1, f"library lacks {name} (old AMD SMI?)")
        self.source = _loaded_path(self.lib, "amdsmi_get_energy_count")
        fake = hasattr(self.lib, "iaiso_fake_amdsmi")
        self.label = "measured" if self.source and posix_file_trusted(self.source) and not fake else "simulated"
        self.clock = clock
        self.signal_prefix = "amdgpu"   # GPU-D06: never shares gpu.<i> with an NVIDIA monitor
        self.lib.amdsmi_get_energy_count.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint64),
                                                     ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_uint64)]
        if self.lib.amdsmi_init(ctypes.c_uint64(INIT_AMD_GPUS)) != 0:
            raise NvmlError("amdsmi_init", -1, "failed")
        self._open = True
        gpus = self._gpus()
        idx = list(range(len(gpus))) if indices is None else [i for i in indices if 0 <= i < len(gpus)]
        if not idx:
            self.close()
            raise NvmlError("amdsmi", 6, "no AMD GPU visible")
        self._h = {i: gpus[i] for i in idx}
        self._acc: dict[int, int] = {}
        self._uj: dict[int, float] = {i: 0.0 for i in idx}

    def _gpus(self) -> list[ctypes.c_void_p]:
        n = ctypes.c_uint32(16)
        socks = (ctypes.c_void_p * 16)()
        if self.lib.amdsmi_get_socket_handles(ctypes.byref(n), socks) != 0:
            raise NvmlError("amdsmi_get_socket_handles", -1, "failed")
        out = []
        for s in list(socks)[: min(n.value, 16)]:
            m = ctypes.c_uint32(64)
            procs = (ctypes.c_void_p * 64)()
            if self.lib.amdsmi_get_processor_handles(ctypes.c_void_p(s), ctypes.byref(m), procs) != 0:
                continue
            for h in list(procs)[: min(m.value, 64)]:
                t = ctypes.c_int(-1)
                if self.lib.amdsmi_get_processor_type(ctypes.c_void_p(h), ctypes.byref(t)) == 0 and t.value == PROCESSOR_AMD_GPU:
                    out.append(ctypes.c_void_p(h))
        return out

    def _energy_uj(self, index: int) -> tuple[int, float]:
        acc, res, ts = ctypes.c_uint64(), ctypes.c_float(), ctypes.c_uint64()
        code = self.lib.amdsmi_get_energy_count(self._h[index], ctypes.byref(acc), ctypes.byref(res), ctypes.byref(ts))
        if code != 0:
            raise NvmlError("amdsmi_get_energy_count", code, "not supported (VM guest?)" if code == 2 else "")
        if not 0.0 < res.value <= 1e6:
            raise NvmlError("amdsmi_get_energy_count", -1, f"implausible resolution {res.value}")
        return acc.value, res.value

    def devices(self) -> list[GpuDevice]:
        out = []
        for i in self._h:
            try:
                self._energy_uj(i)
                counter = True
            except NvmlError:
                counter = False
            out.append(GpuDevice(i, f"AMD-GPU-{i}", f"AMD GPU {i}", counter, None, None, None))
        return out

    def sample(self, index: int) -> GpuSample:
        acc, res = self._energy_uj(index)
        prev = self._acc.get(index)
        if prev is not None:
            if acc < prev:
                raise ValueError(f"AMD GPU {index}: energy counter went backwards")
            self._uj[index] += (acc - prev) * res
        self._acc[index] = acc
        return GpuSample(index, self.clock(), int(self._uj[index] // 1000), None)

    def power_limit_mw(self, index: int) -> int:
        raise NotImplementedError("power limits are not exposed for AMD GPUs in this release")

    def set_power_limit_mw(self, index: int, mw: int) -> None:
        raise NotImplementedError("power limits are not exposed for AMD GPUs in this release")

    def close(self) -> None:
        if getattr(self, "_open", False):
            self._open = False
            self.lib.amdsmi_shut_down()
