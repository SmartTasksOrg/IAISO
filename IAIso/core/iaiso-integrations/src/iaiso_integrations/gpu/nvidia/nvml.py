"""Minimal NVML binding over ctypes (battle 3 round 3, GPU-D01). No dependency on pynvml/nvidia-ml-py.

The library is loaded at run time and never bundled:
  Linux    libnvidia-ml.so.1 through the dynamic loader (or an explicit absolute path)
  Windows  nvml.dll from System32 only (LOAD_LIBRARY_SEARCH_SYSTEM32) or an explicit absolute path
Trust (same rule as iaiso-hw HW-D01/WIN-D03): readings are labelled "measured" only when the loaded file is
root-owned and not group/world-writable (Linux), or lives in System32 or System32\\DriverStore\\FileRepository
(Windows). Anything else, including a library exporting the marker symbol iaiso_fake_nvml, is "simulated".
Struct layouts follow nvml.h as pinned in config/b3/corpus_pins.txt (go-nvml bf0799eb)."""
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path, PureWindowsPath

SUCCESS, ERROR_NOT_SUPPORTED, ERROR_NO_PERMISSION, ERROR_NOT_FOUND, ERROR_INSUFFICIENT_SIZE = 0, 3, 4, 6, 7
TEMPERATURE_GPU = 0
VALUE_NOT_AVAILABLE = 0xFFFFFFFFFFFFFFFF   # usedGpuMemory under WDDM (Windows): the driver does not know it
NO_INSTANCE = 0xFFFFFFFF                   # gpuInstanceId / computeInstanceId when MIG is off


class NvmlError(RuntimeError):
    def __init__(self, fn: str, code: int, text: str = ""):
        super().__init__(f"{fn} failed: NVML error {code}{(' ' + text) if text else ''}")
        self.fn, self.code = fn, code


class Memory(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]


class Utilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class ProcessInfo(ctypes.Structure):   # nvmlProcessInfo_v2_t == nvmlProcessInfo_t
    _fields_ = [("pid", ctypes.c_uint), ("usedGpuMemory", ctypes.c_ulonglong), ("gpuInstanceId", ctypes.c_uint),
                ("computeInstanceId", ctypes.c_uint)]


class ProcessUtilizationSample(ctypes.Structure):
    _fields_ = [("pid", ctypes.c_uint), ("timeStamp", ctypes.c_ulonglong), ("smUtil", ctypes.c_uint),
                ("memUtil", ctypes.c_uint), ("encUtil", ctypes.c_uint), ("decUtil", ctypes.c_uint)]


def windows_path_trusted(module_path: str, system_dir: str) -> bool:
    """Port of iaiso_win_path_trusted (iaiso-hw src/os/windows/win_trust.c, WIN-D03); the same 12 cases are tested on both sides."""
    if not module_path or not system_dir or "/" in module_path or ".." in module_path or module_path.startswith("\\\\"):
        return False
    sysd = system_dir[:-1] if system_dir.endswith("\\") else system_dir
    m, s = module_path.lower(), sysd.lower()
    if len(m) <= len(s) + 1 or not m.startswith(s) or m[len(s)] != "\\":
        return False
    rest = m[len(s) + 1:]
    if "\\" not in rest:
        return True
    store = "driverstore\\filerepository\\"
    return rest.startswith(store) and len(rest) > len(store) and rest[len(store)] != "\\"


def posix_file_trusted(path: str) -> bool:
    try:
        st = os.stat(path)
    except OSError:
        return False
    return st.st_uid == 0 and not (st.st_mode & 0o022)


def _loaded_path(lib: ctypes.CDLL, symbol: str) -> str | None:
    """The file that actually provides `symbol` (dladdr on Linux, GetModuleFileNameW on Windows)."""
    fn = getattr(lib, symbol)
    addr = ctypes.cast(fn, ctypes.c_void_p).value
    if sys.platform.startswith("win"):
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        h = ctypes.c_void_p()
        if not k32.GetModuleHandleExW(0x4 | 0x2, ctypes.c_void_p(addr), ctypes.byref(h)):   # FROM_ADDRESS|UNCHANGED_REFCOUNT
            return None
        buf = ctypes.create_unicode_buffer(32768)
        n = k32.GetModuleFileNameW(h, buf, 32768)
        return buf.value if n else None

    class DlInfo(ctypes.Structure):
        _fields_ = [("dli_fname", ctypes.c_char_p), ("dli_fbase", ctypes.c_void_p), ("dli_sname", ctypes.c_char_p),
                    ("dli_saddr", ctypes.c_void_p)]
    try:
        libc = ctypes.CDLL(None)
        dladdr = libc.dladdr
    except (OSError, AttributeError):
        return None
    dladdr.argtypes = [ctypes.c_void_p, ctypes.POINTER(DlInfo)]
    info = DlInfo()
    if not dladdr(ctypes.c_void_p(addr), ctypes.byref(info)) or not info.dli_fname:
        return None
    return os.fsdecode(info.dli_fname)


