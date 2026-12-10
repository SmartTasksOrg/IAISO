"""Windows Job Object accounting for this process (K8S-D01). Read-only: QueryInformationJobObject on the job this
process belongs to (NULL handle = the calling process's job). A process in no job reports in_job False.
Structures per the Windows SDK (JOBOBJECT_BASIC_ACCOUNTING_INFORMATION, 48 bytes; JOBOBJECT_CPU_RATE_CONTROL_INFORMATION,
8 bytes). Their sizes are asserted at import on every platform (ctypes lays them out the same way); job_info() itself
was not executed in the battle (no Windows host)."""
from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass

JobObjectBasicAccountingInformation = 1
JobObjectCpuRateControlInformation = 15
CPU_RATE_ENABLE, CPU_RATE_WEIGHT, CPU_RATE_HARD_CAP, CPU_RATE_MIN_MAX = 0x1, 0x2, 0x4, 0x10


class _BasicAccounting(ctypes.Structure):
    _fields_ = [("TotalUserTime", ctypes.c_int64), ("TotalKernelTime", ctypes.c_int64),
                ("ThisPeriodTotalUserTime", ctypes.c_int64), ("ThisPeriodTotalKernelTime", ctypes.c_int64),
                ("TotalPageFaultCount", ctypes.c_uint32), ("TotalProcesses", ctypes.c_uint32),
                ("ActiveProcesses", ctypes.c_uint32), ("TotalTerminatedProcesses", ctypes.c_uint32)]


class _CpuRate(ctypes.Structure):
    _fields_ = [("ControlFlags", ctypes.c_uint32), ("Value", ctypes.c_uint32)]   # union: CpuRate | Weight | Min/Max


BASIC_ACCOUNTING_SIZE, CPU_RATE_SIZE = ctypes.sizeof(_BasicAccounting), ctypes.sizeof(_CpuRate)
if BASIC_ACCOUNTING_SIZE != 48 or CPU_RATE_SIZE != 8:   # B3 verifier F14 (a raise, not an assert: kept under -O)
    raise ImportError("Job Object structure layout changed")


@dataclass(frozen=True)
class JobInfo:
    in_job: bool
    user_s: float | None = None
    kernel_s: float | None = None
    active_processes: int | None = None
    cpu_cap_percent: float | None = None    # hard cap as a percentage of all CPUs, None = no cap
    cpu_rate_mode: str = "none"             # none | hard-cap | weight | min-max | soft


def decode_rate(flags: int, value: int) -> tuple[str, float | None]:
    """CpuRate is in 1/100 of a percent (10000 = 100%); MinRate/MaxRate are two WORDs in the same field."""
    if not flags & CPU_RATE_ENABLE:
        return "none", None
    if flags & CPU_RATE_WEIGHT:
        return "weight", None
    if flags & CPU_RATE_MIN_MAX:
        return "min-max", (value >> 16) / 100.0
    return ("hard-cap" if flags & CPU_RATE_HARD_CAP else "soft"), value / 100.0


def job_info() -> JobInfo:
    if not sys.platform.startswith("win"):
        raise OSError("Job Objects are Windows only")
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    in_job = ctypes.c_int(0)
    if not k32.IsProcessInJob(k32.GetCurrentProcess(), None, ctypes.byref(in_job)):
        raise OSError(f"IsProcessInJob failed ({ctypes.get_last_error()})")
    if not in_job.value:
        return JobInfo(False)
    acc, rate = _BasicAccounting(), _CpuRate()
    if not k32.QueryInformationJobObject(None, JobObjectBasicAccountingInformation, ctypes.byref(acc),
                                         ctypes.sizeof(acc), None):
        raise OSError(f"QueryInformationJobObject(accounting) failed ({ctypes.get_last_error()})")
    mode, cap = "none", None
    if k32.QueryInformationJobObject(None, JobObjectCpuRateControlInformation, ctypes.byref(rate), ctypes.sizeof(rate), None):
        mode, cap = decode_rate(rate.ControlFlags, rate.Value)
    return JobInfo(True, acc.TotalUserTime / 1e7, acc.TotalKernelTime / 1e7, acc.ActiveProcesses, cap, mode)
