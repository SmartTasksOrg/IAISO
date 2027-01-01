"""In-session composer build (not a governed battle): more inference-server profiles - TGI, SGLang, Ray Serve and
Triton - against the same read-only InferenceMonitor. Recorded metric text only; no server is contacted. Metric names
mirror each server's docs and are the thing to confirm against a deployed version; these tests prove the pipeline
(parse -> deltas -> backpressure) is correct for the profile shapes, token-bearing and token-less alike."""
import pytest

from conftest import FakeClock
from iaiso_integrations.core.actions import Action, Decision
from iaiso_integrations.core.governor import SignalWatch
from iaiso_integrations.inference import (RAYSERVE, SGLANG, TGI, TRITON, InferenceMonitor, MetricsError, ServerProfile,
                                          backpressure_check, parse_prometheus)

TGI_TEXT = """# TYPE tgi_batch_current_size gauge
tgi_batch_current_size 5
tgi_queue_size 12
tgi_request_input_length_sum 4000
tgi_request_generated_tokens_sum 900
"""
SGLANG_TEXT = """sglang:num_running_reqs 4
sglang:num_queue_reqs 9
sglang:token_usage 0.96
sglang:prompt_tokens_total 2000
sglang:generation_tokens_total 500
"""
RAYSERVE_TEXT = """ray_serve_replica_processing_queries{deployment="llm"} 3
ray_serve_deployment_queued_queries{deployment="llm"} 11
"""
TRITON_TEXT = """nv_inference_pending_request_count{model="m"} 7
nv_inference_pending_request_count{model="n"} 2
"""


def test_tgi_tokens_and_deltas():
    seq = [parse_prometheus(TGI_TEXT),
           parse_prometheus(TGI_TEXT.replace("4000", "4500").replace("900", "1000"))]
    it = iter(seq)
    m = InferenceMonitor("http://127.0.0.1:8080/metrics", TGI, fetch=lambda u: next(it))
    r0 = m.poll()
    assert (r0.server, r0.running, r0.waiting, r0.kv_usage) == ("tgi", 5, 12, None)
    assert r0.prompt_tokens_delta == 0 and r0.generated_tokens_delta == 0
    r1 = m.poll()
    assert r1.prompt_tokens_delta == 500 and r1.generated_tokens_delta == 100


def test_sglang_kv_usage_and_backpressure_escalates(make_gov):
    clk = FakeClock()
    sig = SignalWatch(max_age_s=5.0, clock=clk)
    m = InferenceMonitor("http://127.0.0.1:30000/metrics", SGLANG, signals=sig, fetch=lambda u: parse_prometheus(SGLANG_TEXT))
    r = m.poll()
    assert r.server == "sglang" and r.running == 4 and r.waiting == 9 and r.kv_usage == 0.96
    gov = make_gov(verifier=False)
    gov.signals = sig
    gov.checks.append(backpressure_check(m))
    v = gov.evaluate(Action("tool.call", "llm", "tool.llm", "a1", {"n": 1}, signal_prefix="inference"))
    assert v.decision == Decision.ESCALATE and "96% full" in v.reason


def test_rayserve_has_no_tokens_waiting_drives_risk():
    m = InferenceMonitor("http://127.0.0.1:8000/metrics", RAYSERVE, fetch=lambda u: parse_prometheus(RAYSERVE_TEXT))
    r = m.poll()
    assert r.server == "ray-serve" and r.running == 3 and r.waiting == 11
    assert r.prompt_tokens_delta is None and r.generated_tokens_delta is None and r.kv_usage is None
    chk = backpressure_check(m, max_waiting=8.0)
    cr = chk(Action("tool.call", "llm", "tool.llm", "a1"))
    assert cr.risk == 1.0 and "11 requests waiting" in cr.reason        # 11 >= max_waiting


def test_triton_pending_only_sums_models_and_requires_the_gauge():
    m = InferenceMonitor("http://127.0.0.1:8002/metrics", TRITON, fetch=lambda u: parse_prometheus(TRITON_TEXT))
    r = m.poll()
    assert r.server == "triton" and r.running is None and r.waiting == 9    # 7 + 2 over the two models
    bad = InferenceMonitor("http://127.0.0.1:8002/metrics", TRITON, fetch=lambda u: {"something_else": 1.0})
    with pytest.raises(MetricsError, match="missing"):
        bad.poll()


def test_profile_invariants():
    with pytest.raises(ValueError, match="running or a waiting"):
        ServerProfile("bad", None, None, None, None, None)
    with pytest.raises(ValueError, match="both token metrics or neither"):
        ServerProfile("halftokens", "r", None, None, "prompt_only", None)
