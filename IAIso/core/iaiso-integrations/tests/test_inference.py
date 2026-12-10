"""Battle 3 round 3 (GPU-D01): vLLM and llama.cpp metrics as governor signals. A real HTTP server on 127.0.0.1 serves
recorded metric text; no model server is contacted."""
import http.server
import threading

import pytest

from conftest import FakeClock
from iaiso_integrations.core.actions import Action, Decision
from iaiso_integrations.core.governor import SignalWatch
from iaiso_integrations.inference import (LLAMACPP, VLLM, InferenceMonitor, MetricsError, backpressure_check,
                                          fetch_metrics, parse_prometheus)

VLLM_TEXT = """# HELP vllm:num_requests_running Number of requests currently running.
# TYPE vllm:num_requests_running gauge
vllm:num_requests_running{model_name="m"} 3.0
vllm:num_requests_waiting{model_name="m"} 10.0
vllm:kv_cache_usage_perc{model_name="m"} 0.97
vllm:prompt_tokens_total{model_name="m"} 1200.0
vllm:generation_tokens_total{model_name="m",engine="0"} 300.0
vllm:generation_tokens_total{model_name="m",engine="1"} 200.0
vllm:some_histogram_bucket{le="+Inf"} NaN
"""
LLAMA_TEXT = """# HELP llamacpp:prompt_tokens_total Number of prompt tokens processed.
llamacpp:prompt_tokens_total 4000
llamacpp:tokens_predicted_total 900
llamacpp:requests_processing 1
llamacpp:requests_deferred 0
"""


def test_parse_sums_label_sets_and_skips_nan():
    m = parse_prometheus(VLLM_TEXT)
    assert m["vllm:generation_tokens_total"] == 500.0 and m["vllm:kv_cache_usage_perc"] == 0.97
    assert "vllm:some_histogram_bucket" not in m


@pytest.mark.parametrize("bad", ["vllm:x{a=\"b\"} notanumber", "{} 1", "9bad 1", "x 1 2 3"])
def test_parse_refuses_malformed_lines(bad):
    with pytest.raises(MetricsError):
        parse_prometheus(bad)


def test_parse_limits():
    with pytest.raises(MetricsError, match="too large"):
        parse_prometheus("x 1\n" * 600_000)


@pytest.mark.parametrize("url,err", [("ftp://127.0.0.1/metrics", "http"), ("http://user:pw@127.0.0.1/metrics", "credentials"),
                                     ("http://8.8.8.8/metrics", "not loopback"), ("http://example.com/metrics", "not loopback")])
def test_fetch_refuses_urls(url, err):
    with pytest.raises(MetricsError, match=err):
        fetch_metrics(url)


@pytest.fixture
def server():
    state = {"body": VLLM_TEXT, "status": 200, "location": None}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(state["status"])
            if state["location"]:
                self.send_header("Location", state["location"])
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(state["body"].encode())

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/metrics", state
    srv.shutdown()


def test_fetch_from_local_server_and_no_redirects(server):
    url, state = server
    assert fetch_metrics(url)["vllm:num_requests_running"] == 3.0
    state.update(status=302, location="http://8.8.8.8/metrics", body="")
    with pytest.raises(MetricsError):
        fetch_metrics(url)
    state.update(status=500, location=None)
    with pytest.raises(MetricsError):
        fetch_metrics(url)


def test_monitor_deltas_restart_and_missing():
    seq = [parse_prometheus(VLLM_TEXT),
           parse_prometheus(VLLM_TEXT.replace("1200.0", "1500.0").replace("300.0", "350.0")),
           parse_prometheus(VLLM_TEXT.replace("1200.0", "10.0")),
           {"vllm:num_requests_running": 1.0}]
    it = iter(seq)
    m = InferenceMonitor("http://127.0.0.1:8000/metrics", VLLM, fetch=lambda u: next(it))
    first = m.poll()
    assert (first.prompt_tokens_delta, first.generated_tokens_delta, first.waiting, first.kv_usage) == (0, 0, 10.0, 0.97)
    r = m.poll()
    assert r.prompt_tokens_delta == 300 and r.generated_tokens_delta == 50
    r = m.poll()                                           # counter went down: server restarted
    assert r.prompt_tokens_delta == 0 and m.restarts == 1
    with pytest.raises(MetricsError, match="missing"):
        m.poll()


def test_llamacpp_profile():
    m = InferenceMonitor("http://127.0.0.1:8080/metrics", LLAMACPP, fetch=lambda u: parse_prometheus(LLAMA_TEXT))
    r = m.poll()
    assert r.server == "llama.cpp" and r.running == 1 and r.waiting == 0 and r.kv_usage is None


def test_backpressure_escalates_and_stale_locks(make_gov):
    clk = FakeClock()
    sig = SignalWatch(max_age_s=5.0, clock=clk)
    m = InferenceMonitor("http://127.0.0.1:8000/metrics", VLLM, signals=sig, fetch=lambda u: parse_prometheus(VLLM_TEXT))
    gov = make_gov(verifier=False)
    gov.signals = sig
    gov.checks.append(backpressure_check(m))
    act = Action("tool.call", "llm", "tool.llm", "agent-1", signal_prefix="inference")
    assert gov.evaluate(act).decision == Decision.LOCKED           # no reading yet: fail closed
    m.poll()
    v = gov.evaluate(Action("tool.call", "llm", "tool.llm", "agent-1", {"n": 1}, signal_prefix="inference"))
    assert v.decision == Decision.ESCALATE and "KV cache 97% full" in v.reason
    clk.advance(6.0)
    assert gov.evaluate(Action("tool.call", "llm", "tool.llm", "agent-1", {"n": 2}, signal_prefix="inference")).decision == Decision.LOCKED