def _system_dir() -> str:
    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.WinDLL("kernel32").GetSystemDirectoryW(buf, 1024)
    return buf.value if n else ""


class Nvml:
    """One loaded NVML. `label` is "measured" or "simulated"; `source` is the file the energy symbol came from."""

    def __init__(self, lib_path: str | None = None):
        path = lib_path or os.environ.get("IAISO_NVML_LIB") or None
        if path and not (Path(path).is_absolute() or PureWindowsPath(path).is_absolute()):
            raise NvmlError("load", -1, f"library path must be absolute: {path!r}")
        try:
            if sys.platform.startswith("win"):
                LOAD_LIBRARY_SEARCH_SYSTEM32, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR = 0x800, 0x100
                if path:
                    self.lib = ctypes.CDLL(path, winmode=LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32)
                else:
                    self.lib = ctypes.CDLL("nvml.dll", winmode=LOAD_LIBRARY_SEARCH_SYSTEM32)
            else:
                self.lib = ctypes.CDLL(path or "libnvidia-ml.so.1", mode=getattr(os, "RTLD_LOCAL", 0))
        except OSError as e:
            raise NvmlError("load", -1, f"cannot load {path or 'the NVIDIA driver library'} ({e})") from None
        for name in ("nvmlInit_v2", "nvmlShutdown", "nvmlDeviceGetCount_v2", "nvmlDeviceGetHandleByIndex_v2"):
            if not hasattr(self.lib, name):
                raise NvmlError("load", -1, f"library lacks {name} (old driver?)")
        fake = hasattr(self.lib, "iaiso_fake_nvml")
        self.source = _loaded_path(self.lib, "nvmlInit_v2")
        if sys.platform.startswith("win"):
            trusted = bool(self.source) and windows_path_trusted(self.source, _system_dir())
        else:
            trusted = bool(self.source) and posix_file_trusted(self.source)
        self.label = "measured" if trusted and not fake else "simulated"
        self._check("nvmlInit_v2", self.lib.nvmlInit_v2())
        self._open = True

    # ------------------------------------------------------------------ helpers
    def _text(self, code: int) -> str:
        f = getattr(self.lib, "nvmlErrorString", None)
        if f is None:
            return ""
        f.restype = ctypes.c_char_p
        try:
            return (f(code) or b"").decode(errors="replace")
        except Exception:
            return ""

    def _check(self, fn: str, code: int) -> None:
        if code != SUCCESS:
            raise NvmlError(fn, code, self._text(code))

    def _call(self, fn: str, *args) -> None:
        f = getattr(self.lib, fn, None)
        if f is None:
            raise NvmlError(fn, ERROR_NOT_SUPPORTED, "symbol not exported by this driver")
        self._check(fn, f(*args))

    def close(self) -> None:
        if getattr(self, "_open", False):
            self._open = False
            self.lib.nvmlShutdown()

    def __enter__(self) -> "Nvml":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ------------------------------------------------------------------ queries
    def driver_version(self) -> str:
        buf = ctypes.create_string_buffer(96)
        self._call("nvmlSystemGetDriverVersion", buf, ctypes.c_uint(96))
        return buf.value.decode(errors="replace")

    def count(self) -> int:
        n = ctypes.c_uint()
        self._call("nvmlDeviceGetCount_v2", ctypes.byref(n))
        return n.value

    def handle(self, index: int) -> ctypes.c_void_p:
        h = ctypes.c_void_p()
        self._call("nvmlDeviceGetHandleByIndex_v2", ctypes.c_uint(index), ctypes.byref(h))
        return h

    def name(self, h) -> str:
        buf = ctypes.create_string_buffer(96)
        self._call("nvmlDeviceGetName", h, buf, ctypes.c_uint(96))
        return buf.value.decode(errors="replace")

    def uuid(self, h) -> str:
        buf = ctypes.create_string_buffer(96)
        self._call("nvmlDeviceGetUUID", h, buf, ctypes.c_uint(96))
        return buf.value.decode(errors="replace")

    def total_energy_mj(self, h) -> int:
        v = ctypes.c_ulonglong()
        self._call("nvmlDeviceGetTotalEnergyConsumption", h, ctypes.byref(v))
        return v.value

    def power_mw(self, h) -> int:
        v = ctypes.c_uint()
        self._call("nvmlDeviceGetPowerUsage", h, ctypes.byref(v))
        return v.value

    def temperature_c(self, h) -> int:
        v = ctypes.c_uint()
        self._call("nvmlDeviceGetTemperature", h, ctypes.c_int(TEMPERATURE_GPU), ctypes.byref(v))
        return v.value

    def utilization(self, h) -> tuple[int, int]:
        u = Utilization()
        self._call("nvmlDeviceGetUtilizationRates", h, ctypes.byref(u))
        return u.gpu, u.memory

    def memory(self, h) -> tuple[int, int]:
        m = Memory()
        self._call("nvmlDeviceGetMemoryInfo", h, ctypes.byref(m))
        return m.used, m.total

    def power_limit_mw(self, h) -> int:
        v = ctypes.c_uint()
        self._call("nvmlDeviceGetPowerManagementLimit", h, ctypes.byref(v))
        return v.value

    def power_limit_constraints_mw(self, h) -> tuple[int, int]:
        lo, hi = ctypes.c_uint(), ctypes.c_uint()
        self._call("nvmlDeviceGetPowerManagementLimitConstraints", h, ctypes.byref(lo), ctypes.byref(hi))
        return lo.value, hi.value

    def default_power_limit_mw(self, h) -> int:
        v = ctypes.c_uint()
        self._call("nvmlDeviceGetPowerManagementDefaultLimit", h, ctypes.byref(v))
        return v.value

    def set_power_limit_mw(self, h, mw: int) -> None:
        """Requires root/admin (nvml.h). Only called by PowerLimitActuator after governance."""
        self._call("nvmlDeviceSetPowerManagementLimit", h, ctypes.c_uint(int(mw)))

    def mig_mode(self, h) -> tuple[int, int]:
        cur, pend = ctypes.c_uint(), ctypes.c_uint()
        self._call("nvmlDeviceGetMigMode", h, ctypes.byref(cur), ctypes.byref(pend))
        return cur.value, pend.value

    def compute_processes(self, h, limit: int = 256) -> list[ProcessInfo]:
        n = ctypes.c_uint(0)
        f = getattr(self.lib, "nvmlDeviceGetComputeRunningProcesses_v3", None)
        if f is None:
            raise NvmlError("nvmlDeviceGetComputeRunningProcesses_v3", ERROR_NOT_SUPPORTED, "symbol not exported")
        code = f(h, ctypes.byref(n), None)
        if code == SUCCESS:
            return []
        if code != ERROR_INSUFFICIENT_SIZE:
            self._check("nvmlDeviceGetComputeRunningProcesses_v3", code)
        cap = min(max(n.value, 1) + 8, limit)   # processes may start between the two calls
        arr = (ProcessInfo * cap)()
        n = ctypes.c_uint(cap)
        self._check("nvmlDeviceGetComputeRunningProcesses_v3", f(h, ctypes.byref(n), arr))
        return list(arr[: min(n.value, cap)])

    def process_utilization(self, h, since_us: int = 0, limit: int = 256) -> list[ProcessUtilizationSample]:
        f = getattr(self.lib, "nvmlDeviceGetProcessUtilization", None)
        if f is None:
            raise NvmlError("nvmlDeviceGetProcessUtilization", ERROR_NOT_SUPPORTED, "symbol not exported")
        n = ctypes.c_uint(0)
        code = f(h, None, ctypes.byref(n), ctypes.c_ulonglong(since_us))
        if code == ERROR_NOT_FOUND:
            return []   # no samples since `since_us`
        if code not in (SUCCESS, ERROR_INSUFFICIENT_SIZE):
            self._check("nvmlDeviceGetProcessUtilization", code)
        cap = min(max(n.value, 1) + 8, limit)
        arr = (ProcessUtilizationSample * cap)()
        n = ctypes.c_uint(cap)
        code = f(h, arr, ctypes.byref(n), ctypes.c_ulonglong(since_us))
        if code == ERROR_NOT_FOUND:
            return []
        self._check("nvmlDeviceGetProcessUtilization", code)
        return list(arr[: min(n.value, cap)])
