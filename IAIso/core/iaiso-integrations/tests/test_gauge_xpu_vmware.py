"""Battle 4 round 5: accelerator contract (B4-XPU-D01..D04) with the simulated GPU backend as first implementer, and the
vSphere adapter (B4-VM-D01..D03) on EntityMetric JSON shaped as govmomi prints it (performance/manager.go)."""
from __future__ import annotations

import math

import pytest

from iaiso_integrations.gauge.accelerator import AcceleratorSampler, report_from_gpu_sample
from iaiso_integrations.gauge.vmware import vsphere_signals
from iaiso_integrations.gpu.backends import SimulatedBackend

E = math.e


def _report(**kw):
    rep = {"device": "xpu0", "ts": 10.0, "provenance": "measured", "energy_uj": "5000000", "utilisation": 0.5,
           "memory_used": 76e9, "memory_total": 80e9, "thermal_state": "normal", "power_capped": False, "temperature_c": 61.0}
    rep.update(kw)
    return rep


# ------------------------------------------------------------------ accelerator contract

def test_full_report_maps_to_signals():
    r = AcceleratorSampler().sample(_report(thermal_state="throttled"))
    res = r.evaluate(now=10.0)
    c = res["contributions"]
    assert c["accel.xpu0.memory"] == pytest.approx((0.95 - 0.9) / 0.08)
    assert c["accel.xpu0.thermal"] == 0.7 and res["dominant"] == "accel.xpu0.thermal"
    assert c["accel.xpu0.utilisation"] == 0.0 and c["accel.xpu0.power_capped"] == 0.0
    assert res["observed"] == ["accel.xpu0.energy", "accel.xpu0.temperature"] and res["provenance"] == "measured"


def test_absent_fields_are_unavailable_not_zero():
    r = AcceleratorSampler().sample({"device": "npu1", "ts": 1.0, "provenance": "replayed"})
    assert r.signals == [] and {"accel.npu1.memory", "accel.npu1.utilisation", "accel.npu1.thermal", "accel.npu1.power_capped"} <= set(r.unavailable)
    assert r.evaluate(now=1.0, required=["accel.npu1.thermal"])["gauge"] == 1.0


def test_provenance_only_goes_down():
    assert {s["provenance"] for s in AcceleratorSampler(ceiling="simulated").sample(_report()).signals} == {"simulated"}
    assert {s["provenance"] for s in AcceleratorSampler().sample(_report(provenance="replayed")).signals} == {"replayed"}


def test_utilisation_is_weighted_half_and_power_cap_half():
    res = AcceleratorSampler().sample(_report(utilisation=1.0, power_capped=True, memory_used=1.0)).evaluate(now=10.0)
    assert res["contributions"]["accel.xpu0.utilisation"] == 0.5 and res["contributions"]["accel.xpu0.power_capped"] == 0.5


def test_unknown_thermal_state_fails_closed():
    res = AcceleratorSampler().sample(_report(thermal_state="melting")).evaluate(now=10.0)
    assert res["gauge"] == 1.0 and {"id": "accel.xpu0.thermal", "reason": "unknown_state"} in res["invalid"]


def test_link_congestion_rate_after_priming():
    s = AcceleratorSampler()
    first = s.sample(_report(links={"port0": {"congestion": "100"}}))
    assert first.unavailable["accel.xpu0.link.port0.congestion"].startswith("priming")
    second = s.sample(_report(ts=20.0, links={"port0": {"congestion": "10100"}})).evaluate(now=20.0)
    assert second["contributions"]["accel.xpu0.link.port0.congestion"] == pytest.approx(1 - E ** -1)   # 1000/s at scale 1000


@pytest.mark.parametrize("bad", [{"device": "../x", "ts": 1.0, "provenance": "measured"}, {"device": "x", "ts": "now", "provenance": "measured"},
                                 {"device": "x", "ts": 1.0, "provenance": "trusted"}])
def test_bad_report_is_unavailable(bad):
    r = AcceleratorSampler().sample(bad)
    assert r.signals == [] and "accelerator" in r.unavailable


def test_bad_ceiling():
    with pytest.raises(ValueError):
        AcceleratorSampler(ceiling="trusted")


def test_gpu_backend_is_the_first_implementer():
    t = [0.0]
    be = SimulatedBackend(["RTX A4500"], clock=lambda: t[0])
    be.set_load(0, 1.0)
    t[0] = 10.0
    smp = be.sample(0)
    rep = report_from_gpu_sample(smp, be.label, be.signal_prefix, wall_ts=1000.0)
    assert rep["device"] == "gpu.0" and rep["provenance"] == "simulated"
    assert rep["energy_uj"] == str(smp.energy_mj * 1000) and rep["utilisation"] == 1.0
    res = AcceleratorSampler().sample(rep).evaluate(now=1000.0)
    assert res["provenance"] == "simulated" and res["contributions"]["accel.gpu.0.utilisation"] == 0.5
    assert res["contributions"]["accel.gpu.0.memory"] == 0.0 and "accel.gpu.0.thermal" not in res["contributions"]


