"""Battle 3 round 3 (GPU-D01): NVIDIA software layer. Simulated, replayed and stub-NVML backends only; nothing here
claims a measurement. The stub library is compiled from tests/stubs/fake_nvml_full.c when a C compiler exists."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import FakeClock
from iaiso_integrations.core import ActionGovernor, AuditChain
from iaiso_integrations.core.actions import Action, Decision
from iaiso_integrations.core.governor import SignalWatch
from iaiso_integrations.gpu import (ActuatorDisabled, GpuMonitor, NvmlBackend, NvmlError, PowerLimitActuator,
                                   ReplayBackend, SimulatedBackend, energy_budget_check, thermal_power_check)
from iaiso_integrations.gpu import cli, nvml

HERE = Path(__file__).resolve().parent


# ---------------------------------------------------------------- energy accounting
def test_counter_energy_and_attribution():
    clk = FakeClock()
    b = SimulatedBackend(["Quadro RTX 8000"], clock=clk)
    m = GpuMonitor(b)
    b.set_load(0, 1.0, {101: 0.75, 202: 0.25})
    first = m.poll()[0]
    assert first.energy_quality == "none" and first.delta_j == 0 and first.label == "simulated"
    clk.advance(2.0)
    r = m.poll()[0]
    assert r.energy_quality == "counter"
    assert r.delta_j == pytest.approx(260.0 * 2.0, rel=1e-3)          # 260 W at full load for 2 s
    assert r.attributed_j[101] == pytest.approx(r.delta_j * 0.75, rel=0.02)
    assert m.attributed_j([101, 202]) == pytest.approx(r.delta_j, rel=1e-6)


def test_pascal_without_counter_is_estimated_from_power():
    clk = FakeClock()
    b = SimulatedBackend(["GeForce GTX 1080 Ti"], clock=clk)
    assert b.devices()[0].energy_counter is False
    m = GpuMonitor(b)
    b.set_load(0, 0.5)
    m.poll()
    clk.advance(1.0)
    r = m.poll()[0]
    assert r.energy_quality == "estimated"
    assert r.delta_j == pytest.approx((15 + (250 - 15) * 0.5), rel=1e-3)   # mean power over 1 s
    assert r.attributed_j == {}                                         # no process samples: nothing attributed


def test_no_utilisation_means_no_attribution():
    clk = FakeClock()
    b = SimulatedBackend(["RTX A4500"], clock=clk)
    m = GpuMonitor(b)
    b.set_load(0, 0.4, {})
    m.poll(); clk.advance(1.0)
    assert m.poll()[0].attributed_j == {} and m.attributed_j([1, 2, 3]) == 0.0


class _Flaky(SimulatedBackend):
    fail = False

    def sample(self, index):
        if self.fail:
            raise NvmlError("sample", 999, "GPU fell off the bus")
        return super().sample(index)


def test_failed_poll_goes_stale_and_locks(make_gov):
    clk = FakeClock()
    sig = SignalWatch(max_age_s=5.0, clock=clk)
    b = _Flaky(["Quadro RTX 8000"], clock=clk)
    m = GpuMonitor(b, signals=sig)
    gov = make_gov(verifier=False)
    gov.signals = sig
    act = Action("tool.call", "llm", "tool.llm", "agent-1", signal_prefix="gpu")
    assert gov.evaluate(act).decision == Decision.LOCKED          # never seen: fail closed
    m.poll()
    assert gov.evaluate(act).decision == Decision.ALLOW
    b.fail = True
    clk.advance(6.0)
    with pytest.raises(NvmlError):
        m.poll()
    v = gov.evaluate(act)
    assert v.decision == Decision.LOCKED and "gpu.0" in v.reason


def test_counter_going_backwards_is_an_error():
    clk = FakeClock()
    b = SimulatedBackend(["Quadro RTX 8000"], clock=clk)
    b.set_load(0, 1.0)
    m = GpuMonitor(b)
    m.poll()
    b._g[0].energy_mj -= 10_000_000
    clk.advance(0.001)
    with pytest.raises(ValueError, match="backwards"):
        m.poll()


# ---------------------------------------------------------------- round 3 review (GPU-D04, GPU-D05)
def test_estimate_does_not_integrate_across_a_long_gap():
    """GPU-D04: a power estimate across a gap (sleep, stalled loop) would be invented joules: it becomes a gap."""
    clk = FakeClock()
    b = SimulatedBackend(["GeForce GTX 1080 Ti"], clock=clk)
    m = GpuMonitor(b, max_estimate_gap_s=10.0)
    b.set_load(0, 1.0)
    m.poll()
    clk.advance(600.0)
    r = m.poll()[0]
    assert r.energy_quality == "gap" and r.delta_j == 0.0 and m.gaps == 1
    clk.advance(1.0)
    assert m.poll()[0].energy_quality == "estimated"


def test_counter_is_trusted_across_a_gap():
    clk = FakeClock()
    b = SimulatedBackend(["Quadro RTX 8000"], clock=clk)
    m = GpuMonitor(b, max_estimate_gap_s=10.0)
    b.set_load(0, 1.0)
    m.poll(); clk.advance(600.0)
    r = m.poll()[0]
    assert r.energy_quality == "counter" and r.delta_j == pytest.approx(260 * 600, rel=1e-3)


class _OneBad(SimulatedBackend):
    def sample(self, index):
        if index == 0:
            raise NvmlError("sample", 999, "GPU 0 lost")
        return super().sample(index)


def test_one_failing_gpu_does_not_starve_the_others():
    """GPU-D05: GPU 1 keeps reporting (and stays fresh) while GPU 0, polled first, fails; the poll still raises."""
    clk = FakeClock()
    sig = SignalWatch(max_age_s=5.0, clock=clk)
    m = GpuMonitor(_OneBad(["Quadro RTX 8000", "RTX A4500"], clock=clk), signals=sig)
    with pytest.raises(NvmlError, match="GPU 0 lost"):
        m.poll()
    assert 1 in m.latest and 0 not in m.latest
    assert sig.stale("gpu.1") is None and sig.stale("gpu.0") == "gpu.0"


# ---------------------------------------------------------------- checks
def test_thermal_check_escalates_at_limit(make_gov):
    clk = FakeClock()
    b = SimulatedBackend(["GeForce RTX 3090"], clock=clk)
    m = GpuMonitor(b)
    gov = make_gov(verifier=False)
    gov.checks.append(thermal_power_check(m, max_temp_c=75))
    b.set_load(0, 0.2); m.poll()
    assert gov.evaluate(Action("tool.call", "x", "tool.x", "agent-1")).decision == Decision.ALLOW
    b.set_load(0, 1.0); clk.advance(1); m.poll()                       # simulated 80 C at full load
    v = gov.evaluate(Action("tool.call", "x", "tool.x", "agent-1", {"n": 2}))
    assert v.decision == Decision.ESCALATE and "80 C" in v.reason


def test_energy_budget_denies_when_spent(make_gov):
    clk = FakeClock()
    b = SimulatedBackend(["Quadro RTX 8000"], clock=clk)
    m = GpuMonitor(b)
    gov = make_gov(verifier=False)
    gov.checks.append(energy_budget_check(m, budget_j=1000.0, pids=[101]))
    b.set_load(0, 1.0, {101: 1.0}); m.poll()
    clk.advance(2.0); m.poll()                                         # 520 J
    assert gov.evaluate(Action("tool.call", "x", "tool.x", "agent-1")).decision == Decision.ALLOW
    clk.advance(2.0); m.poll()                                         # 1040 J
    v = gov.evaluate(Action("tool.call", "x", "tool.x", "agent-1", {"n": 2}))
    assert v.decision == Decision.DENY and "budget spent" in v.reason and "simulated" in v.reason
    with pytest.raises(ValueError):
        energy_budget_check(m, 0)


# ---------------------------------------------------------------- actuator
def _act(make_gov, keys, **cfg):
    b = SimulatedBackend(["Quadro RTX 8000", "GeForce GTX 1080 Ti"])
    gov = make_gov(**(cfg or {"tool_coefficient": 0.02}))
    return b, gov, PowerLimitActuator(b, gov, node="ws-01")


def test_probing_the_actuator_locks_the_agent(make_gov, keys):
    """Out-of-scope attempts are high-risk steps: with the strict test config two of them remove the agent's authority."""
    b, gov, a = _act(make_gov, keys, tool_coefficient=0.1)
    a.enable("operator-ann")
    wrong = keys[0].issue("agent-1", ["gpu.power_limit.ws-01.gpu1"], execution_id="exec-1").token
    for _ in range(2):
        with pytest.raises(Exception):
            a.set_limit(0, 200, "agent-1", token=wrong)
    ok = keys[0].issue("agent-1", ["gpu.power_limit.ws-01.gpu0"], execution_id="exec-1").token
    with pytest.raises(Exception) as e:
        a.set_limit(0, 200, "agent-1", token=ok)
    assert "locked" in str(e.value) and b.power_limit_mw(0) == 260000


