"""0.3.0 layout: gpu/ by vendor (gpu/nvidia, gpu/amd), with the 0.2.x import paths unchanged for callers."""
import importlib


def test_vendor_packages_exist():
    nvidia = importlib.import_module("iaiso_integrations.gpu.nvidia")
    amd = importlib.import_module("iaiso_integrations.gpu.amd")
    assert {"Nvml", "NvmlError", "NvmlBackend"} <= set(nvidia.__all__)
    assert set(amd.__all__) == {"AmdSmiBackend", "INIT_AMD_GPUS", "PROCESSOR_AMD_GPU"}


def test_old_nvml_path_is_the_same_module():
    old = importlib.import_module("iaiso_integrations.gpu.nvml")
    new = importlib.import_module("iaiso_integrations.gpu.nvidia.nvml")
    assert old is new   # patching either patches both (the tests and the fleet probe rely on this)


def test_public_names_unchanged():
    import iaiso_integrations.gpu as gpu
    from iaiso_integrations.gpu.amd import AmdSmiBackend
    from iaiso_integrations.gpu.backends import NvmlBackend
    assert NvmlBackend is gpu.NvmlBackend and AmdSmiBackend is gpu.AmdSmiBackend
    for name in ("ActuatorDisabled", "PowerLimitActuator", "AmdSmiBackend", "GpuDevice", "GpuProcess", "GpuSample",
                 "NvmlBackend", "ReplayBackend", "SimulatedBackend", "GpuMonitor", "GpuReading", "energy_budget_check",
                 "thermal_power_check", "Nvml", "NvmlError"):
        assert hasattr(gpu, name), name


def test_fleet_probe_entry_point_still_imports():
    cli = importlib.import_module("iaiso_integrations.gpu.cli")
    assert callable(cli.main)


def test_old_amd_module_names_still_import():
    """Verifier defect: the 0.2.x gpu/amd.py also exported its AMD SMI constants."""
    from iaiso_integrations.gpu.amd import INIT_AMD_GPUS, PROCESSOR_AMD_GPU, AmdSmiBackend  # noqa: F401
    assert INIT_AMD_GPUS == 2 and PROCESSOR_AMD_GPU == 1
