# NVIDIA GPUs and local inference servers (0.2.0)

Battle 3, round 3 (decision GPU-D01). Two read-only signal sources feed the `ActionGovernor`, plus one governed
actuator. None of this is a safety function: it adds pressure, asks a person, or locks an agent's authority.

## GPUs: `iaiso_integrations.gpu`

```python
from iaiso_integrations.core import ActionGovernor
from iaiso_integrations.core.governor import SignalWatch
from iaiso_integrations.gpu import NvmlBackend, GpuMonitor, thermal_power_check, energy_budget_check

signals = SignalWatch(max_age_s=5)
gov = ActionGovernor("exec-1", signals=signals, verifier=consent_verifier)   # an iaiso ConsentVerifier
gpu = GpuMonitor(NvmlBackend(), signals=signals)        # watches gpu.0, gpu.1, ...
gov.checks += [thermal_power_check(gpu, max_temp_c=83), energy_budget_check(gpu, budget_j=3.6e6)]  # 1 kWh
# poll gpu.poll() every second from your loop; actions with signal_prefix="gpu" lock if a GPU stops reporting
```

| Reading | Source (NVML) | Quality |
|---|---|---|
| energy | `nvmlDeviceGetTotalEnergyConsumption` (Volta and later: RTX 8000, A4500, RTX 3090) | `counter` |
| energy without the counter | trapezoid over `nvmlDeviceGetPowerUsage` (Pascal: GTX 1080 Ti) | `estimated`: poll at 1 s or faster; on Ampere and later, power is a 1 s average |
| per-process energy | device energy split by SM utilisation (`nvmlDeviceGetProcessUtilization`) | an attribution estimate; processes without samples get none |
| temperature, utilisation, memory, MIG ids | the matching NVML queries | as reported; under WDDM (Windows) per-process memory is "not available" and stays `None` |

Labels: `measured` only when the loaded library is root-owned and not writable by others (Linux), or sits in
System32 or `System32\DriverStore\FileRepository` (Windows). A stub, or any other location, is labelled `simulated`.
`SimulatedBackend` and `ReplayBackend` carry their own labels.

### Power-limit actuator

```python
from iaiso_integrations.gpu import PowerLimitActuator
act = PowerLimitActuator(backend, gov, node="ws-threadripper")
act.enable("operator-name")                              # off until an operator turns it on
act.set_limit(0, 220, agent_id="agent-1", token=consent_token)   # scope gpu.power_limit.ws-threadripper.gpu0
act.restore("operator-name")                             # every changed GPU back to its original limit
```

- The governor must have a consent `verifier`; the actuator refuses one without it (otherwise no token is checked).
- The limit must be within the board's NVML range.
- Raising it above the board's default limit is an intervention point: a person approves that exact change.
- The limit is read back after it is set.
- Setting a limit needs root (Linux) or an elevated prompt (Windows).

### CLI

```bash
iaiso-gpu probe                       # JSON: label, library path, driver, each GPU's energy quality, limits, MIG
iaiso-gpu probe --simulated "GeForce GTX 1080 Ti"
iaiso-gpu watch --seconds 30 --interval 1
```

The fleet lab's `gpu-probe` job runs `iaiso-gpu probe` on every machine.

## AMD GPUs (`AmdSmiBackend`)

```python
from iaiso_integrations.gpu import AmdSmiBackend, GpuMonitor
amd = GpuMonitor(AmdSmiBackend(), signals=signals)       # watches amdgpu.0, amdgpu.1, ... (NVIDIA uses gpu.<i>)
```

- This backend reads energy from `amdsmi_get_energy_count` (accumulator times resolution, in microjoules). It works
  on Linux bare metal with ROCm's AMD SMI installed. AMD documents no energy counter for VM guests.
- Power, temperature and board names are `None`, and power limits are not exposed (the actuator refuses).
- Windows Radeon through ADLX is not built.
- **Not validated on Radeon hardware.** `iaiso-gpu probe` reports `validated_on_hardware: false` until a fleet
  result exists.

## Inference servers

```python
from iaiso_integrations.inference import InferenceMonitor, VLLM, LLAMACPP, backpressure_check
vllm = InferenceMonitor("http://127.0.0.1:8000/metrics", VLLM, signals=signals)
llama = InferenceMonitor("http://192.168.1.20:8080/metrics", LLAMACPP, signals=signals)   # llama-server --metrics
gov.checks += [backpressure_check(vllm), backpressure_check(llama, max_waiting=4)]
```

| Profile | Running | Waiting | KV cache | Tokens |
|---|---|---|---|---|
| vLLM | `vllm:num_requests_running` | `vllm:num_requests_waiting` | `vllm:kv_cache_usage_perc` (0 to 1) | `vllm:prompt_tokens_total`, `vllm:generation_tokens_total` |
| llama.cpp | `llamacpp:requests_processing` | `llamacpp:requests_deferred` | not exported | `llamacpp:prompt_tokens_total`, `llamacpp:tokens_predicted_total` |

Fetch rules:

- Hosts must be IP addresses (loopback or private LAN) or `localhost` unless `allow_public=True`. DNS names are refused, so a name cannot be re-pointed at another host between check and fetch.
- Credentials in the URL are refused, and redirects are not followed.
- Requests have a 2 s timeout and a 2 MB cap, and never go through the system proxy.

A malformed metrics line raises, so a corrupted scrape cannot be read as zero. If token counters go down (a server
restart), the monitor re-baselines and counts the restart.

## Not proven

- No physical GPU or driver was used. NVML calls were exercised against a stub library compiled from
  `tests/stubs/fake_nvml_full.c`, which checks the struct layouts and the error paths, not driver behaviour.
- MIG and vGPU, NVML per-process utilisation on Windows (WDDM), and power-limit setting on GeForce boards are
  unvalidated until the fleet lab records them.
- No real vLLM or llama.cpp server was contacted. The metric names come from the pinned docs.
- AMD SMI was exercised against a stub (`tests/stubs/fake_amdsmi.c`) only.