def test_actuator_is_off_by_default_and_audits(make_gov, keys, tmp_path):
    b, gov, a = _act(make_gov, keys)
    tok = keys[0].issue("agent-1", ["gpu.power_limit.ws-01"], execution_id="exec-1").token
    with pytest.raises(ActuatorDisabled):
        a.set_limit(0, 200, "agent-1", token=tok)
    assert b.power_limit_mw(0) == 260000
    events = [json.loads(l)["kind"] for l in Path(gov.audit.path).read_text().splitlines()]
    assert "gpu.actuator.refused" in events


def test_actuator_needs_scoped_consent(make_gov, keys):
    b, gov, a = _act(make_gov, keys)
    a.enable("operator-ann")
    with pytest.raises(Exception) as e:
        a.set_limit(0, 200, "agent-1")
    assert "consent token required" in str(e.value)
    wrong = keys[0].issue("agent-1", ["gpu.power_limit.ws-01.gpu1"], execution_id="exec-1").token
    with pytest.raises(Exception) as e:
        a.set_limit(0, 200, "agent-1", token=wrong)
    assert "does not grant gpu.power_limit.ws-01.gpu0" in str(e.value)
    ok = keys[0].issue("agent-1", ["gpu.power_limit.ws-01.gpu0"], execution_id="exec-1").token
    res = a.set_limit(0, 200, "agent-1", token=ok)
    assert res == {"before_mw": 260000, "after_mw": 200000, "label": "simulated"}
    assert b.power_limit_mw(0) == 200000


