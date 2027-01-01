"""In-session composer build (not a governed battle): read-only accelerator telemetry for Intel (xpu-smi), Apple
(powermetrics), Google TPU (tpu-info) and AWS Neuron (neuron-monitor), plus the vendor-neutral AccelMonitor and its
governor checks. No real tool is run - each vendor backend takes its output through an injected `run` callable, and the
simulated backend drives the monitor deterministically."""
import pytest

from conftest import FakeClock
from iaiso_integrations.accel import (AccelError, AccelMonitor, AppleMetalBackend, AwsNeuronBackend, GoogleTpuBackend,
                                      IntelXpuBackend, SimulatedAccelBackend, energy_budget_check, saturation_check,
                                      thermal_check)
from iaiso_integrations.core.actions import Action


# ---------------------------------------------------------------- monitor energy accounting (simulated, deterministic)
def test_counter_energy_and_util():
    clk = FakeClock()
    b = SimulatedAccelBackend(["Intel Data Center GPU Max 1550"], clock=clk)   # has an energy counter
    m = AccelMonitor(b)
    b.set_load(0, 1.0)
    r0 = m.poll()[0]
    assert r0.energy_quality == "none" and r0.util == 100.0 and r0.power_w == 600.0
    clk.advance(10.0)
    r1 = m.poll()[0]
    assert r1.energy_quality == "counter" and r1.delta_j == 6000.0 and r1.total_j == 6000.0


def test_estimated_energy_and_gap():
    clk = FakeClock()
    b = SimulatedAccelBackend(["Apple M3 Max GPU"], clock=clk)                 # no counter -> estimate from power
    m = AccelMonitor(b, max_estimate_gap_s=10.0)
    b.set_load(0, 1.0)
    m.poll()
    clk.advance(10.0)
    r = m.poll()[0]
    assert r.energy_quality == "estimated" and r.delta_j == 550.0             # (55+55)/2 * 10
    clk.advance(11.0)                                                         # longer than the gap bound
    r = m.poll()[0]
    assert r.energy_quality == "gap" and r.delta_j == 0.0 and m.gaps == 1


def test_checks_saturation_thermal_budget():
    clk = FakeClock()
    b = SimulatedAccelBackend(["Apple M3 Max GPU"], clock=clk)
    m = AccelMonitor(b)
    b.set_load(0, 1.0)
    m.poll()
    act = Action("tool.call", "x", "tool.x", "a1")
    assert saturation_check(m)(act).escalate is True                          # util 100% >= 99
    assert thermal_check(m, max_temp_c=85.0)(act).escalate is True            # temp 85 C >= 85
    clk.advance(10.0)
    m.poll()                                                                  # ~550 J estimated
    assert energy_budget_check(m, budget_j=500.0)(act).deny is True


def test_fail_closed_on_sample_error():
    class Boom(SimulatedAccelBackend):
        def sample(self, index):
            raise AccelError("device unreadable")
    m = AccelMonitor(Boom(["Google TPU v5e"]))
    with pytest.raises(AccelError, match="unreadable"):
        m.poll()


# ---------------------------------------------------------------- vendor parsers (injected tool output)
INTEL_CSV = (
    "Timestamp, DeviceId, GPU Utilization (%), GPU Power (W), GPU Core Temperature (Celsius), GPU Memory Used (MiB)\n"
    "13:00:00.000, 0, 55.00, 120.50, 65.00, 8000.00\n"
)
APPLE_TXT = "GPU HW active frequency: 1000 MHz\nGPU HW active residency:  55.00%\nGPU Power: 1200 mW\n"
TPU_TXT = (
    "Chip  Duty cycle (%)  HBM usage (GiB)\n"
    "----  --------------  ---------------\n"
    "0     73.5            12.3 / 16.0\n"
)
NEURON_JSON = (
    '{"neuron_runtime_data":[{"report":{'
    '"neuroncore_counters":{"neuroncores_in_use":{"0":{"neuroncore_utilization":{"neuroncore_utilization":62.5}}}},'
    '"memory_used":{"neuron_runtime_used_bytes":{"device":1073741824}}}}],'
    '"neuron_hardware_info":{"power_watts":210.0,"temperature_c":58.0}}\n'
)


def test_intel_xpu_parse():
    s = IntelXpuBackend(run=lambda: INTEL_CSV).sample(0)
    assert s.util == 55.0 and s.power_w == 120.5 and s.temp_c == 65.0 and s.mem_used_bytes == 8000 * (1 << 20)


def test_apple_metal_parse():
    s = AppleMetalBackend(run=lambda: APPLE_TXT).sample(0)
    assert s.util == 55.0 and s.power_w == 1.2 and s.temp_c is None and s.mem_used_bytes is None


def test_google_tpu_parse():
    s = GoogleTpuBackend(run=lambda: TPU_TXT).sample(0)
    assert s.util == 73.5 and s.mem_used_bytes == int(12.3 * (1 << 30)) and s.power_w is None


def test_aws_neuron_parse():
    s = AwsNeuronBackend(run=lambda: NEURON_JSON).sample(0)
    assert s.util == 62.5 and s.power_w == 210.0 and s.temp_c == 58.0 and s.mem_used_bytes == 1073741824


def test_vendor_backend_errors_are_raised_not_guessed():
    with pytest.raises(AccelError, match="no data row"):
        IntelXpuBackend(run=lambda: "only a header\n").sample(0)
    with pytest.raises(AccelError, match="no JSON report"):
        AwsNeuronBackend(run=lambda: "not json\n").sample(0)
    with pytest.raises(AccelError, match="no row for chip"):
        GoogleTpuBackend(run=lambda: TPU_TXT).sample(5)
