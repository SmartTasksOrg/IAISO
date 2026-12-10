"""NVIDIA GPU governance (battle 3 round 3, decision GPU-D01): read-only telemetry with labels, energy accounting
(counter or estimated), per-process energy attribution, governor checks, and a consent-gated power-limit actuator
that is off by default. NVML is loaded at run time (iaiso_integrations.gpu.nvml); nothing is bundled."""
from .actuator import ActuatorDisabled, PowerLimitActuator
from .amd import AmdSmiBackend
from .backends import GpuDevice, GpuProcess, GpuSample, NvmlBackend, ReplayBackend, SimulatedBackend
from .monitor import GpuMonitor, GpuReading, energy_budget_check, thermal_power_check
from .nvml import Nvml, NvmlError

__all__ = ["ActuatorDisabled", "PowerLimitActuator", "AmdSmiBackend", "GpuDevice", "GpuProcess", "GpuSample", "NvmlBackend",
           "ReplayBackend", "SimulatedBackend", "GpuMonitor", "GpuReading", "energy_budget_check",
           "thermal_power_check", "Nvml", "NvmlError"]
