"""Battle 3 round 7: defects found by the independent verifier (F05, F09, F10, F11, F13, F14, F15), each failing first."""
import pytest

from conftest import FakeClock
from iaiso_integrations.containment import gpu_allocations
from iaiso_integrations.core import ActionGovernor, AuditChain
from iaiso_integrations.gpu import PowerLimitActuator, SimulatedBackend, cli
from iaiso_integrations.inference import VLLM, InferenceMonitor, backpressure_check
from iaiso_integrations.core.actions import Action, Decision


def test_f05_actuator_refuses_a_governor_that_cannot_check_consent(tmp_path):
    gov = ActionGovernor("e", audit=AuditChain(str(tmp_path / "a.jsonl")))          # no verifier: consent unchecked
    with pytest.raises(ValueError, match="consent"):
        PowerLimitActuator(SimulatedBackend(), gov, node="ws-01")


def test_f09_native_sidecars_count_with_the_app_containers():
    pod = {"items": [{"metadata": {"namespace": "ai", "name": "p"}, "spec": {"nodeName": "n",
        "initContainers": [{"restartPolicy": "Always", "resources": {"limits": {"nvidia.com/gpu": "1"}}},
                           {"resources": {"limits": {"nvidia.com/gpu": "1"}}}],
        "containers": [{"resources": {"limits": {"nvidia.com/gpu": "1"}}}]}, "status": {"phase": "Running"}}]}
    # sidecar 1 runs beside the app's 1 -> 2; the plain init container runs beside the sidecar only -> 2; max = 2
    assert gpu_allocations(pod)[0]["gpus"] == {"nvidia.com/gpu": 2}


def test_f10_kv_cache_gauge_is_the_busiest_engine_not_the_sum(make_gov):
    text = ('vllm:num_requests_running{engine="0"} 1\nvllm:num_requests_running{engine="1"} 1\n'
            'vllm:kv_cache_usage_perc{engine="0"} 0.5\nvllm:kv_cache_usage_perc{engine="1"} 0.5\n'
            'vllm:prompt_tokens_total{engine="0"} 1\nvllm:generation_tokens_total{engine="0"} 1\n')
    m = InferenceMonitor("http://127.0.0.1:8000/metrics", VLLM, fetch_text=lambda u: text)
    r = m.poll()
    assert r.kv_usage == pytest.approx(0.5) and r.running == 2
    gov = make_gov(verifier=False)
    gov.checks.append(backpressure_check(m))
    assert gov.evaluate(Action("tool.call", "x", "tool.x", "agent-1")).decision == Decision.ALLOW


def test_f11_two_actuators_on_one_governor(make_gov, keys):
    gov = make_gov(tool_coefficient=0.02)
    b1, b2 = SimulatedBackend(["RTX A4500"]), SimulatedBackend(["GeForce RTX 3090"])
    a1, a2 = PowerLimitActuator(b1, gov, node="ws-01"), PowerLimitActuator(b2, gov, node="ws-02")
    for a in (a1, a2):
        a.enable("operator-ann")
    tok = keys[0].issue("agent-1", ["gpu.power_limit"], execution_id="exec-1").token
    assert a1.set_limit(0, 150, "agent-1", token=tok)["after_mw"] == 150000
    assert a2.set_limit(0, 300, "agent-1", token=tok)["after_mw"] == 300000


def test_f13_gpu_probe_records_platform_facts(capsys):
    import json
    cli.main(["probe", "--simulated", "RTX A4500", "--seconds", "0.05"])
    out = json.loads(capsys.readouterr().out)
    assert {"container", "virtual_machine"} <= set(out["platform"])


def test_f14_job_object_struct_sizes():
    from iaiso_integrations.containment import winjob
    assert winjob.BASIC_ACCOUNTING_SIZE == 48 and winjob.CPU_RATE_SIZE == 8


def test_f15_version_is_consistent():
    import iaiso_integrations
    assert iaiso_integrations.__version__ == "0.3.0"   # 0.3.0: gpu/ by vendor (layout only)
