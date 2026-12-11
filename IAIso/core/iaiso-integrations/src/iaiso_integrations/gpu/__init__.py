"""NVIDIA GPU governance (battle 3 round 3, decision GPU-D01): read-only telemetry with labels, energy accounting
(counter or estimated), per-process energy attribution, governor checks, and a consent-gated power-limit actuator
that is off by default. By vendor since 0.3.0: gpu/nvidia (NVML) and gpu/amd (AMD SMI); backends, monitor, actuator and cli are vendor-neutral.
NVML and AMD SMI are loaded at run time; nothing is bundled."""
from .actuator import ActuatorDisabled, PowerLimitActuator
from .amd import AmdSmiBackend
from .backends import GpuDevice, GpuProcess, GpuSample, ReplayBackend, SimulatedBackend
from .monitor import GpuMonitor, GpuReading, energy_budget_check, thermal_power_check
from .nvidia import Nvml, NvmlBackend, NvmlError
from . import nvml  # noqa: F401  (0.2.x path: same module as gpu.nvidia.nvml)

__all__ = ["ActuatorDisabled", "PowerLimitActuator", "AmdSmiBackend", "GpuDevice", "GpuProcess", "GpuSample", "NvmlBackend",
           "ReplayBackend", "SimulatedBackend", "GpuMonitor", "GpuReading", "energy_budget_check",
           "thermal_power_check", "Nvml", "NvmlError"]
