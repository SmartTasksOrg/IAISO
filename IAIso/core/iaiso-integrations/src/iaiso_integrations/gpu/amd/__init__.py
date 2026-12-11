"""AMD GPUs: AMD SMI loaded at run time (amdsmi.py)."""
from .amdsmi import INIT_AMD_GPUS, PROCESSOR_AMD_GPU, AmdSmiBackend

__all__ = ["AmdSmiBackend", "INIT_AMD_GPUS", "PROCESSOR_AMD_GPU"]   # every public name of the 0.2.x gpu/amd.py
