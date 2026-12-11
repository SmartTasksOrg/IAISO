# NVIDIA GPUs

**Status:** energy read on one real NVIDIA GPU under Windows; telemetry, budgets, a consent-gated power cap and
inference-server backpressure tested against stubs, simulators and fixtures. Per-card fleet results pending.

## Code

| What | Where |
|---|---|
| Layer 0 energy provider in C (NVML loaded at run time; Linux and Windows) | [`iaiso-hw/src/gpu/nvidia/nvml.c`](../../src/gpu/nvidia/nvml.c) |
| NVML binding in Python (labelled telemetry, energy from the counter or estimated from power) | [`iaiso-integrations/.../gpu/nvidia/nvml.py`](../../../iaiso-integrations/src/iaiso_integrations/gpu/nvidia/nvml.py) |
| `NvmlBackend`: devices, samples, per-process energy attribution | [`gpu/nvidia/backend.py`](../../../iaiso-integrations/src/iaiso_integrations/gpu/nvidia/backend.py) |
| Thermal/power and energy-budget checks; power-limit actuator (consent-gated, off by default) | [`gpu/monitor.py`](../../../iaiso-integrations/src/iaiso_integrations/gpu/monitor.py), [`gpu/actuator.py`](../../../iaiso-integrations/src/iaiso_integrations/gpu/actuator.py) |
| vLLM and llama.cpp metrics as signals (queue and KV-cache backpressure) | [`inference/`](../../../iaiso-integrations/src/iaiso_integrations/inference/__init__.py) |
| Per-pod GPU energy (dcgm-exporter) and per-process GPU time (DRM fdinfo) | [`containment/`](../../../iaiso-integrations/src/iaiso_integrations/containment/) |

Guide: [`iaiso-integrations/docs/GPU.md`](../../../iaiso-integrations/docs/GPU.md).

## Tested in CI

| Job | What runs |
|---|---|
| `iaiso-hw (x86_64)` | the C provider against a stub NVML library that marks itself, so its readings are labelled `simulated` (`test_energy`; Linux only) |
| `iaiso-hw (Windows, MSVC)` | builds the Windows NVML loader and its DLL trust rule (`test_win`); no NVML stub on Windows |
| `iaiso-integrations (main)` | GPU, inference and containment tests (276 in the suite), with simulated GTX 1080 Ti, RTX 3090, Quadro RTX 8000 and RTX A4500 |

## Measured on real hardware

| Machine | Result | Evidence |
|---|---|---|
| Threadripper 3970X workstation, Windows, 2026-12-10 | `nvml` measured: 24,801,000 µJ over 0.215 s = 115.1 W (probe snapshot) | [manual run](../../evidence/manual/2026-12-10-threadripper-3970x/README.md) |

NVML's total-energy counter needs Volta or later. On the GTX 1080 Ti (Pascal), energy is estimated from power and
labelled as an estimate.

## Not proven yet

- Fleet results per card: RTX 3090, RTX A4500, Quadro RTX 8000, GTX 1080 Ti.
- The power-limit actuator on a real card.
- vLLM and llama.cpp backpressure against live servers.

## Run it

```
python -m iaiso_integrations.gpu.cli probe --seconds 2     # read-only; every reading labelled
```
