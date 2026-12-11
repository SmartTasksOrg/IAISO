"""NVIDIA GPUs: NVML loaded at run time (nvml.py) and the NvmlBackend (backend.py)."""
from .nvml import Nvml, NvmlError

__all__ = ["Nvml", "NvmlError", "NvmlBackend"]


def __getattr__(name):
    # backend.py imports gpu.backends, which imports this package for nvml: load it on first use, not at import
    if name == "NvmlBackend":
        from .backend import NvmlBackend
        return NvmlBackend
    raise AttributeError(name)
