# iaiso-integrations (experimental, 0.3.0)

IAIso governance for the places AI agents act: **OT/SCADA control systems**, **CNC machine tools** and **AI agent
frameworks**, and for the hardware they run on: **NVIDIA and AMD GPUs**, **local model servers** (vLLM, llama.cpp)
and **containers, VMs and Kubernetes** (status per platform: [../PLATFORMS.md](../PLATFORMS.md)). One action governor decides every governed action the same way, whether it is a setpoint write, an
NC program upload or a tool call:

| Decision | When |
|---|---|
| `allow` | consent scope granted, every check passed, pressure below the escalation threshold |
| `escalate` | pressure above the escalation threshold, or a check marked an intervention point: a person must approve **this exact action** (approval is single-use, expires, and is bound to the action's SHA-256 digest; agents cannot approve themselves) |
| `deny` | no consent token, wrong subject or scope, or a domain check refused it. Denied attempts still add pressure: probing is not free |
| `locked` | pressure reached the release threshold, or a watched signal went stale: the agent's authority is removed until an operator resets |

Every request, decision, approval and result goes into a hash-chained JSONL audit with the agent as its own subject
(`iaiso-audit verify audit.jsonl` re-checks it offline).

**IAIso is not a safety function.** It governs what an AI proposes. Interlocks, safety instrumented systems, e-stop,
safe torque off and certified functional safety stay outside it and must keep working with IAIso absent.

## Install

`iaiso-integrations` is **not published on PyPI**, and the name is not held by the maintainers: never install it by
name from a registry (whoever registers the name first would be installed; SC-D01). Install from your clone:

```bash
python -m pip install "./IAIso/core/iaiso-python" "./IAIso/core/iaiso-integrations[opcua,modbus]"     # OT gateway
python -m pip install "./IAIso/core/iaiso-python" "./IAIso/core/iaiso-integrations[opcua]"            # CNC (MTConnect needs no extra)
python -m pip install "./IAIso/core/iaiso-python" "./IAIso/core/iaiso-integrations[mcp,langgraph]"    # agents; also crewai, autogen, ag2, openai-agents, claude-agent-sdk, smarttasks
```

Tested versions of every optional dependency are pinned in `constraints/tested.txt`; add `-c IAIso/core/iaiso-integrations/constraints/tested.txt`
to install exactly what the test suite ran against. CrewAI needs its own environment (`constraints/tested-crewai.txt`).

## Packages

| Module | What it is | Guide |
|---|---|---|
| `iaiso_integrations.core` | `ActionGovernor`, approvals, audit chain, tighten-only profiles | this file |
| `iaiso_integrations.ot` | `ConduitGateway`: the AI zone's only write path into a control zone; OPC UA and Modbus adapters; one-way publisher; simulated plant; lab demo | [docs/OT.md](docs/OT.md) |
| `iaiso_integrations.cnc` | MTConnect and umati readers; governed NC program upload (ISO G-code and HEIDENHAIN Klartext checks, hash-bound consent and approvals, DNC share and OPC UA FileSystem transports); HEIDENHAIN mapping template (unverified) | [docs/CNC.md](docs/CNC.md) |
| `iaiso_integrations.agents` | `ToolGate` and adapters: MCP governing gateway, LangGraph, CrewAI, AutoGen, AG2, OpenAI Agents SDK, Claude Agent SDK hooks, SmartGate / SmartFabric / SmartAgency | [docs/AGENTS.md](docs/AGENTS.md) |
| `iaiso_integrations.gpu` | by vendor since 0.3.0: `gpu.nvidia` (NVML, ctypes, loaded at run time) and `gpu.amd` (AMD SMI); labelled telemetry, energy from the counter or estimated from power (GTX 1080 Ti), per-process energy attribution, thermal/power and energy-budget checks, a consent-gated power-limit actuator (off by default); `iaiso-gpu probe` | [docs/GPU.md](docs/GPU.md) |
| `iaiso_integrations.inference` | vLLM and llama.cpp `/metrics` as signals: queue and KV-cache backpressure, token deltas, stale metrics lock (LAN-only fetch, no redirects) | [docs/GPU.md](docs/GPU.md#inference-servers) |
| `iaiso_integrations.containment` | containers, VMs, Kubernetes: cgroup v2 limits and throttling, DRM fdinfo per-process GPU engine time, Windows Job Object accounting, platform facts (container/VM/WSL), dcgm-exporter per-pod GPU energy, GPU allocations per pod; read-only | [docs/CONTAINERS.md](docs/CONTAINERS.md) |
| `iaiso_integrations.gauge` | Pressure Gauge adapters (battle 4): Broadcom SoCs (Raspberry Pi firmware state), PSI, netdev, Broadcom switches (SAI / SONiC), PCIe AER, devlink, MegaRAID, Emulex, the accelerator contract, vSphere; node gauge and fleet / organisation / jurisdiction roll-up | [docs/GAUGE.md](docs/GAUGE.md) |
| `iaiso_integrations.kits` | read-only kits for your own equipment (`ot_kit`, `cnc_kit`) and `bundle` (packages a results folder: redacts hosts, IPs, users; refuses keys) | [docs/KITS.md](docs/KITS.md) |

Threats, mitigations and the tests that prove them: [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Quick start (OT, simulated plant)

```bash
python -m iaiso_integrations.ot.demo        # tank + pump over OPC UA; ends with a prompt-injected agent locked out
```

## Tests

```bash
cd IAIso/core/iaiso-integrations && PYTHONPATH=src:../iaiso-python python -m pytest -q tests   # 553 tests locally in battle 4 (some skip without cgroup v2 or root), including hypothesis fuzzing
PYTHONPATH=src python -m pytest -q tests_crewai                                      # in a separate environment with [crewai]
```

CI runs both (`.github/workflows/ci.yml`, job `integrations`) with the pinned versions in `constraints/`.

## Status

Experimental 0.3.0 (0.1.0 in battle 2; GPU, inference and containment added in battle 3 as 0.2.0; GPU code by vendor
in 0.3.0); release decision, gates and not-proven list in [docs/RELEASE_GATES.md](docs/RELEASE_GATES.md). OT and CNC are
tested against simulators only (OPC UA via asyncua, Modbus via pymodbus, both on localhost). GPU energy has been read
on one real NVIDIA GPU, through the C hardware layer (see [../PLATFORMS.md](../PLATFORMS.md)); the Python GPU, inference
and containment code is tested against stubs, simulated cards, recorded metrics and fixtures.
The Pressure Gauge adapters (battle 4) are tested on public sample data and fake device trees only ([docs/GAUGE.md](docs/GAUGE.md#not-validated)).
Not proven: any real PLC or RTU, DNP3, IEC 61850, OPC UA security modes against a real server, any real CNC control
(HEIDENHAIN mapping unverified, Klartext subset unconfirmed), the draft compliance profiles (no assessor has reviewed them).
