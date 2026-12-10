"""Battle 3 round 4 (GPU-D02): AMD GPUs through AMD SMI, against a stub library (labelled simulated)."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from iaiso_integrations.core.actions import Decision
from iaiso_integrations.gpu import AmdSmiBackend, GpuMonitor, NvmlError, PowerLimitActuator
from iaiso_integrations.gpu import cli

HERE = Path(__file__).resolve().parent
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="AMD SMI energy is Linux only")


@pytest.fixture(scope="module")
def amd_stub(tmp_path_factory):
    cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not cc:
        pytest.skip("no C compiler to build the AMD SMI stub")
    out = tmp_path_factory.mktemp("amd") / "libfake_amdsmi.so"
    subprocess.run([cc, "-O1", "-shared", "-fPIC", str(HERE / "stubs" / "fake_amdsmi.c"), "-o", str(out)], check=True)
    return str(out)


def test_amd_energy_through_stub(amd_stub):
    b = AmdSmiBackend(amd_stub)
    try:
        assert b.label == "simulated" and b.source == amd_stub
        devs = b.devices()
        assert [d.index for d in devs] == [0, 1] and all(d.energy_counter for d in devs)   # the CPU handle is skipped
        m = GpuMonitor(b)
        m.poll()
        r = {x.index: x for x in m.poll()}
        assert r[0].energy_quality == "counter"
        assert r[0].delta_j == pytest.approx(0.0153 * 1000 / 1000 * 1, abs=0.002)   # 1000 counts x 15.3 uJ = 15.3 mJ
        assert r[1].delta_j == pytest.approx(0.000, abs=0.001)                      # 250 uJ is below 1 mJ resolution
    finally:
        b.close()


def test_amd_counter_backwards_and_vm_guest(amd_stub, monkeypatch):
    b = AmdSmiBackend(amd_stub, indices=[0])
    try:
        b.sample(0)
        monkeypatch.setenv("IAISO_FAKE_AMDSMI_BACKWARDS", "1")
        with pytest.raises(ValueError, match="backwards"):
            b.sample(0)
    finally:
        b.close()
    monkeypatch.delenv("IAISO_FAKE_AMDSMI_BACKWARDS")
    monkeypatch.setenv("IAISO_FAKE_AMDSMI_NOENERGY", "1")
    b = AmdSmiBackend(amd_stub)
    try:
        assert [d.energy_counter for d in b.devices()] == [True, False]
        with pytest.raises(NvmlError, match="VM guest"):
            b.sample(1)
    finally:
        b.close()


def test_amd_load_rules(tmp_path):
    with pytest.raises(NvmlError, match="absolute"):
        AmdSmiBackend("libamd_smi.so")
    with pytest.raises(NvmlError, match="cannot load"):
        AmdSmiBackend(str(tmp_path / "none.so"))


def test_actuator_refuses_amd(amd_stub, make_gov, keys):
    b = AmdSmiBackend(amd_stub)
    try:
        gov = make_gov(tool_coefficient=0.02)
        a = PowerLimitActuator(b, gov, node="ws-01")
        a.enable("operator-ann")
        tok = keys[0].issue("agent-1", ["gpu.power_limit.ws-01"], execution_id="exec-1").token
        with pytest.raises(Exception) as e:
            a.set_limit(0, 200, "agent-1", token=tok)
        assert e.value.verdict.decision == Decision.DENY and "does not report power limit constraints" in str(e.value)
    finally:
        b.close()


def test_nvidia_and_amd_monitors_do_not_share_signals(amd_stub):
    """GPU-D06: with both vendors in one process, a healthy AMD GPU 0 must not keep a dead NVIDIA GPU 0 fresh."""
    from conftest import FakeClock
    from iaiso_integrations.core.governor import SignalWatch
    from iaiso_integrations.gpu import SimulatedBackend
    clk = FakeClock()
    sig = SignalWatch(max_age_s=5.0, clock=clk)
    nv = GpuMonitor(SimulatedBackend(["Quadro RTX 8000"], clock=clk), signals=sig)
    b = AmdSmiBackend(amd_stub, indices=[0])
    try:
        amd = GpuMonitor(b, signals=sig)
        assert nv.signal_name(0) != amd.signal_name(0)
        nv.poll()
        clk.advance(6.0)
        amd.poll()                                     # only AMD reports
        assert sig.stale(nv.signal_name(0)) == nv.signal_name(0)
        with pytest.raises(ValueError, match="already watched"):
            GpuMonitor(SimulatedBackend(["RTX A4500"], clock=clk), signals=sig)   # same names twice: refused
    finally:
        b.close()


def test_cli_probe_reports_amd(amd_stub, tmp_path, capsys):
    assert cli.main(["probe", "--lib", str(tmp_path / "none.so"), "--amd-lib", amd_stub, "--seconds", "0.05"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["available"] is False                       # no NVIDIA library
    amd = out["amd"]
    assert amd["available"] and amd["ok"] and amd["label"] == "simulated" and amd["validated_on_hardware"] is False
    assert [d["energy_quality"] for d in amd["devices"]] == ["counter", "counter"]