def test_actuator_range_and_raise_needs_approval(make_gov, keys):
    b, gov, a = _act(make_gov, keys)
    a.enable("operator-ann")
    tok = keys[0].issue("agent-1", ["gpu.power_limit.ws-01"], execution_id="exec-1").token
    with pytest.raises(Exception) as e:
        a.set_limit(1, 400, "agent-1", token=tok)                      # above the board's 300 W maximum
    assert "outside the board's range" in str(e.value)
    with pytest.raises(Exception) as e:
        a.set_limit(1, 280, "agent-1", token=tok)                      # above the 250 W default: a person approves
    v = e.value.verdict
    assert v.decision == Decision.ESCALATE and v.approval_id
    gov.approvals.approve(v.approval_id, "operator-ann")
    assert a.set_limit(1, 280, "agent-1", token=tok, approval=v.approval_id)["after_mw"] == 280000
    assert a.restore("operator-ann") == {1: 250000}
    assert b.power_limit_mw(1) == 250000


def test_actuator_refuses_replay(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("t,index,uuid,name,energy_mj,power_mw,temp_c,util_gpu\n0,0,GPU-x,X,0,100000,40,10\n")
    gov = ActionGovernor("e", audit=AuditChain(str(tmp_path / "a.jsonl")))
    with pytest.raises(ValueError, match="replayed"):
        PowerLimitActuator(ReplayBackend(p), gov, node="n1")


def test_node_name_cannot_alias_scopes(make_gov):
    with pytest.raises(ValueError):
        PowerLimitActuator(SimulatedBackend(), make_gov(), node="ws-01.gpu0")


# ---------------------------------------------------------------- replay
def test_replay_backend(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("t,index,uuid,name,energy_mj,power_mw,temp_c,util_gpu\n"
                 "0,0,GPU-a,RTX 8000,1000,200000,60,90\n1,0,GPU-a,RTX 8000,201000,200000,61,90\n"
                 "0,1,GPU-b,1080 Ti,,180000,70,50\n1,1,GPU-b,1080 Ti,,220000,71,60\n")
    b = ReplayBackend(p)
    m = GpuMonitor(b)
    m.poll()
    r = {x.index: x for x in m.poll()}
    assert r[0].label == "replayed" and r[0].energy_quality == "counter" and r[0].delta_j == pytest.approx(200.0)
    assert r[1].energy_quality == "estimated" and r[1].delta_j == pytest.approx(200.0)
    with pytest.raises(EOFError):
        m.poll()


@pytest.mark.parametrize("row,err", [("0,0,G,N,-5,1,1,1", "non-negative"), ("0,0,G,N,1e3,1,1,1", "non-negative"),
                                     ("nan,0,G,N,1,1,1,1", "bad time"), ("0,,G,N,1,1,1,1", "index"),
                                     ("0,0,G,N,1,1,1", "columns")])
def test_replay_is_strict(tmp_path, row, err):
    p = tmp_path / "t.csv"
    p.write_text("t,index,uuid,name,energy_mj,power_mw,temp_c,util_gpu\n" + row + "\n")
    with pytest.raises(ValueError, match=err):
        ReplayBackend(p)


def test_replay_time_must_not_go_backwards(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("t,index,uuid,name,energy_mj,power_mw,temp_c,util_gpu\n5,0,G,N,1,1,1,1\n4,0,G,N,2,1,1,1\n")
    with pytest.raises(ValueError, match="backwards"):
        ReplayBackend(p)


# ---------------------------------------------------------------- NVML binding against the stub library
@pytest.fixture(scope="module")
def stub_lib(tmp_path_factory):
    cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not cc or sys.platform.startswith("win"):
        pytest.skip("no C compiler to build the NVML stub")
    out = tmp_path_factory.mktemp("nvml") / "libfake_nvml_full.so"
    subprocess.run([cc, "-O1", "-shared", "-fPIC", str(HERE / "stubs" / "fake_nvml_full.c"), "-o", str(out)], check=True)
    return str(out)


def test_nvml_binding_reads_and_labels_stub(stub_lib):
    b = NvmlBackend(stub_lib)
    try:
        assert b.label == "simulated" and b.nv.source == stub_lib     # marker symbol: never "measured"
        assert b.nv.driver_version() == "999.99-fake"
        d0, d1 = b.devices()
        assert (d0.name, d0.energy_counter, d0.power_limit_range_mw, d0.mig_enabled) == ("Fake RTX 8000", True, (125000, 280000), None)
        assert d1.energy_counter is False and d1.default_power_limit_mw == 250000
        s = b.sample(0)
        procs = {p.pid: p for p in s.processes}
        assert procs[101].sm_util == 60 and procs[101].used_memory == 4 << 30 and procs[101].gpu_instance is None
        assert procs[202].used_memory is None and procs[202].gpu_instance == 1     # WDDM-style "not available"
        assert b.sample(1).processes == () and b.sample(1).energy_mj is None
        m = GpuMonitor(b)
        m.poll()
        r = {x.index: x for x in m.poll()}
        assert r[0].energy_quality == "counter" and r[0].delta_j == pytest.approx(25.0)
        assert r[1].energy_quality == "estimated"
        assert r[0].attributed_j[101] == pytest.approx(25.0 * 60 / 80)
        b.set_power_limit_mw(0, 200000)
        assert b.power_limit_mw(0) == 200000
        with pytest.raises(NvmlError) as e:
            b.set_power_limit_mw(0, 999999)
        assert e.value.code == 2
    finally:
        b.close()


def test_nvml_readback_mismatch_is_a_failure(stub_lib, make_gov, keys, monkeypatch):
    monkeypatch.setenv("IAISO_FAKE_NVML_STUCK_LIMIT", "1")
    b = NvmlBackend(stub_lib)
    try:
        gov = make_gov(tool_coefficient=0.02)
        a = PowerLimitActuator(b, gov, node="ws-01")
        a.enable("operator-ann")
        tok = keys[0].issue("agent-1", ["gpu.power_limit.ws-01"], execution_id="exec-1").token
        with pytest.raises(RuntimeError, match="reports"):
            a.set_limit(0, 150, "agent-1", token=tok)
        kinds = [json.loads(l)["kind"] for l in Path(gov.audit.path).read_text().splitlines()]
        assert "action.failed" in kinds
    finally:
        b.close()


def test_nvml_backwards_counter_from_driver(stub_lib, monkeypatch):
    b = NvmlBackend(stub_lib, indices=[0])
    try:
        m = GpuMonitor(b)
        m.poll()
        monkeypatch.setenv("IAISO_FAKE_NVML_BACKWARDS", "1")
        with pytest.raises(ValueError, match="backwards"):
            m.poll()
    finally:
        b.close()


def test_nvml_load_rules(tmp_path):
    with pytest.raises(NvmlError, match="absolute"):
        nvml.Nvml("libnvidia-ml.so.1")
    with pytest.raises(NvmlError, match="cannot load"):
        nvml.Nvml(str(tmp_path / "missing.so"))


@pytest.mark.parametrize("path,ok", [
    ("C:\\WINDOWS\\SYSTEM32\\nvml.dll", True),
    ("C:\\Windows\\System32\\DriverStore\\FileRepository\\nv_dispi.inf_amd64_1\\nvml.dll", True),
    ("C:\\Windows\\System32\\spool\\drivers\\color\\nvml.dll", False),
    ("C:\\Windows\\System32\\DriverStore\\nvml.dll", False),
    ("C:\\Windows\\System32\\DriverStore\\FileRepository\\..\\..\\Temp\\nvml.dll", False),
    ("C:\\Windows\\System32Evil\\nvml.dll", False),
    ("C:\\Users\\me\\nvml.dll", False),
    ("\\\\?\\C:\\Windows\\System32\\nvml.dll", False),
    ("C:/Windows/System32/nvml.dll", False),
    ("C:\\Windows\\System32", False),
    ("C:\\Windows\\System32\\", False),
])
def test_windows_trust_rule_matches_c(path, ok):
    """Same cases as iaiso-arm tests/test_win.c (WIN-D03)."""
    assert nvml.windows_path_trusted(path, "C:\\Windows\\system32") is ok


# ---------------------------------------------------------------- CLI
def test_cli_probe_simulated(capsys):
    assert cli.main(["probe", "--simulated", "Quadro RTX 8000", "GeForce GTX 1080 Ti", "--seconds", "0.05"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] and out["label"] == "simulated" and out["schema"] == "iaiso-fleet-result/1"
    q = {d["name"]: d["energy_quality"] for d in out["devices"]}
    assert q == {"Quadro RTX 8000": "counter", "GeForce GTX 1080 Ti": "estimated"}


def test_cli_probe_without_driver_reports_why(capsys, tmp_path):
    assert cli.main(["probe", "--lib", str(tmp_path / "none.so")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["available"] is False and "cannot load" in out["why"]