# ------------------------------------------------------------------ vSphere

def _em(value, interval=20, entity=None, cap_interval=False):
    info = [{"timestamp": "2026-12-11T12:00:00Z", ("Interval" if cap_interval else "interval"): interval}]
    return {"entity": entity or {"Type": "VirtualMachine", "Value": "vm-42"}, "sampleInfo": info, "value": value}


def _series(name, val, instance="", unit="millisecond"):
    return {"name": name, "unit": unit, "instance": instance, "value": [0, val]}


def test_vsphere_counters():
    em = _em([_series("cpu.ready.summation", 6000), _series("cpu.ready.summation", 2500, "0"), _series("cpu.ready.summation", 3500, "1"),
              _series("cpu.usage.average", 7000, unit="percent"), _series("mem.vmmemctl.average", 1024, unit="kiloBytes"),
              _series("disk.maxTotalLatency.latest", 35), _series("net.droppedRx.summation", 400, unit="number")])
    res = vsphere_signals([em], ts=100.0, vcpus={"VirtualMachine.vm-42": 2}).evaluate(now=100.0)
    c = res["contributions"]
    assert c["vsphere.VirtualMachine.vm-42.cpu_ready"] == pytest.approx((0.15 - 0.05) / 0.15)    # 6000 ms of 2 x 20 s
    # B4-VER-m5: 70.00 % sits inside the band, so this checks the 10000 capacity (9500 saturated and proved little)
    assert c["vsphere.VirtualMachine.vm-42.cpu_usage"] == pytest.approx(0.5)                     # (0.70 - 0.5) / 0.4
    assert c["vsphere.VirtualMachine.vm-42.balloon"] == 0.7
    assert c["vsphere.VirtualMachine.vm-42.disk_latency"] == pytest.approx(0.5)                  # 35 ms
    assert c["vsphere.VirtualMachine.vm-42.net_dropped_rx"] == pytest.approx(1 - E ** -2)        # 20/s at scale 10
    assert res["provenance"] == "replayed" and res["invalid"] == []


def test_cpu_ready_without_vcpu_count_uses_busiest_vcpu():
    em = _em([_series("cpu.ready.summation", 6000), _series("cpu.ready.summation", 2500, "0"), _series("cpu.ready.summation", 3500, "1")])
    sig = vsphere_signals([em], ts=1.0).signals[0]
    assert sig["value"] == 3500 and sig["capacity"] == 20000.0 and sig["source"] == "busiest vCPU 1"


def test_cpu_ready_aggregate_only_and_no_count_is_unavailable():
    r = vsphere_signals([_em([_series("cpu.ready.summation", 6000)])], ts=1.0)
    assert r.signals == [] and "vsphere.VirtualMachine.vm-42.cpu_ready" in r.unavailable


def test_no_interval_makes_interval_counters_unavailable():
    em = _em([_series("net.droppedTx.summation", 5, unit="number"), _series("cpu.ready.summation", 1, "0")])
    em["sampleInfo"] = []
    r = vsphere_signals([em], ts=1.0)
    assert {"vsphere.VirtualMachine.vm-42.net.droppedTx.summation", "vsphere.VirtualMachine.vm-42.cpu_ready"} <= set(r.unavailable)


def test_wrapper_and_capitalised_interval_accepted():
    em = _em([_series("net.droppedTx.summation", 200, unit="number")], cap_interval=True)
    r = vsphere_signals({"sample": [em]}, ts=1.0)
    assert r.signals[0]["id"] == "vsphere.VirtualMachine.vm-42.net_dropped_tx" and r.signals[0]["prev_ts"] == 1.0 - 20


def test_unsafe_entity_and_bad_values():
    r = vsphere_signals([_em([_series("cpu.usage.average", 10)], entity={"Type": "VM", "Value": "../x"}),
                         _em([{"name": "cpu.usage.average", "unit": "percent", "instance": "", "value": [-1]}])], ts=1.0)
    assert "vsphere.entity" in r.unavailable and "vsphere.VirtualMachine.vm-42.cpu.usage.average" in r.unavailable
    assert vsphere_signals("nope", ts=1.0).unavailable == {"vsphere": "expected a list of EntityMetric objects"}
