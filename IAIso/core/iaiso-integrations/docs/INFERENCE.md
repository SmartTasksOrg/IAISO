# Inference-server signals

`iaiso_integrations.inference` turns a model server's own metrics into governor signals: a governed agent slows down or
escalates when the server it depends on is saturated. Everything here is **read-only** — metrics are fetched over plain
HTTP from a loopback or private-LAN host (set `allow_public=True` to override), with a timeout, a size cap and no
redirects. A failed poll is raised and the server's signal goes stale, so a `SignalWatch` locks governed actions until
readings return (fail closed).

## Server profiles

A `ServerProfile` names the metrics to read. All five metric fields are optional except that a profile must set
`running` or `waiting` (so there is a backpressure signal), and must set both token counters or neither.

| profile | running | waiting | kv_usage | tokens | origin |
|---|---|---|---|---|---|
| `VLLM` | yes | yes | yes | yes | battle 3, tested |
| `LLAMACPP` | yes | yes | — | yes | battle 3, tested |
| `TGI` | `tgi_batch_current_size` | `tgi_queue_size` | — | input/generated `_sum` | composer build |
| `SGLANG` | `sglang:num_running_reqs` | `sglang:num_queue_reqs` | `sglang:token_usage` | yes | composer build |
| `RAYSERVE` | `ray_serve_replica_processing_queries` | `ray_serve_deployment_queued_queries` | — | — | composer build |
| `TRITON` | — | `nv_inference_pending_request_count` | — | — | composer build |

The rows marked **composer build** were added in-session, not through a governed sprint battle. The machinery they ride
on (`InferenceMonitor`, `backpressure_check`) is the tested battle-3 code; what is new is data (metric names) plus making
the running/token fields optional.

## Confirm the metric names against your deployment

Prometheus metric names drift across server releases. Before relying on a profile, scrape the server's `/metrics` once
and confirm each name the profile uses is present — a missing required metric raises `MetricsError` on the first poll
(it never reads as zero). The fixtures in `tests/test_inference_more.py` are representative, not authoritative for your
version.

## Known limitations

- **Triton (TensorRT-LLM backend).** Triton *core* exposes only a pending-request gauge, which the `TRITON` profile
  reads as `waiting`. Its TensorRT-LLM backend exposes the richer signals — active requests and KV-cache block use — but
  keyed by Prometheus **label** (e.g. `nv_trt_llm_request_metrics{request_type="active"}`) rather than by distinct metric
  name. The current parser aggregates by name only, so those are not yet expressible as a `ServerProfile`; label-aware
  scraping is the follow-up. Until then, `TRITON` gives queue-depth backpressure, not KV-cache escalation.
- **Ollama.** Ollama exposes no request-queue or token-rate metrics endpoint (only loaded-model info via `/api/ps`), so
  there is no honest backpressure signal to read. No profile is shipped rather than inventing one.
