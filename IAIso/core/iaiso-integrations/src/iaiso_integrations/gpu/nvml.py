"""0.3.0: moved to iaiso_integrations.gpu.nvidia.nvml. This name is the same module object, so imports and
monkeypatching through the old path keep working."""
import sys

from .nvidia import nvml as _nvml

sys.modules[__name__] = _nvml
