"""0.3.0 layout: gpu/ by vendor (gpu/nvidia, gpu/amd), with the 0.2.x import paths unchanged for callers."""
import importlib


def test_vendor_packages_exist():
    nvidia = importlib.import_module("iaiso_integrations.gpu.nvidia")
    amd = importlib.import_module("iaiso_integrations.gpu.amd")
    assert {"Nvml", "NvmlError", "NvmlBackend"} <= set(nvidia.__all__)
    assert amd.__all__ == ["AmdSmiBackend"]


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
