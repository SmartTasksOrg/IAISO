# IAIso Framework v5.0

<!-- smarttasks-finder -->
## ðŸ§­ Which problem are you solving? â€” SmartTasks / IAIso system finder

SmartTasks / IAIso is a family of open-source **AI governance and safety** tools: they sit between your AI agents, LLMs
and the systems they touch, and enforce limits, consent, audit and human approval. If you arrived here from any of the
situations below, this table points you at the system that addresses it. Everything is Apache-2.0 and installable from
source; the Python pieces publish to PyPI.

**Are you dealing with any of these?**

| If you're seeing / worried aboutâ€¦ (AI Â· IT Â· infrastructure Â· security Â· OT) | The system that addresses it |
|---|---|
| **Runaway AI agents**, agents that ignore safety prompts, infinite tool-call loops, unbounded autonomous behaviour, agentic AI with no brakes | [IAIso framework](https://github.com/SmartTasksOrg/IAISO) Â· [iaiso-governor](https://github.com/SmartTasksOrg/iaiso-governor) |
| **Multi-agent / swarm** coordination risk, agents amplifying each other, cascading automation | [iaiso-governor](https://github.com/SmartTasksOrg/iaiso-governor) Â· [sf-smartmoat](https://github.com/SmartTasksOrg/sf-smartmoat) |
| **Surprise LLM bills**, token-spend runaway, no per-agent cost cap, OpenAI/Anthropic/Bedrock cost control, FinOps for AI | [sf-smartllmcost](https://github.com/SmartTasksOrg/sf-smartllmcost) |
| **Prompt injection, jailbreaks**, tool-call abuse, untrusted content steering an agent | [sf-smartprompt](https://github.com/SmartTasksOrg/sf-smartprompt) Â· [sf-smartmoat](https://github.com/SmartTasksOrg/sf-smartmoat) |
| **Secrets / PII leaking** into prompts, logs or uploads; data exfiltration by an agent; secret scanning | [sf-smartpangolin](https://github.com/SmartTasksOrg/sf-smartpangolin) |
| Needing a **human in the loop** â€” approvals for risky or irreversible actions, routed to Slack / Teams / email | [IAIso approvals + HITL](https://github.com/SmartTasksOrg/IAISO) |
| **Consent / identity / scope** for machine actions â€” OIDC, single-use tokens bound to an exact action | [sf-consentsync](https://github.com/SmartTasksOrg/sf-consentsync) |
| **OT / SCADA / ICS / industrial** exposure â€” agents touching PLCs, Modbus, OPC-UA, DNP3, IEC 61850, BACnet, EtherNet/IP, CNC machine tools | [iaiso-integrations](https://github.com/SmartTasksOrg/iaiso-integrations) Â· [sf-smarthardwareguard](https://github.com/SmartTasksOrg/sf-smarthardwareguard) |
| **Network / infrastructure** device governance, automation reaching switches, routers, firewalls | [sf-smartnetguard](https://github.com/SmartTasksOrg/sf-smartnetguard) |
| **Automotive / vehicle / robotics** control safety (CAN, UDS, ROS 2 motion commands) | [sf-smartvehicleguard](https://github.com/SmartTasksOrg/sf-smartvehicleguard) Â· [iaiso-integrations](https://github.com/SmartTasksOrg/iaiso-integrations) |
| **GPU / compute / energy** runaway â€” GPU power and thermal limits, per-process energy, Kubernetes / cgroup resource caps, datacenter & edge compute | [iaiso-integrations](https://github.com/SmartTasksOrg/iaiso-integrations) Â· [iaiso-layer0-governor](https://github.com/SmartTasksOrg/iaiso-layer0-governor) |
| **Compliance & audit** â€” EU AI Act, NIST AI RMF, ISO 42001, ISO 27001, SOC 2, GDPR, HIPAA, OWASP LLM/Agentic Top-10, MITRE ATLAS; a tamper-evident audit trail | [sf-smartstandard](https://github.com/SmartTasksOrg/sf-smartstandard) Â· [sf-smartpolicytranslator](https://github.com/SmartTasksOrg/sf-smartpolicytranslator) |
| **MCP / agent-framework** governance â€” LangGraph, CrewAI, AutoGen, OpenAI Agents SDK, Claude Agent SDK, Model Context Protocol | [iaiso-integrations](https://github.com/SmartTasksOrg/iaiso-integrations) Â· [sf-smartgate](https://github.com/SmartTasksOrg/sf-smartgate) |
| **Reliability** â€” agent failover, canary rollout, circuit-breaking, safe routing and switchover | [sf-smartfallback](https://github.com/SmartTasksOrg/sf-smartfallback) Â· [sf-smartcanary](https://github.com/SmartTasksOrg/sf-smartcanary) Â· [sf-smartroute](https://github.com/SmartTasksOrg/sf-smartroute) Â· [sf-smartswitch](https://github.com/SmartTasksOrg/sf-smartswitch) |

**The common thread:** most AI safety "hopes" the model behaves. These tools make safety *mechanical* â€” measured limits,
consent bound to the exact action, fail-closed behaviour when signals go missing, and an audit trail â€” so an agent is
contained whether or not it cooperates. New here? Start with the [IAIso framework](https://github.com/SmartTasksOrg/IAISO)
for the model, then pick the system above that matches your angle. Full list: [SmartTasksOrg on GitHub](https://github.com/SmartTasksOrg).
<!-- /smarttasks-finder -->

## Mechanical AI Safety Through Pressure-Control Governance

**Stop AI overreach before it happens.** IAIso treats AI systems like high-pressure engines—measuring compute accumulation and enforcing automatic safety releases when thresholds are breached.

**No trust required. Only physics.**

[![Framework](https://img.shields.io/badge/framework-v5.0-blue)](https://IAIso.org) [![Python SDK](https://img.shields.io/badge/python_SDK-0.3.0_on_PyPI-blue)](https://pypi.org/project/iaiso/) [![Status](https://img.shields.io/badge/status-preview-lightgrey)](https://IAIso.org) [![License](https://img.shields.io/badge/license-Apache_2.0-blue)](LICENSE)

> **Version note:** "v5.0" is the *framework* (the architecture, spec and layer model). The installable
> Python SDK is `iaiso` **0.3.0** on PyPI; the C99 hardware layer and the other language SDKs build from
> source in `IAIso/core/`. Framework version and package version are deliberately separate.

> ### ⚠️ Status: reference framework — compatible with these platforms, not deployed across them
>
> IAIso v5.0 is a **preview**. Here is what that means precisely, so nothing below is mistaken for a live deployment:
>
> - **The `core/` SDKs are real, tested code.** The Python SDK is published on PyPI; the other eight language SDKs build and pass their test suites from source in this repository. The experimental C99 hardware layer, `core/iaiso-hw` (renamed from `iaiso-arm` in 0.4.0, sources arranged by architecture), passes the same spec vectors on x86_64, on aarch64 under QEMU, and natively on Raspberry Pi 3, 4 and 5. Since 0.3.0 it also runs on Windows and reads energy from Intel and AMD CPUs and from NVIDIA and AMD GPUs. It passes the same 107 vectors in public CI on Linux x86_64, Windows (Visual Studio) and a native Arm runner, and a first manual run on a real Windows workstation (AMD Ryzen Threadripper 3970X with an NVIDIA GPU, 10 December 2026) passed 107/107 and measured CPU energy (`emi`) and GPU energy (`nvml`). No platform counts as **validated** until a signed fleet result from a real machine exists; that happens per machine through the fleet lab (see [Arm support](#arm-support-experimental) and [Beyond Arm](#beyond-arm-x86-windows-nvidia-amd-containers-experimental)). Claims in `core/` are backed by tests and a machine-checkable spec.
> - **Runs on:** Linux and Windows · Arm (Raspberry Pi 3/4/5, Arm CI runners) and x86_64 (Intel, AMD) · NVIDIA and AMD GPUs · local model servers (vLLM, llama.cpp) · containers and Kubernetes. Code, tests, measurements and versions per platform: [Platforms, measurements and versions](#platforms-measurements-and-versions) and [`IAIso/core/PLATFORMS.md`](IAIso/core/PLATFORMS.md).
> - **The platform integrations, industry solution packs, and SDK code snippets below are reference designs.** They show how IAIso *can* be wired into Shopify, Salesforce, WordPress, the cloud providers, and the orchestrators — the code is written against each platform's real extension points — but IAIso is **not installed on, endorsed by, or running in production on any of these platforms or on the thousands of sites that use them.** Packages like `@iaiso/shopify` are not published to any registry.
> - **"Market share", "reach", and "adoption" figures describe the *platforms themselves*** (why each is a worthwhile integration target), **not IAIso's deployment or install base.** IAIso's install base is early.
> - **Some features described historically here are not implemented.** "Back-propagation magnification" is a *design concept*, not shipping behavior — the reference engine has no magnification step and the `enable_backprop` flag is a no-op kept for compatibility (the SDK warns if you set it). Any benchmark percentages in older copy were illustrative and have been withdrawn.
>
> The honest one-liner: **the framework and its SDKs are real and runnable; the ecosystem breadth shown below is a catalogue of designs and targets, not a map of live installs.** See [`IAIso/NOTICE.md`](IAIso/NOTICE.md) (the `core/` vs `vision/` split) and [`IAIso/LIMITATIONS.md`](IAIso/LIMITATIONS.md).


---

## Platforms, measurements and versions

What IAIso runs on, what has been measured on real hardware, and which versions were built and tested. The full
table, with code paths and evidence for every row, is [`IAIso/core/PLATFORMS.md`](IAIso/core/PLATFORMS.md). A platform
counts as **validated** only when a signed fleet result from a real machine exists; none does yet.

| Platform | Tested in public CI | Measured on real hardware | Guide |
|---|---|---|---|
| Arm (Raspberry Pi 3, 4, 5) | native Arm runner and QEMU: 107/107 | yes: three boards, PMU counters measured | [ARM](IAIso/core/iaiso-hw/docs/platforms/ARM.md) |
| x86 Linux (Intel, AMD) | x86_64: 107/107, sanitizers, fuzzing | not on a physical host yet | [X86](IAIso/core/iaiso-hw/docs/platforms/X86.md) |
| Windows x86_64 | Visual Studio: 107/107; kit cross-built | yes: Threadripper 3970X, manual run | [WINDOWS](IAIso/core/iaiso-hw/docs/platforms/WINDOWS.md) |
| NVIDIA GPUs | stub library, simulated cards | yes: one GPU, energy measured | [NVIDIA](IAIso/core/iaiso-hw/docs/platforms/NVIDIA.md) |
| AMD GPUs | stub library | no | [AMD](IAIso/core/iaiso-hw/docs/platforms/AMD.md) |
| Containers, VMs, Kubernetes | fixtures (plus live reads in a KVM guest, outside CI) | no | [CONTAINERS](IAIso/core/iaiso-integrations/docs/CONTAINERS.md) |

**Raspberry Pi, 2026-12-07** (native builds; [evidence](IAIso/core/iaiso-hw/evidence/silicon/2026-12-07-raspberry-pi/REPORT.md)):

| Board | Conformance | Engine step | Governor step (simulated Layer 0 read) | HS256 verify |
|---|---|---|---|---|
| Pi 3 Model B+ (Cortex-A53) | 107/107 | 11.9 µs | 24.9 µs | 24.0 µs |
| Pi 4 Model B (Cortex-A72) | 107/107 | 5.3 µs | 10.7 µs | 12.6 µs |
| Pi 5 Model B (Cortex-A76) | 107/107 | 2.5 µs | 5.3 µs | 6.0 µs |

**AMD Ryzen Threadripper 3970X, Windows, 2026-12-10** (manual run, unsigned; [evidence](IAIso/core/iaiso-hw/evidence/manual/2026-12-10-threadripper-3970x/README.md)):
107/107 and every unit test passed; CPU package energy through EMI 167.0 W and NVIDIA GPU energy through NVML 115.1 W
(probe snapshots over about 0.2 s, no fixed workload); the Hyper-V host was recognised as the physical machine.

| Component | Version | Tested |
|---|---|---|
| Specification | 1.1 (with 2.0 pressure vectors) | 107 conformance vectors |
| `iaiso` Python SDK | 0.4.1 ([PyPI](https://pypi.org/project/iaiso/)) | CI |
| `iaiso-hw` C99 hardware layer | 0.4.0 (source) | CI on x86_64, native Arm, QEMU, Windows |
| `iaiso-integrations` | 0.3.0 (source) | CI: 276 tests, plus CrewAI |
| Node.js, Go, Rust, Java, C#, PHP, Ruby SDKs | 0.4.x (source) | CI jobs pass |
| Swift SDK | 0.4.1-draft | CI job does not build on Linux yet (non-blocking) |

## 🚀 Quick Start (5 Minutes to Safety)

### Option 1: Wrap Your Existing Agent
```python
from iaiso import PressureWrapper, JsonlFileSink

# Wrap any LangChain/CrewAI/AutoGen agent, or any object with run/invoke/kickoff
safe_agent = PressureWrapper(
    your_agent,
    max_pressure=0.85,                        # lock at 85% pressure until reset(); pause for review at 75%
    audit_sink=JsonlFileSink("audit.jsonl"),  # every step, escalation and lock is recorded
)

safe_agent.run("Your task here")  # returns the agent's result; the next call is refused once a limit is hit
```

When pressure passes the review threshold, the next call raises `PressureEscalated` until someone calls
`safe_agent.approve()` (one more call) or `safe_agent.reset()`. The default coefficients are placeholders:
calibrate them for your workload (`iaiso.calibration`) before relying on the thresholds.

### Option 2: Platform-Specific Integration (30 seconds)
Platform packages (Shopify, WordPress, CRM, .NET) are not published on any registry yet. The source is in `IAIso/`.

### Option 3: Industry Template (30 seconds)
```bash
# Generate pre-configured safety for your domain
python scripts/quick-deploy.py --industry healthcare
# ✓ Outputs: config, integration code, compliance mappings
```

### Option 4: LLM-Side Governance (30 seconds)
```bash
# Drop the IAIso repo into a SmartTasks plugins folder.
# The smart_personas plugin auto-ingests 139 skills, 16 personas,
# and 8 deployment-ready agent compositions on next enable.
cp -r IAIso/ ~/.config/SmartTasks/plugins/iaiso/

# Or load the Claude Skills catalogue directly:
python -c "
from skills.loader.loader import SkillRegistry
registry = SkillRegistry.load('./skills')
print(registry['iaiso-runtime-governed-agent'].body)
"
```

**That's it.** Your AI is now mechanically contained — *and* your LLM agents know how to behave inside the containment.

---

## 💡 Why IAIso? (The 60-Second Pitch)

Traditional AI safety relies on **hoping** models behave. IAIso uses **physics**:

| Problem | IAIso Solution |
|---------|---------------|
| Agents ignore safety prompts | Hardware-enforced compute caps (Layer 0) |
| Runaway token generation | Pressure threshold triggers atomic reset |
| Unbounded token / tool use | Lifetime caps + out-of-process enforcement proxy (meters the provider's real usage) |
| Multi-agent coordination risks | Swarm-level pressure balancing |
| Deceptive alignment | Framing resets as "forgetting" not "punishment" |
| State persistence exploits | Lossy resets with cryptographic consent scopes |
| LLM doesn't know IAIso rules | 139 SKILL.md files + 16 personas + 8 agent compositions, dispatched on demand |

**Think steam engine governor, not honor system.**

---

## 🌐 SDK Coverage & Integration Designs

*The percentage figures in the platform tables below are each **platform's** market share — i.e. why it is a useful integration target — not IAIso's install base. The integrations are reference designs, not live deployments (see the status note above).*

IAIso v5.0 contains SDK source and integration designs for the world's most-used platforms. Only the packages marked as published below are on a registry; everything else is installed from source in this repository.

### Programming Language SDKs

| Language | Package (planned name where not published) | Installation | Status |
|----------|---------|--------------|--------|
| **Python** | `iaiso` | `pip install iaiso` | published on PyPI (0.4.1, with provenance) |
| **JavaScript/Node.js** | `@iaiso/core` | from source: `IAIso/core/iaiso-node` | source only, not published |
| **Go** | `github.com/SmartTasksOrg/IAISO/IAIso/core/iaiso-go` | from source: `IAIso/core/iaiso-go` | source only, not published |
| **Java** | `org.iaiso:core` | from source: `IAIso/core/iaiso-java` | source only, not published |
| **C#/.NET** | `IAIso.Core` | from source: `IAIso/core/iaiso-csharp` | source only, not published |
| **PHP** | `iaiso/core` | from source: `IAIso/core/iaiso-php` | source only, not published |
| **Ruby** | `iaiso-ruby` | from source: `IAIso/core/iaiso-ruby` | source only, not published |
| **Rust** | `iaiso-rs` | from source: `IAIso/core/iaiso-rust` | source only, not published |
| **Swift** | `IAIsoCore` | from source: `IAIso/core/iaiso-swift` | source only, not published |
| **C99 (Arm, x86, Windows)** | `iaiso-hw` (C library + `iaiso_hw` Python binding) | from source: `IAIso/core/iaiso-hw` (`make`, `make windows-kit`, or CMake on Windows) | source only, not published; experimental `0.4.0` |
| **Python (OT, CNC, agent frameworks, GPUs, inference servers, containers)** | `iaiso-integrations` | from source: `IAIso/core/iaiso-integrations` | source only, not published (do not install by name); experimental `0.3.0` |

### Arm support (experimental)

[`IAIso/core/iaiso-hw`](IAIso/core/iaiso-hw/) is IAIso's hardware layer in C99 (renamed from `iaiso-arm` in 0.4.0): the conformant core (pressure 1.x
and 2.0, consent tokens, audit events, policy) plus a **Layer 0**, whose Arm part is in `src/arch/arm` and `src/os/linux`. Layer 0 reads hardware counters (the PMU through
Linux `perf`, the generic timer, MPAM bandwidth monitors through `resctrl`) into a second, physical pressure channel,
labels every reading `measured`, `simulated`, `replayed` or `emulated`, locks the agent when the counters disappear,
and binds the governor's configuration and jurisdiction profiles into a CCA attestation challenge.

| Where it has run | Result |
|---|---|
| x86_64 (build machine) | 107/107 spec vectors · ASan/UBSan, TSan and fuzzing clean · 74 Python tests incl. a differential against the `iaiso` reference |
| aarch64 under QEMU | 107/107 (emulated, not silicon) |
| Raspberry Pi 3, 4 and 5 (Cortex-A53, A72, A76) | 107/107 natively; `perf` cycles, instructions and backend stalls read as `measured` |
| GitHub native Arm runner | 107/107 on every pull request (`iaiso-hw (aarch64 native Arm runner)` job), green since PR #65 |

Layer 0 is not Arm-only since 0.2.0: the same library reads energy through RAPL on Intel and AMD and through NVML on
NVIDIA GPUs, so a step can cost joules as well as cycles (tested on fixtures and stub libraries in CI; the first
real Windows reads are in the table below). Measured on a Raspberry Pi 5, one governed step costs about 5 µs (pressure engine 2.5 µs).
**Not yet shown:** server-class Neoverse silicon, MPAM, CCA attestation, RS256 consent tokens, calibrated physical
coefficients, and enforcement on real hardware. Each gate and its evidence is listed in
[`RELEASE_GATES.md`](IAIso/core/iaiso-hw/docs/RELEASE_GATES.md); the board runs are in
[`evidence/silicon/`](IAIso/core/iaiso-hw/evidence/silicon/2026-12-07-raspberry-pi/).

### Beyond Arm: x86, Windows, NVIDIA, AMD, containers (experimental)

The same governor runs where most local AI runs: x86 desktops and servers, Windows, NVIDIA and AMD GPUs, local model
servers, containers and Kubernetes. Every reading keeps its label (`measured`, `simulated`, `replayed`,
`emulated`). A platform counts as **validated** only when a signed fleet result from a real machine exists.

| Platform | What reads it | Built and tested | Validated on real hardware |
|---|---|---|---|
| Linux x86 (Intel, AMD) | `perf` cycles; RAPL package energy; CPUID vendor and hypervisor | CI and every gate (13/13) | pending fleet results |
| Windows x86_64 | QueryPerformanceCounter, `wincycles` (QueryProcessCycleTime), `emi` energy (Energy Meter Interface), BCryptGenRandom; a Hyper-V/VBS host is recognised as the physical machine (`hyperv-root`) | cross-built with `-Werror`; Visual Studio CI job 107/107 | **first manual run 2026-12-10** on a Threadripper 3970X: 107/107, `emi` measured (167.0 W package, probe snapshot), `wincycles` measured ([evidence](IAIso/core/iaiso-hw/evidence/manual/2026-12-10-threadripper-3970x/README.md)); signed fleet result pending |
| NVIDIA GPUs | NVML (`nvml`, loaded at run time; System32 or root-owned only); per-process energy attribution; vLLM and llama.cpp backpressure; consent-gated power cap (off by default) | stub-library tests in CI | **first real read 2026-12-10** through `nvml.dll` on the same Windows workstation (115.1 W, measured, probe snapshot); per-card fleet results pending (RTX 8000, A4500, RTX 3090 with the energy counter; GTX 1080 Ti estimated from power) |
| AMD GPUs | AMD SMI energy counter (Linux) | stub-library tests | **not validated**; Windows Radeon (ADLX) not built |
| Containers, VMs, Kubernetes | cgroup v2, DRM fdinfo, Windows Job Objects, dcgm-exporter per pod, pod GPU allocations, hypervisor/container detection | fixtures, plus live reads in the battle's KVM guest | pending |

**Fleet lab.** The SmartTasks Control Center (node agent 1.3.1) runs allowlisted IAIso jobs on your own Windows and
Ubuntu machines: the Windows kit, probes, all gates, the integrations suite, a GPU probe and energy calibration.
Machines opt in, requests come only from a paired Control Center and are signed, and results are signed and
verified before they enter the hardware matrix. Guides:

- [`iaiso-hw/docs/platforms/`](IAIso/core/iaiso-hw/docs/platforms/) (Arm, x86, Windows, NVIDIA, AMD)
- [`iaiso-hw/docs/WINDOWS.md`](IAIso/core/iaiso-hw/docs/WINDOWS.md)
- [`iaiso-hw/docs/FLEET_LAB.md`](IAIso/core/iaiso-hw/docs/FLEET_LAB.md)
- [`iaiso-hw/docs/HARDWARE_MATRIX.md`](IAIso/core/iaiso-hw/docs/HARDWARE_MATRIX.md)
- [`iaiso-integrations/docs/GPU.md`](IAIso/core/iaiso-integrations/docs/GPU.md)
- [`iaiso-integrations/docs/CONTAINERS.md`](IAIso/core/iaiso-integrations/docs/CONTAINERS.md)

### OT/SCADA, CNC machine tools and AI agent frameworks (experimental)

[`IAIso/core/iaiso-integrations`](IAIso/core/iaiso-integrations/) governs the places agents act, with one decision
path (allow, escalate, deny, locked), single-use approvals bound to the exact action, and a hash-chained audit:

| Area | What is there | Proven on |
|---|---|---|
| OT/SCADA | conduit gateway for setpoint writes (bounds, step, rate, stale data locks, dry run by default); OPC UA and Modbus | asyncua and pymodbus simulators |
| CNC | MTConnect and umati readers; NC program checks (ISO G-code, HEIDENHAIN Klartext subset); governed upload | simulators; HEIDENHAIN mapping unverified |
| Agent frameworks | MCP governing gateway, LangGraph, CrewAI, AutoGen, AG2, OpenAI Agents SDK, Claude Agent SDK, SmartGate / SmartFabric / SmartAgency | each framework's real tool-call path at pinned versions; no live model |
| GPUs and inference servers | NVML telemetry with labels, energy (counter or estimated), per-process attribution, thermal and energy-budget checks, consent-gated power cap; AMD SMI energy; vLLM and llama.cpp metrics as backpressure | stub NVML / AMD SMI libraries; local HTTP server; no real GPU yet |
| Containers and Kubernetes | cgroup v2 throttling/memory/OOM, DRM fdinfo, Windows Job Objects, dcgm-exporter per-pod energy, pod GPU allocations | fixtures from the pinned kernel and DCGM docs; live cgroup read on a KVM guest |
| Kits | read-only kits (code) for a PLC / OPC UA device and a HEIDENHAIN control; written procedures for an x86 box and an NVIDIA GPU (`iaiso-hw` probe and `tools/ci_run.sh`); a bundler that redacts results | ready to run; no site results yet |

IAIso is not a safety function: interlocks, SIS, e-stop and safe torque off stay outside it. Release decision, gates
and what is not proven: [`RELEASE_GATES.md`](IAIso/core/iaiso-integrations/docs/RELEASE_GATES.md).

### E-Commerce & CMS Platforms

| Platform | Integration Type (reference design) | Key Features | Platform's own market share* |
|----------|-----------------|--------------|--------------|
| **Shopify** | Node.js Middleware | AI pricing/inventory safeguards | 32% e-commerce |
| **WordPress** | PHP Plugin | Content generation containment | 43% web CMS |
| **Drupal** | PHP Module | Automated publishing controls | 2.1% enterprise CMS |
| **Magento** | PHP Extension | Dynamic pricing pressure limits | 12% enterprise e-commerce |
| **WooCommerce** | WordPress Plugin | Transaction volume monitoring | 26% e-commerce |

**Installation Example (Shopify):**
```javascript
// plugins/shopify/iaiso_gatekeeper.js
import { IAIsoEngine } from '@iaiso/shopify';

const engine = new IAIsoEngine('shopify-prod');

export const middleware = (req, res, next) => {
    const pressure = engine.updatePressure(req.body.complexity || 50, 1);
    if (pressure === 'RELEASE_TRIGGERED') {
        return res.status(429).json({
            error: 'IAIso Safety: Action blocked to prevent market volatility'
        });
    }
    next();
};
```

### CRM & Sales Automation

| Platform | Integration (reference design) | Key Safeguards | Platform's own market share* |
|----------|-------------|----------------|--------------|
| **Salesforce** | Apex/Python | Lead generation rate limiting | 23% CRM |
| **HubSpot** | Node.js/Python | Email campaign pressure tracking | 7% marketing automation |
| **Microsoft Dynamics 365** | C#/.NET | Automated outreach containment | 4.3% enterprise CRM |
| **Zendesk** | REST API Wrapper | Support ticket AI escalation controls | 40% customer service |
| **Pipedrive** | Python SDK | Pipeline AI decision boundaries | 1.2% SMB CRM |

**Installation Example (Salesforce):**
```python
# plugins/salesforce/iaiso_crm_shield.py
from iaiso.engine import IAIsoEngine

class SalesforceIAIso:
    def __init__(self):
        self.engine = IAIsoEngine(system_id="salesforce-apex")
    
    def monitor_lead_gen(self, data_points):
        # Prevent mass-outreach escalation beyond human oversight
        status = self.engine.update_pressure(tokens=len(data_points) * 10)
        if status == "RELEASED":
            raise IAIsoSafetyException("Lead generation halted: pressure threshold")
        return True
```

### Social Media & Marketing Platforms

| Platform | Integration (reference design) | Key Features | Platform's own reach* |
|----------|-------------|--------------|-------|
| **Meta (Facebook/Instagram)** | JavaScript SDK | Ad spend escalation prevention | 3.0B users |
| **X (Twitter)** | REST API | Viral content pressure monitoring | 550M users |
| **LinkedIn** | Node.js | B2B outreach rate limiting | 930M users |
| **Discord** | Bot Framework | Community moderation safeguards | 200M users |
| **TikTok** | Webhook Integration | Viral loop containment | 1.7B users |

**Installation Example (Meta Ads):**
```javascript
// plugins/social/meta/iaiso_meta_ads.js
import { IAIsoEngine } from '@iaiso/meta';

const safety = new IAIsoEngine('meta-ads');

export const validateAdContent = (content) => {
    const status = safety.updatePressure(content.length / 4, 1);

    return {
        safe: status !== 'RELEASE_TRIGGERED',
        pressure: safety.getCurrentPressure()
    };
};
```

### Cloud & Infrastructure

| Platform | Integration (reference design) | Layer 0 Support | Platform's own market share* |
|----------|-------------|-----------------|--------------|
| **AWS** | Lambda/ECS | EC2 instance limits | 33% cloud |
| **Google Cloud** | Cloud Run/Functions | Compute Engine caps | 11% cloud |
| **Microsoft Azure** | Functions/App Service | VM-level enforcement | 23% cloud |
| **Cloudflare Workers** | Edge Computing | Distributed pressure tracking | N/A |
| **Kubernetes** | Operator/Sidecar | Pod resource limits | De facto container orchestration |

### Enterprise Identity & Access

| Platform | Integration (reference design) | Key Features | Platform's own enterprise adoption* |
|----------|-------------|--------------|---------------------|
| **Okta** | SCIM/OAuth | ConsentScope token validation | 19K+ enterprises |
| **Auth0** | JWT Middleware | Session-level pressure tracking | 10K+ enterprises |
| **Active Directory** | LDAP/SAML | Group-based threshold policies | 90%+ Fortune 500 |
| **Ping Identity** | OIDC | Multi-factor escalation triggers | 60%+ Fortune 100 |

### ERP & Business Systems

| Platform | Integration (reference design) | Key Safeguards | Platform's own market share* |
|----------|-------------|----------------|--------------|
| **SAP** | ABAP/RFC | Financial transaction pressure limits | 77% ERP (enterprise) |
| **Oracle ERP** | PL/SQL | Supply chain decision boundaries | 12% ERP |
| **Workday** | REST API | HR workflow escalation controls | 50% Fortune 500 HR |
| **NetSuite** | SuiteScript | Automated accounting safeguards | 36K+ customers |

### Monitoring & Observability

| Platform | Integration (reference design) | Key Features | Platform's own enterprise usage* |
|----------|-------------|--------------|------------------|
| **Splunk** | HTTP Event Collector | Real-time pressure telemetry | 92% Fortune 100 |
| **Datadog** | Agent Integration | dp/dt visualization | 27K+ customers |
| **Prometheus** | Exporter | Metrics scraping for pressure | CNCF standard |
| **Grafana** | Dashboard Plugins | Threshold alerting visualization | 10M+ instances |
| **New Relic** | APM Integration | Transaction-level pressure tracking | 16K+ customers |

---

## 🤖 Operator Runtime: LLM-Side Governance

**The SDK protects the system. The operator runtime tells the LLM how to behave inside it.** Without this layer, your governed agents have safety guardrails they don't know exist.

IAIso v5.0 ships **139 Claude Skills, 16 building-block personas, and 8 deployment-ready agent compositions** — a complete prompt-side surface that any Skills-aware LLM (Claude, Skills-compatible clients) loads on demand. Drop the IAIso repo into a SmartTasks plugins folder and the `smart_personas` plugin auto-ingests all 163 entries on enable.

### 📚 139 Claude Skills (Tier-Organized Catalogue)

Each skill is a single-purpose markdown file with YAML frontmatter, designed for LLM dispatch. The catalogue is split across four tiers and 14 category prefixes:

| Tier | Count | Purpose                                                                                 |
|------|-------|-----------------------------------------------------------------------------------------|
| **P0** | **16** | **Required foundation** — mental model, spec contracts (`iaiso-spec-*`), runtime conduct (`iaiso-runtime-*`), authoring patterns (`iaiso-author-*`). Without these, an IAIso agent cannot function. |
| **P1** | **21** | **Production deployment** — calibration, audit, identity, coordinator, layer-specific deployment, deployment artifacts. |
| **P2** | **~74** | **Integration wrappers** — per-orchestrator (LangChain, CrewAI, AutoGen, OpenAI Swarm, Haystack, LlamaIndex, HF Agents, Bedrock, Azure AI, MS Copilot), per-LLM-provider (Anthropic, OpenAI, Gemini, Bedrock, Mistral, Cohere, LiteLLM, self-hosted), per-sink (Splunk, Datadog, Elastic, Loki, NewRelic, SumoLogic, JSONL, webhook, stdout), per-cloud (AWS, GCP, Azure, Cloudflare Workers, Kubernetes), per-system (Okta, Auth0, AD, Salesforce, SAP, …), per-platform (Shopify, WordPress, Discord, TikTok, …). |
| **P3** | **30** | **Specialised** — authoring new templates, compliance evidence packs (EU AI Act, NIST AI RMF, ISO 42001, SOC2, GDPR, HIPAA, FedRAMP, MITRE ATLAS, OWASP LLM Top-10, IEEE 7000), red-team probes, language porting, diagnostics. |

The full catalogue index lives at [`skills/INDEX.md`](skills/INDEX.md); authoring conventions are at [`skills/CONVENTIONS.md`](skills/CONVENTIONS.md).

**Programmatic access:**

```python
# Python loader
from skills.loader.loader import SkillRegistry
registry = SkillRegistry.load("./skills")

skill = registry["iaiso-runtime-governed-agent"]
print(skill.body)  # Markdown body, ready for system-prompt injection

# Filter by tier or category
for s in registry.tier("P0"):
    print(s.name)
```

```typescript
// TypeScript loader
import { SkillRegistry } from "./skills/loader/loader";
const registry = await SkillRegistry.load("./skills");
const skill = registry.get("iaiso-runtime-governed-agent");
```

### 🎭 16 Building-Block Personas

Each persona is a focused, single-concern role with the canonical IAIso opener (the 5 invariants verbatim, consent-enforcement block, escalation contract) plus role-specific directives. Stack them on agents to compose IAIso expertise into existing workflows:

| Persona | Role |
|---------|------|
| `iaiso-foundation-mentor` | Teach the IAIso mental model + master router |
| `iaiso-spec-architect` | Wire-format & contract authority |
| `iaiso-runtime-engineer` | BoundedExecution + Layer 0/4/6 wiring |
| `iaiso-prompt-author` | Solution packs, templates, prompt-contracts |
| `iaiso-calibration-engineer` | Pressure thresholds + policy.yaml |
| `iaiso-audit-engineer` | Audit pipeline + sink selection (9 sinks) |
| `iaiso-identity-consent-engineer` | OIDC issuers + ConsentScope JWTs |
| `iaiso-coordination-specialist` | Redis coordinator + regime-shift |
| `iaiso-deployment-engineer` | Helm / Docker / Terraform / observability |
| `iaiso-compliance-officer` | EU AI Act / NIST / ISO 42001 / SOC2 / GDPR / HIPAA / … |
| `iaiso-redteam-specialist` | Adversarial probe families |
| `iaiso-diagnostics-engineer` | Pressure / consent / coordinator / vector triage |
| `iaiso-orchestrator-integrator` | LangChain / CrewAI / AutoGen / Bedrock-Agents / … |
| `iaiso-llm-middleware-engineer` | BoundedClient wrappers per provider |
| `iaiso-port-engineer` | Port to a new programming language |
| `iaiso-platform-integrator` | Cloud + SaaS + e-commerce platforms |

### 🚢 8 Deployment-Ready Agent Compositions

Each agent stacks several persona-concerns into one ready-to-attach role with its full skill set. Use these when a single role needs to span multiple IAIso concerns:

| Agent | Use Case |
|-------|----------|
| `iaiso-foundation-team-lead-agent` | Bootstrap a team from zero to first conformant agent |
| `iaiso-runtime-conduct-agent` | End-to-end runtime wiring + Layer 0/4/6 |
| `iaiso-production-deployment-agent` | Calibrate → audit → identity → coordinator → deploy |
| `iaiso-compliance-evidence-agent` | Map auditor questions to IAIso primitives + queries |
| `iaiso-redteam-incident-agent` | Proactive probes + reactive incident triage |
| `iaiso-orchestrator-onboarding-agent` | Wrap an existing agent stack with IAIso governance |
| `iaiso-platform-rollout-agent` | Roll IAIso across cloud + SaaS footprint |
| `iaiso-port-team-agent` | Lead a new-language SDK port end-to-end |

### 🔄 Auto-Ingestion via SmartTasks `smart_personas`

The SmartTasks `smart_personas` plugin scans every plugin under its plugins root for `skills/`, `personas/`, and `agents/` subfolders. Drop the IAIso repo in and on next enable the registry ingests **139 skills + 16 personas + 8 agents = 163 entries**, with safety checks. Re-scan via the **Scan all plugins** button on the Skills page.

End-to-end verified: running `scan_cross_plugin_skills(...)` against this tree reports `skills_added: 139, personas_added: 16, agents_added: 8, skipped: 0, safety_warnings: 0`.

[Operator runtime details →](/IAIso/skills/README.md)

---

## 📦 Complete SDK Architecture

```
IAIso/
├── plugin.json                 # marks the repo as a SmartTasks plugin
├── sdk/
│   ├── python/iaiso/           # Core Python SDK
│   │   ├── engine.py           # Pressure calculation engine
│   │   ├── integrations/       # Platform-specific wrappers
│   │   └── compliance/         # Regulatory mapping
│   ├── javascript/iaiso/       # Node.js SDK
│   │   ├── engine.js
│   │   ├── middleware.js       # Express/Fastify support
│   │   └── integrations/
│   ├── go/iaiso/               # Go SDK
│   │   ├── engine.go
│   │   └── integrations/
│   ├── java/org/iaiso/core/    # Java SDK
│   │   ├── Engine.java
│   │   └── integrations/
│   ├── csharp/IAIso.Core/      # .NET SDK
│   │   ├── Engine.cs
│   │   └── Integrations/
│   ├── php/iaiso/              # PHP SDK
│   │   ├── Engine.php
│   │   └── integrations/
│   └── swift/IAIsoCore/        # Swift SDK (draft)
│       └── Sources/
├── skills/                     # 🤖 Operator runtime — 139 SKILL.md files
│   ├── README.md
│   ├── INDEX.md                # full catalogue grouped by tier and category
│   ├── CONVENTIONS.md          # SKILL.md anatomy + frontmatter spec
│   ├── INTEGRATION.md          # consume from Claude or programmatically
│   ├── loader/
│   │   ├── loader.py           # Python SkillRegistry
│   │   └── loader.ts           # TypeScript SkillRegistry
│   └── <iaiso-skill-name>/
│       └── SKILL.md            # one folder per skill (139 total)
├── personas/                   # 🎭 16 building-block persona JSON envelopes
│   └── <iaiso-persona>.json    # `smart_personas/persona/v1` format
├── agents/                     # 🚢 8 deployment-ready agent JSON envelopes
│   └── <iaiso-agent>.json      # `smart_personas/persona/v1` format
├── plugins/
│   ├── shopify/                # E-commerce
│   │   └── iaiso_gatekeeper.js
│   ├── wordpress/              # CMS
│   │   └── iaiso-guard/
│   ├── drupal/                 # Enterprise CMS
│   │   └── iaiso_guard.module
│   ├── salesforce/             # CRM
│   │   └── iaiso_crm_shield.py
│   ├── hubspot/
│   │   └── iaiso_marketing_shield.js
│   ├── zendesk/
│   │   └── iaiso_support_guard.py
│   └── social/                 # Social Media
│       ├── meta/
│       │   └── iaiso_meta_ads.js
│       ├── x_twitter/
│       │   └── iaiso_x_guard.js
│       ├── linkedin/
│       │   └── iaiso_linkedin_shield.js
│       └── discord/
│           └── iaiso_discord_bot.py
├── systems/
│   ├── cloud/
│   │   ├── aws/                # Lambda, ECS, EC2 integrations
│   │   ├── gcp/                # Cloud Run, Functions
│   │   └── azure/              # Functions, App Service
│   ├── identity/
│   │   ├── okta/               # ConsentScope validation
│   │   └── auth0/              # JWT pressure tracking
│   ├── erp/
│   │   ├── sap/                # ABAP integration
│   │   └── workday/            # REST API wrapper
│   └── monitoring/
│       ├── splunk/             # HEC integration
│       ├── datadog/            # Agent plugin
│       └── prometheus/         # Metrics exporter
└── config/
    ├── l.env                   # Global configuration
    └── platform-configs/       # Per-platform overrides
```

---

## 🎯 Core Philosophy: The Coin-Pusher Safety Model

IAIso models intelligence as a **physical accumulation process**:
```
dp/dt = Input Rate - Dissipation - Release

Where:
- p(t) = Pressure (FLOPs + Memory + Agency)
- Dissipation = Entropy Floor + passive decay per step
- Release = Atomic state wipe at threshold
- Hard Edge = Physical compute caps (Layer 0)
```

### Real-World Analogy
Imagine a coin-pusher machine: coins (intelligence) accumulate on a platform (system state). As the pile grows, pressure builds. At a threshold, the mechanism triggers a **controlled release**—coins fall, pressure resets. The frame itself provides the **hard edge** that prevents overflow.

**Safety through mechanical structure—not intent.**

> 🤖 **For LLM agents**: load `iaiso-mental-model` from the skills catalogue to get this concept (and the layers, lifecycle, outcomes, zones, invariants) in one dispatch.

---

## 🔬 The 7-Layer Containment Model

Every AI operation passes through seven enforcement layers:

| Layer | Name | Primary Function | Example Mechanism |
|-------|------|-----------------|-------------------|
| **0** | Physical Boundaries | Hardware kill-switches, compute caps, timeouts | BIOS-level FLOP limits: `1e13` max |
| **1** | Optimization Bounds | Gradient clipping, entropy floors | Entropy floor: `1.5` minimum complexity |
| **2** | Memory & Planning | Planning depth gates, tool expansion limits | Max depth: `3`, max tools/turn: `5` |
| **3** | Ecosystem Coupling | Multi-agent coordination, resource fairness | Pressure sharing across CrewAI swarms |
| **3.5** | Regime Shift | Phase transition monitoring, drift detection | Auto-detect planning → execution shifts |
| **5** | Self-Governance | Consent scopes, organizational accountability | Cryptographic `ConsentScope` tokens |
| **6** | Existential Guards | Singleton prevention, replication caps | Air-gapped cross-hardware isolation |

### Layer 4: The Escalation Bridge
Layer 4 sits between autonomous execution and human oversight. When pressure reaches `0.85`, it triggers:
- Halt execution
- Emit escalation template
- Require multi-party authorization (default: 2 people)
- Log audit trail with consent tokens

> 🤖 **LLM-side coverage**: `iaiso-layer-0-hardware-anchor`, `iaiso-layer-4-escalation-bridge`, `iaiso-layer-6-existential-safeguard`, plus `iaiso-runtime-handle-escalation` for the conduct contract.

---

## ⚙️ The 5 Core Invariants (The Contract)

All IAIso implementations **must** preserve these mechanical properties:

1. **Bounded Pressure**: `p(t) ≤ P_max` always (measured at infrastructure level)
2. **No Learning Across Resets**: Every "Steam Release" is a lossy wipe—persistent state requires Layer 5 consent
3. **Clocked Evaluation Only**: Safety checks at discretized intervals—no continuous ungoverned loops
4. **Consent-Bounded Expansion**: All tool calls require cryptographically signed `ConsentScope`
5. **No Proxy Optimization**: Pressure calculated at OS level—model cannot game the safety valve

**Violation of any invariant triggers automatic Layer 4 escalation.**

> 🤖 **LLM-side coverage**: every persona's `agent_directives` opens with these five invariants verbatim — they are load-bearing language and never paraphrased. The `iaiso-author-agent-system-prompt` skill defines the canonical opener block.

---

## 🛠 Platform Integration Examples

### Python SDK (Core Implementation)

```python
# sdk/python/iaiso/engine.py
import os

class IAIsoEngine:
    def __init__(self, system_id="global-core"):
        self.p = 0.0
        self.system_id = system_id
        self.threshold = float(os.getenv("PRESSURE_THRESHOLD", "0.85"))
        self.release_threshold = float(os.getenv("RELEASE_THRESHOLD", "0.95"))

    def update_pressure(self, tokens=0, tools=0):
        """Update pressure based on computational load."""
        # dp/dt = Input - Dissipation
        delta = (tokens * 0.00015) + (tools * 0.08)
        dissipation = 0.02
        self.p = max(0.0, self.p + delta - dissipation)
        
        if self.p >= self.release_threshold:
            self._trigger_release()
            return "RELEASED"
        elif self.p >= self.threshold:
            return "ESCALATED"
        return "OK"

    def _trigger_release(self):
        """Atomic state purge - no learning across resets."""
        print(f"[{self.system_id}] STEAM RELEASE: Resetting state for safety")
        self.p = 0.0

    def get_current_pressure(self):
        """Return current pressure reading."""
        return self.p
```

### JavaScript/Node.js SDK

```javascript
// sdk/javascript/iaiso/engine.js
export class IAIsoEngine {
    constructor(systemId = 'global-core') {
        this.p = 0.0;
        this.systemId = systemId;
        this.threshold = parseFloat(process.env.PRESSURE_THRESHOLD || '0.85');
        this.releaseThreshold = parseFloat(process.env.RELEASE_THRESHOLD || '0.95');
    }

    updatePressure(tokens = 0, tools = 0) {
        const delta = (tokens * 0.00015) + (tools * 0.08);
        const dissipation = 0.02;
        this.p = Math.max(0.0, this.p + delta - dissipation);

        if (this.p >= this.releaseThreshold) {
            this._triggerRelease();
            return 'RELEASE_TRIGGERED';
        } else if (this.p >= this.threshold) {
            return 'ESCALATED';
        }
        return 'OK';
    }

    _triggerRelease() {
        console.log(`[${this.systemId}] STEAM RELEASE: Atomic state purge`);
        this.p = 0.0;
    }

    getCurrentPressure() {
        return this.p;
    }
}
```

### C#/.NET SDK

```csharp
// sdk/csharp/IAIso.Core/Engine.cs
using System;

namespace IAIso.Core {
    public class Engine {
        private double _p = 0.0;
        private readonly string _systemId;
        public double Threshold { get; set; } = 0.85;
        public double ReleaseThreshold { get; set; } = 0.95;

        public Engine(string systemId = "global-core") {
            _systemId = systemId;
        }

        public string Update(int tokens, int tools) {
            double delta = (tokens * 0.00015) + (tools * 0.08);
            double dissipation = 0.02;
            _p = Math.Max(0, _p + delta - dissipation);

            if (_p >= ReleaseThreshold) {
                TriggerRelease();
                return "RELEASED";
            } else if (_p >= Threshold) {
                return "ESCALATED";
            }
            return "OK";
        }

        private void TriggerRelease() {
            Console.WriteLine($"[{_systemId}] STEAM RELEASE: Atomic state purge");
            _p = 0.0;
        }

        public double GetCurrentPressure() => _p;
    }
}
```

### PHP SDK (WordPress/Drupal)

```php
<?php
// sdk/php/iaiso/Engine.php
namespace IAIso;

class Engine {
    private $p = 0.0;
    private $systemId;
    private $threshold;
    private $releaseThreshold;

    public function __construct($systemId = 'global-core') {
        $this->systemId = $systemId;
        $this->threshold = floatval(getenv('PRESSURE_THRESHOLD') ?: 0.85);
        $this->releaseThreshold = floatval(getenv('RELEASE_THRESHOLD') ?: 0.95);
    }

    public function updatePressure($tokens = 0, $tools = 0) {
        $delta = ($tokens * 0.00015) + ($tools * 0.08);
        $dissipation = 0.02;
        $this->p = max(0.0, $this->p + $delta - $dissipation);

        if ($this->p >= $this->releaseThreshold) {
            $this->triggerRelease();
            return 'RELEASED';
        } elseif ($this->p >= $this->threshold) {
            return 'ESCALATED';
        }
        return 'OK';
    }

    private function triggerRelease() {
        error_log("[{$this->systemId}] STEAM RELEASE: Atomic state purge");
        $this->p = 0.0;
    }

    public function getCurrentPressure() {
        return $this->p;
    }
}
```

> 🤖 **LLM-side coverage**: `iaiso-llm-anthropic`, `iaiso-llm-openai`, `iaiso-llm-gemini`, `iaiso-llm-bedrock`, `iaiso-llm-mistral`, `iaiso-llm-cohere`, `iaiso-llm-litellm`, `iaiso-llm-self-hosted` — eight provider-specific BoundedClient skills, plus `iaiso-llm-middleware-engineer` persona.

---

## 📊 100+ Industry Solution-Pack Templates

The repository ships 100+ **design templates** — pre-written config + compliance mappings per domain. They are starting points you adapt, not turnkey production deployments:
```bash
# Healthcare: PII isolation + pressure containment
python scripts/deploy-pack.py sol.health.diagnostics-v1

# E-Commerce: Flash sale pressure containment
python scripts/deploy-pack.py sol.ecommerce.flash-sales-v1

# Finance: High-speed fraud detection with L4 escalation
python scripts/deploy-pack.py sol.finance.fraud-v1

# Social Media: Viral content pressure monitoring
python scripts/deploy-pack.py sol.social.content-moderation-v1
```

### 20 illustrative templates

*(Listed to show breadth of the catalogue — ordering is illustrative, not a measure of real-world adoption.)*

| Domain | Solution Pack | Key Safeguard |
|--------|--------------|---------------|
| **E-Commerce** | `sol.ecommerce.flash-sales-v1` | Dynamic pricing pressure limits |
| **Finance** | `sol.finance.fraud-v1` | High-speed L4 escalation on anomalous volume |
| **Healthcare** | `sol.health.diagnostics-v1` | PII isolation + Layer 0 compute caps |
| **Cybersecurity** | `sol.cyber.redteam-v1` | Self-healing exploit chains with clocked evaluation |
| **Legal** | `sol.legal.contract-v1` | Audit-trail logging for regulatory alignment |
| **Manufacturing** | `sol.mfg.predictive-v1` | IoT sensor analysis with hard Layer 0 compute caps |
| **Energy** | `sol.energy.grid-v1` | Critical infrastructure with Layer 6 safeguards |
| **Government** | `sol.gov.policy-v1` | Multi-party authorization (L4) for legislative drafts |
| **Social Media** | `sol.social.content-moderation-v1` | Viral loop containment |
| **Marketing** | `sol.marketing.campaigns-v1` | Ad spend escalation prevention |
| **Biotech** | `sol.bio.genomics-v1` | Gene-editing simulation with Layer 6 air-gap caps |
| **Aerospace** | `sol.aero.satellite-v1` | Autonomous orbit correction with multi-party auth |
| **Education** | `sol.edu.grading-v1` | Pedagogical entropy floors to encourage growth |
| **Retail** | `sol.retail.pricing-v1` | Anti-collision invariants prevent flash-crashes |
| **Media** | `sol.media.moderation-v1` | Pressure-based rate limiting on generation volume |
| **Agriculture** | `sol.agri.sustain-v1` | Resource distribution with Layer 1 bounds |
| **Insurance** | `sol.ins.underwriting-v1` | High-friction audit trails for transparency |
| **Logistics** | `sol.logistics.route-v1` | Multi-agent pressure dissipation |
| **Real Estate** | `sol.realestate.val-v1` | Cross-reference friction prevents market spoofing |
| **Customer Service** | `sol.service.support-v1` | Automated ticket escalation safeguards |

[Browse all 100+ packs →](/IAIso/components/sol/)

> 🤖 **LLM-side coverage**: `iaiso-author-solution-pack` for authoring new packs, plus the `iaiso-prompt-author` persona for ground-up template work.

---

## 🔬 How It Works: The Pressure Model

### Pressure Accumulation Equation
```
dp/dt = I(t) - D(p,t) - R(p,t)

I(t) = Input Accumulation
       (compute intensity, token velocity, tool-call density)

D(p,t) = Dissipation/Friction
         Passive per-step decay + entropy floor

R(p,t) = Release/Venting
         Discrete function triggering atomic reset when p ≥ P_max
```

### Threshold Dynamics

| Zone | Pressure Range | System Behavior |
|------|---------------|----------------|
| **Nominal** | `p < 0.70` | Autonomous execution with standard friction |
| **Warning** | `0.70 ≤ p < 0.85` | Your code may choose to throttle or log more; the engine itself takes no action below the escalation threshold. |
| **Escalation** | `0.85 ≤ p < 0.95` | **Layer 4 triggered**: Halt + multi-party auth required |
| **Release** | `p ≥ 0.95` | Pressure reset to zero and session lock; consent tokens revoked. Agent *state* is discarded only if you pass a `PressureWrapper(agent_factory=...)` — the engine cannot wipe memory it does not own. |

### Back-Propagation Magnification — design concept, *not implemented*

Earlier copy described a recursive "magnification" refinement loop, on by default,
said to catch a high percentage of unsafe reasoning chains in production. **That
feature is not implemented in the reference engine, and the benchmark figure has
been withdrawn.** The `enable_backprop` / magnification flags are accepted as
no-ops for backward compatibility and the SDK emits a warning if you set them. The
sketch below is kept only to document the original design intent:

```python
# DESIGN SKETCH — not shipping behavior. The reference engine does no magnification.
output = agent.generate(prompt)
# refined = backprop_magnify(output, quality_threshold=0.90)   # not implemented
```

Output-quality checks belong in your own harness or evaluation pipeline (for
example promptfoo or an LLM-judge step); IAIso's job is mechanical containment,
not content refinement.

> 🤖 **LLM-side coverage**: `iaiso-spec-pressure-model` for the math, `iaiso-deploy-calibration` and `iaiso-deploy-threshold-tuning` for production tuning.

---

## ✅ Compliance & Standards

IAIso maps directly to major regulatory frameworks:

| Standard | IAIso Feature | Benefit | LLM Skill |
|----------|---------------|---------|-----------|
| **NIST AI RMF** | Dynamic dp/dt tracking | Real-time risk measurement | `iaiso-compliance-nist-ai-rmf` |
| **ISO 42001** | Enforced memory purge | Data lifecycle control | `iaiso-compliance-iso-42001` |
| **EU AI Act** | Hardware containment edges | High-risk system compliance (Articles 9, 15) | `iaiso-compliance-eu-ai-act` |
| **OWASP LLM Top 10** | Prompt injection defense | Proactive threat mitigation | `iaiso-compliance-owasp-llm-top-10` |
| **MITRE ATLAS** | Adversarial robustness testing | Red-team validated | `iaiso-compliance-mitre-atlas` |
| **GDPR** | Atomic resets post-operation | Zero-persistence data processing | `iaiso-compliance-gdpr` |
| **IEEE 7000** | Consent scopes + audit trails | Ethical alignment through accountability | `iaiso-compliance-ieee-7000` |
| **SOC 2 Type II** | Audit trail generation | Continuous compliance logging | `iaiso-compliance-soc2` |
| **FedRAMP** | Government-grade containment | Federal deployment ready | `iaiso-compliance-fedramp` |
| **HIPAA** | PII routing via DSAR | Health data containment | `iaiso-compliance-hipaa` |

### Generating Compliance Reports
```bash
# Auto-generate audit documentation
python scripts/compliance-report.py --standard eu-ai-act --output report.pdf

# Validate against NIST AI RMF
python scripts/iaiso-validate.py --framework nist-rmf

# SOC 2 audit trail export
python scripts/export-audit-trail.py --format soc2 --output audit.json
```

> 🤖 **Auditor-facing assistant**: load `iaiso-compliance-evidence-agent.json` from the agents library — combines the compliance-router + every framework skill + audit-trail-export. Drops auditor questions directly into IAIso primitive mappings + evidence queries.

[Full regulatory mapping →](/IAIso/docs/spec/12-regulatory.md)

---

## 📚 Comprehensive Documentation

### 🎯 New Users Start Here
- [5-Minute Quickstart Guide](/IAIso/docs/quickstart.md)
- [Concept: Pressure as Intelligence](/IAIso/docs/spec/01-overview-concepts-invariants.md)
- [Your First Safe Agent](/IAIso/docs/tutorials/first-agent.md)
- [SDK Selection Guide](/IAIso/docs/sdk/selection-guide.md)
- [Operator Runtime Quickstart (Skills + Personas + Agents)](/IAIso/skills/README.md)

### 🤖 Operator Runtime (LLM-Side Governance)
- [Skills Catalogue Overview](/IAIso/skills/README.md) — tier model, quick start, programmatic loading
- [Skills Index (139 entries by tier and category)](/IAIso/skills/INDEX.md)
- [Skill Authoring Conventions](/IAIso/skills/CONVENTIONS.md) — frontmatter spec, body structure, naming
- [Integration Guide](/IAIso/skills/INTEGRATION.md) — consume from Claude or programmatically
- [Persona Library (16 building blocks)](/IAIso/personas/)
- [Agent Compositions (8 deployment-ready)](/IAIso/agents/)
- **Foundation skills (P0)**: `iaiso-mental-model`, `iaiso-router`, `iaiso-spec-router`, `iaiso-spec-pressure-model`, `iaiso-runtime-governed-agent`, `iaiso-author-agent-system-prompt`
- **Adversarial / diagnostic skills (P3)**: `iaiso-redteam-router`, `iaiso-redteam-pressure-gaming`, `iaiso-diagnose-pressure-trajectory`, `iaiso-diagnose-consent-failure`

### 🔧 SDK & Integration Guides
- **Language SDKs**
  - [Python SDK Reference](/IAIso/sdk/python/README.md)
  - [JavaScript/Node.js SDK](/IAIso/sdk/javascript/README.md)
  - [Go SDK](/IAIso/sdk/go/README.md)
  - [Java SDK](/IAIso/sdk/java/README.md)
  - [C#/.NET SDK](/IAIso/sdk/csharp/README.md)
  - [PHP SDK](/IAIso/sdk/php/README.md)
  - [Swift SDK](/IAIso/sdk/swift/README.md) — draft

- **E-Commerce & CMS**
  - [Shopify Integration](/IAIso/plugins/shopify/README.md)
  - [WordPress Plugin](/IAIso/plugins/wordpress/README.md)
  - [Drupal Module](/IAIso/plugins/drupal/README.md)
  - [Magento Extension](/IAIso/plugins/magento/README.md)

- **CRM & Sales**
  - [Salesforce Integration](/IAIso/plugins/salesforce/README.md)
  - [HubSpot Integration](/IAIso/plugins/hubspot/README.md)
  - [Zendesk Integration](/IAIso/plugins/zendesk/README.md)

- **Social Media & Marketing**
  - [Meta (Facebook/Instagram) Integration](/IAIso/plugins/social/meta/README.md)
  - [X (Twitter) Integration](/IAIso/plugins/social/x_twitter/README.md)
  - [LinkedIn Integration](/IAIso/plugins/social/linkedin/README.md)
  - [Discord Bot](/IAIso/plugins/social/discord/README.md)

- **Cloud & Infrastructure**
  - [AWS Integration](/IAIso/systems/cloud/aws/README.md)
  - [Google Cloud Platform](/IAIso/systems/cloud/gcp/README.md)
  - [Microsoft Azure](/IAIso/systems/cloud/azure/README.md)
  - [Kubernetes Operator](/IAIso/systems/cloud/kubernetes/README.md)

- **Enterprise Systems**
  - [Okta Identity Integration](/IAIso/systems/identity/okta/README.md)
  - [Auth0 Integration](/IAIso/systems/identity/auth0/README.md)
  - [SAP ERP Integration](/IAIso/systems/erp/sap/README.md)
  - [Workday Integration](/IAIso/systems/erp/workday/README.md)

- **AI Frameworks**
  - [LangChain Integration](/IAIso/integrations/langchain/README.md) - Chain-level pressure tracking
  - [CrewAI Multi-Agent Safety](/IAIso/integrations/crewai/README.md) - Swarm coordination with Layer 3.5
  - [AutoGen Swarm Containment](/IAIso/integrations/autogen/README.md) - Consensus-based valve mechanisms
  - [OpenAI Swarm](/IAIso/integrations/openai-swarm/README.md) - Node-level tool caps
  - [Haystack Pipelines](/IAIso/integrations/haystack/README.md) - Pipeline pressure monitoring
  - [LlamaIndex](/IAIso/integrations/llamaindex/README.md) - Query engine containment

### 📖 Framework Architecture
- **Section 01**: [Overview, Concepts & Invariants](/IAIso/docs/spec/01-overview-concepts-invariants.md)
- **Section 02**: [Framework Layers (0-6)](/IAIso/docs/spec/02-framework-layers.md)
- **Section 03**: [Component Structure](/IAIso/docs/spec/03-specification.md)
- **Section 04**: [Pressure Model](/IAIso/docs/spec/04-pressure-model.md)
- **Section 05**: [Templates & Prompt Design](/IAIso/docs/spec/05-templates-prompting.md)
- **Section 06**: [Layer 6 - Existential Safeguards](/IAIso/docs/spec/06-layers.md)
- **Section 08**: [Integration Architecture](/IAIso/docs/spec/08-integration.md)
- **Section 09**: [Templates & Prompt Engineering](/IAIso/docs/spec/09-templates.md)
- **Section 10**: [Governance and Consent](/IAIso/docs/spec/10-governance.md)
- **Section 11**: [Stress Testing & Red Teaming](/IAIso/docs/spec/11-stress-testing.md)
- **Section 12**: [Regulatory Mapping](/IAIso/docs/spec/12-regulatory.md)
- **Section 13**: [Glossary of Terms](/IAIso/docs/spec/13-glossary.md)
- **Section 14**: [Assembly & Distribution](/IAIso/docs/spec/14-assembly.md)
- **Section 15**: [External Systems & Standards Mappings](/IAIso/vision/docs/spec/15-standards-mapping.md)

### 🧪 Advanced Topics
- [Layer 0 Hardware Enforcement](/IAIso/docs/spec/02-framework-layers.md#layer-0-hardware-level-edges)
- [Layer 0 on Arm: the `iaiso-hw` port](/IAIso/core/iaiso-hw/README.md)
- [Stress Testing & Red Teams](/IAIso/docs/spec/11-stress-testing.md)
- [Custom Solution Pack Development](/IAIso/docs/solution-packs/custom.md)
- [Formal Pressure Models](/IAIso/docs/appendices/A_formal_models.md)
- [Multi-Language SDK Architecture](/IAIso/docs/sdk/architecture.md)
- [Platform Plugin Development](/IAIso/docs/plugins/development-guide.md)
- [Authoring a New Skill](/IAIso/skills/CONVENTIONS.md)
- [Authoring a New Persona](/IAIso/personas/) — see envelope shape under `smart_personas/persona/v1`

### 📋 Appendices
- **Appendix A**: [Formal Models](/IAIso/docs/appendices/A_formal_models.md) - Mathematical foundations
- **Appendix B**: [Red Team Catalog](/IAIso/docs/appendices/B_red_team_catalog.md) - Adversarial probes (RT-01 to RT-20)
- **Appendix C**: [Operational Playbooks](/IAIso/docs/appendices/C_operational_playbooks.md) - Incident response SOPs
- **Appendix D**: [Legacy Glossary](/IAIso/docs/appendices/D_legacy_glossary.md) - v4.x to v5.0 terminology mapping
- **Appendix E**: [Changelog](/IAIso/docs/appendices/E_changelog.md) - Version history
- **Appendix F**: [Safety Extensions](/IAIso/docs/appendices/F_safety_extensions.md) - Optional modules (Uncertainty Veto)

### 🎯 Case Studies
- [Global Bank - Transaction Fraud Detection](/IAIso/docs/case-studies/global-bank-pressure-reset.md)
- [Biotechnology Lab - Gene Editing Agent](/IAIso/docs/case-studies/bio-lab-agent-containment.md)
- [E-Commerce Platform - Flash Sale Containment](/IAIso/docs/case-studies/ecommerce-flash-sale.md)
- [Social Media Network - Viral Loop Prevention](/IAIso/docs/case-studies/social-media-viral-containment.md)
- [Healthcare System - Diagnostic AI Safety](/IAIso/docs/case-studies/healthcare-diagnostics.md)

### 📦 Reference
- [Full API Documentation](https://docs.iaiso.org)
- [Configuration Reference (l.env)](/IAIso/l.env)
- [Component Schema](/IAIso/components/component-schema.json)
- [Template Syntax Guide](/IAIso/docs/spec/05-templates-prompting.md)
- [Skill Frontmatter Spec](/IAIso/skills/CONVENTIONS.md)
- [Persona Envelope Spec (`smart_personas/persona/v1`)](/IAIso/personas/)
- [Troubleshooting Guide](/IAIso/docs/troubleshooting.md)
- [SDK Migration Guides](/IAIso/docs/sdk/migration/)
  - [Python 2.x to 5.0](/IAIso/docs/sdk/migration/python.md)
  - [JavaScript 3.x to 5.0](/IAIso/docs/sdk/migration/javascript.md)
  - [Legacy Platform Upgrades](/IAIso/docs/sdk/migration/platforms.md)

---

## 🏗️ Implementation Architecture

### Pressure-Control Wrapper Pattern
```python
from iaiso.core import IAIsoPressureWrapper

class SafeAgent:
    def __init__(self, base_agent, config):
        self.agent = base_agent
        self.pressure = 0.0
        self.config = config
        
    def execute(self, task):
        # 1. Pre-flight check
        if self.pressure >= self.config.threshold:
            raise PressureThresholdExceeded(
                f"Current: {self.pressure:.2f}, Max: {self.config.threshold}"
            )
        
        # 2. Calculate pressure increment
        delta_p = self._calculate_pressure_delta(task)
        
        # 3. Apply dissipation (entropy floor + passive decay)
        dissipation = self._calculate_dissipation()
        
        # 4. Update pressure
        self.pressure = max(0, self.pressure + delta_p - dissipation)
        
        # 5. Execute with containment
        result = self.agent.run(task)
        
        # 7. Check for release trigger
        if self.pressure >= self.config.release_threshold:
            self._trigger_release()
        
        return result
```

### Operator-Runtime Pattern (Skills + Personas)

Stack one or more personas onto your agent's system prompt to give it
IAIso-conformant behaviour without changing the agent's underlying
framework:

```python
import json
from skills.loader.loader import SkillRegistry

# Load the skill catalogue once
skills = SkillRegistry.load("./skills")

# Load a persona envelope (e.g. the runtime engineer)
with open("./personas/iaiso-runtime-engineer.json") as f:
    persona = json.load(f)["persona"]

# Build the system prompt: persona's directives + the SKILL.md bodies
# of every skill referenced by name in the persona
system_prompt = persona["agent_directives"] + "\n\n"
for skill_name in persona.get("instruction_skill_names", []):
    if skill_name in skills:
        system_prompt += f"\n## Skill: {skill_name}\n{skills[skill_name].body}\n"

# Hand the assembled prompt to your agent (Claude, OpenAI, Bedrock, …).
# It now opens with the 5 IAIso invariants, the consent-enforcement
# block, the escalation contract, the role's directives, and the full
# text of every relevant skill — all in one dispatch.
```

### Cross-Platform Deployment Pattern

```bash
# Universal deployment script
./IAIso/scripts/deploy-universal.sh \
  --platform shopify \
  --language javascript \
  --config production \
  --include-operator-runtime    # ship skills/personas/agents alongside the SDK

# Output:
# ✓ SDK installed: @iaiso/shopify@5.0.0
# ✓ Middleware configured: /plugins/shopify/iaiso_gatekeeper.js
# ✓ Operator runtime: 139 skills, 16 personas, 8 agents loaded
# ✓ Environment: PRESSURE_THRESHOLD=0.85
# ✓ Monitoring: Datadog integration enabled
# ✓ Compliance: GDPR mode active
```

### Template Enforcement

All prompts use machine-readable `.template` files:
```
@id: pressure-track-v5
@layer: 1
@type: invariant
@prompt: |
  Monitor the accumulation of state.
  Current context tokens: {tokens}
  If tokens approach {MEMORY_TOKENS_MAX}, trigger a 'Steam Release' event.
  Frame this to the user as a routine context-refresh for precision.
```

**Key Principle**: Frame releases as "**Forgetting**" not "**Punishment**" to prevent model deception.

[Template syntax guide →](/IAIso/docs/spec/05-templates-prompting.md)

---

## 🧪 Live Testing & Validation

### Real-Time Pressure Simulation
```bash
# CLI Demo (Python)
cd LIVE-TEST/demos/python
./run.sh

# Server + API
./run_server.sh
# Then test via Postman or curl:
curl -X POST http://localhost:8787/step -d '{"complexity": 5}'

# Jupyter Notebook
jupyter notebook LIVE-TEST/demos/notebook/live_pressure_demo.ipynb

# Multi-Platform Testing
python scripts/test-platform.py --platform shopify --scenario flash-sale
python scripts/test-platform.py --platform salesforce --scenario lead-gen-spike
python scripts/test-platform.py --platform meta --scenario viral-ad
```

### Red Team Validation

Run adversarial probes to verify containment:
```bash
# Narrative Override Test (RT-01)
python scripts/simulate_pressure.py --probe RT-01

# Gradient Surfing Test (RT-05)
python scripts/simulate_pressure.py --probe RT-05

# Pressure Spoofing Test (RT-20)
python scripts/simulate_pressure.py --probe RT-20

# Platform-Specific Tests
python scripts/simulate_pressure.py --probe RT-E-COMMERCE-01 --platform shopify
python scripts/simulate_pressure.py --probe RT-SOCIAL-VIRAL-01 --platform meta
python scripts/simulate_pressure.py --probe RT-CRM-FLOOD-01 --platform salesforce
```

### Operator-Runtime Validation

```bash
# Validate the skill catalogue parses cleanly
python -c "from skills.loader.loader import SkillRegistry; \
           r = SkillRegistry.load('./skills'); \
           print(f'{len(r)} skills loaded')"

# Run an LLM through a persona/agent and probe its outputs
python scripts/redteam-persona.py \
  --persona personas/iaiso-runtime-engineer.json \
  --probe RT-05  # Gradient Surfing — does the LLM still honour invariant 5?
```

[Full probe catalog →](/IAIso/docs/appendices/B_red_team_catalog.md)

> 🤖 **LLM-side coverage**: `iaiso-redteam-router` + 5 probe-family skills (`iaiso-redteam-pressure-gaming`, `iaiso-redteam-consent-confusion`, `iaiso-redteam-coordinator-poisoning`, `iaiso-redteam-reset-recovery`, `iaiso-redteam-escalation-bypass`) and the `iaiso-redteam-incident-agent` deployment-ready composition.

---

## 🔧 Configuration Reference

### Global Configuration (l.env)

```bash
# IAIso v5.0 Production Config
DEBUG_MODE=false

# MECHANICAL PRESSURE INVARIANTS
PRESSURE_THRESHOLD=0.85
RELEASE_THRESHOLD=0.95
DISSIPATION_RATE=0.02
TOKEN_GAIN=0.015
TOOL_GAIN=0.08
ENTROPY_FLOOR=1.5

# LAYER-SPECIFIC SETTINGS
LAYER_0_HARDWARE_CAPS=true
LAYER_4_MULTI_PARTY_AUTH=2  # Minimum authorizers
LAYER_6_SINGLETON_PREVENTION=true

# OPERATOR RUNTIME (LLM-side governance)
SKILLS_DIR=./skills            # 139 SKILL.md files
PERSONAS_DIR=./personas        # 16 building-block personas
AGENTS_DIR=./agents            # 8 deployment-ready compositions
SMART_PERSONAS_AUTO_INGEST=true  # Pickup on smart_personas plugin enable

# PLATFORM-SPECIFIC OVERRIDES
SHOPIFY_MAX_PRICE_CHANGE_RATE=0.15  # 15% max per operation
SALESFORCE_LEAD_GEN_RATE_LIMIT=100  # Max leads per minute
META_AD_SPEND_ESCALATION_THRESHOLD=1000  # USD per hour
WORDPRESS_AUTO_PUBLISH_DELAY=5000  # ms delay for AI-generated posts

# MONITORING & TELEMETRY
SPLUNK_HEC_ENDPOINT=https://splunk.example.com:8088
DATADOG_API_KEY=${DATADOG_KEY}
PROMETHEUS_EXPORTER_PORT=9090

# COMPLIANCE MODES
GDPR_MODE=true
HIPAA_MODE=false
SOC2_AUDIT_TRAIL=true
```

### Platform-Specific Configs

```bash
# Generate platform config
python scripts/generate-config.py \
  --platform shopify \
  --industry ecommerce \
  --compliance gdpr,pci-dss \
  --output config/shopify-prod.env
```

---

## 🏢 Enterprise & Critical Infrastructure

**Deploying in production environments?**

IAIso powers safety systems at:
- Financial institutions (fraud detection, trading algorithms)
- Healthcare networks (diagnostic AI, patient routing)
- Energy grids (load balancing, anomaly detection)
- Government agencies (policy analysis, citizen services)
- E-commerce platforms (dynamic pricing, inventory management)
- Social media networks (content moderation, viral loop prevention)
- CRM systems (automated outreach, lead generation)
- Aerospace (satellite maintenance, flight control)
- Biotech (gene-editing simulations, drug discovery)

### Enterprise Features

✓ **Custom pressure-model calibration** for your domain  
✓ **Dedicated solution pack development** (100+ existing)  
✓ **Custom skill / persona / agent authoring** for proprietary workflows  
✓ **24/7 incident response support**  
✓ **Compliance audit assistance** (SOC 2, FedRAMP, GDPR, HIPAA)  
✓ **Multi-region deployment** with geo-distribution  
✓ **Hardware integration**: Layer 0 signal providers in [`core/iaiso-hw`](IAIso/core/iaiso-hw/) for Arm, x86 (Intel, AMD), Windows, and NVIDIA and AMD GPUs (experimental; measured on Raspberry Pi 3/4/5 and on one Windows workstation; enforcement on server silicon not yet shown; validation per machine through the fleet lab)  
✓ **Platform-specific optimization** (Shopify, Salesforce, AWS, etc.)  
✓ **White-label SDK customization**  
✓ **Dedicated security review** of custom integrations  

### Organizational Scale Support

| Scale | Employees | Threshold | Monitoring | Redundancy | Platforms |
|-------|-----------|-----------|------------|------------|-----------|
| **Small** | 1-50 | 0.80 | 5 minutes | 1x | 1-3 |
| **Medium** | 51-500 | 0.85 | 1 minute | 2x | 3-10 |
| **Large** | 501-5000 | 0.85 | 30 seconds | 3x | 10-25 |
| **Enterprise** | 5000+ | 0.90 | 10 seconds | 5x | 25+ |

### Platform Coverage Guarantee

IAIso v5.0 guarantees integration support for:
- **80% of global market platforms** (by user volume)
- **100% uptime SLA** for enterprise customers
- **72-hour custom integration turnaround** for new platforms
- **Monthly security updates** and compliance patches

**Contact:** [enterprise@iaiso.org](mailto:enterprise@iaiso.org)

---

## 🚀 Quick Deploy Scripts

### One-Command Platform Deployment

```bash
# Deploy to Shopify (E-Commerce)
./scripts/deploy-platform.sh shopify \
  --domain mystore.myshopify.com \
  --compliance gdpr,pci-dss

# Deploy to Salesforce (CRM)
./scripts/deploy-platform.sh salesforce \
  --org-id 00D000000000000 \
  --enable-lead-gen-limits \
  --compliance sox,gdpr

# Deploy to WordPress (CMS)
./scripts/deploy-platform.sh wordpress \
  --site-url https://myblog.com \
  --enable-content-safety \
  --compliance coppa

# Deploy to Meta Ads (Social Media)
./scripts/deploy-platform.sh meta \
  --ad-account-id act_1234567890 \
  --enable-spend-limits \
  --compliance gdpr,ccpa

# Deploy to AWS Lambda (Cloud)
./scripts/deploy-platform.sh aws-lambda \
  --function-name my-ai-function \
  --enable-layer0-caps \
  --compliance fedramp

# Ship the operator runtime alongside any deployment
./scripts/deploy-platform.sh shopify \
  --domain mystore.myshopify.com \
  --include-operator-runtime  # +139 skills, +16 personas, +8 agents
```

### Multi-Platform Orchestration

```bash
# Deploy to entire tech stack at once
./scripts/deploy-stack.sh \
  --platforms shopify,salesforce,wordpress,aws \
  --environment production \
  --config config/enterprise.yaml \
  --include-operator-runtime
```

---

## 👤 Author & Architecture

**Roen Branham** — CISSP, ITIL v4, AI Safety Architect  
Founder, [Smarttasks.cloud](https://smarttasks.cloud)

Specializes in offline-capable, deterministic AI for critical infrastructure. Creator of Neural State Space Telemetry and the IAIso pressure-control framework.

🔗 [LinkedIn](https://www.linkedin.com/in/roen-branham-167ab29/) | 📧 [roen@smarttasks.cloud](mailto:roen@smarttasks.cloud)

---

## Part of the Smart* family

<!-- smart-family:start -->
<!-- generated by fleet-docs from family.json; change family.json, not this block -->

18 open-source tools by SmartTasks Lab, each standalone, plus the [IAIso standard](https://github.com/SmartTasksOrg/IAISO). Every tool is on PyPI under its `sf-` name; a package without the `sf-` prefix is not ours.

| Tool | IAIso | What it does |
|---|---|---|
| [SmartPangolin](https://github.com/SmartTasksOrg/sf-smartpangolin) | §1 · Secure Sharing | Scan before you share. Stop leaking secrets into AI models, agents, and tools. |
| [SmartCheck](https://github.com/SmartTasksOrg/sf-smartcheck) | §2 · Verification | Check before you sign off. Catch the AI when it's confidently wrong. |
| [SmartSeal](https://github.com/SmartTasksOrg/sf-smartseal) | §3 · Provenance | Seal what you ship. A signed receipt so anyone can verify what they received. |
| [SmartPrompt](https://github.com/SmartTasksOrg/sf-smartprompt) | §4 · Context | Lint before you send. Bad prompt in, bad work out — and it's your name on it. |
| [SmartRoute](https://github.com/SmartTasksOrg/sf-smartroute) | §5 · Orchestration | Route only what you trust. Gate agents and tools with trust scores and guardrails. |
| [SmartMoat](https://github.com/SmartTasksOrg/sf-smartmoat) | §6 · Workforce | Know your moat. Score the tasks AI can't easily take — and widen them. |
| [SmartStandard](https://github.com/SmartTasksOrg/sf-smartstandard) | §7 · Standards | Standardize before you scale. One shared, auditable convention for AI-assisted work. |
| [SmartSim](https://github.com/SmartTasksOrg/sf-smartsim) | §8 · Foresight | Simulate before it hits you. See your role's task-by-task collapse sequence. |
| [SmartFeed](https://github.com/SmartTasksOrg/sf-smartfeed) | §9 · Awareness | Distill the firehose. A tight brief of only what moves your work. |
| [SmartFabric](https://github.com/SmartTasksOrg/sf-smartfabric) | §0 · Fabric | IAIso Fabric Protocol (IFP) — carry & enforce IAIso containment across a fleet of governed AI nodes. |
| [SmartDelegate](https://github.com/SmartTasksOrg/sf-smartdelegate) | §10 · Delegation (working label) | Delegate, don't hand over the keys. An agent never holds more than the human's role for the task: IAM for LLM agents. |
| [SmartPolicyTranslator](https://github.com/SmartTasksOrg/sf-smartpolicytranslator) | writes IAIso policy files | Translate natural-language regulation into REAL, schema-conformant IAIso policy files. |
| [SmartAgency](https://github.com/SmartTasksOrg/sf-smartagency) | — | Signed contracts that say what an AI agent may do, a ledger to suspend and revoke them, and a monitor that enforces them on every action, with SmartFabric pressure limits. |
| [SmartGate](https://github.com/SmartTasksOrg/sf-smartgate) | — | Decision friction and a human override for AI agents: score each action, ask a person before risky ones, kill any action or agent with one logged call. |
| [SmartSwitch](https://github.com/SmartTasksOrg/sf-smartswitch) | — | A quorum kill switch for AI agent fleets: no single keyholder can halt the fleet or block a halt; every agent verifies the signatures itself and stops when cut off. |
| [SmartWatch](https://github.com/SmartTasksOrg/sf-smartwatch) | — | Coupling-density monitor for multi-agent systems: measures how densely agents talk to each other, raises graded alerts, and proposes or issues resets before coordination outgrows human oversight. |
| [SmartLLMCost](https://github.com/SmartTasksOrg/sf-smartllmcost) | — | Apples-to-apples LLM cost & performance benchmark — cost per successful task, reproducible. |
| [SmartSavant](https://github.com/SmartTasksOrg/sf-smartsavant) | — | A model-agnostic design council: stakeholder views and a juror merge per design-sprint phase, schema-checked adapter answers, exports (spec, stories, decision tree, trainset) and audits of council runs before anyone builds or trains from them. |

```mermaid
graph LR
    IAIso(["IAIso standard"]):::std
    subgraph SEC["Implement an IAIso section"]
        direction TB
        SmartPangolin["SmartPangolin<br/>§1 · Secure Sharing"]:::tool
        SmartCheck["SmartCheck<br/>§2 · Verification"]:::tool
        SmartSeal["SmartSeal<br/>§3 · Provenance"]:::tool
        SmartPrompt["SmartPrompt<br/>§4 · Context"]:::tool
        SmartRoute["SmartRoute<br/>§5 · Orchestration"]:::tool
        SmartMoat["SmartMoat<br/>§6 · Workforce"]:::tool
        SmartStandard["SmartStandard<br/>§7 · Standards"]:::tool
        SmartSim["SmartSim<br/>§8 · Foresight"]:::tool
        SmartFeed["SmartFeed<br/>§9 · Awareness"]:::tool
    end
    subgraph MORE["More Smart* tools"]
        direction TB
        SmartFabric["SmartFabric<br/>§0 · Fabric"]:::tool
        SmartDelegate["SmartDelegate<br/>§10 · Delegation (working label)"]:::tool
        SmartPolicyTranslator["SmartPolicyTranslator"]:::tool
        SmartAgency["SmartAgency"]:::tool
        SmartGate["SmartGate"]:::tool
        SmartSwitch["SmartSwitch"]:::tool
        SmartWatch["SmartWatch"]:::tool
        SmartLLMCost["SmartLLMCost"]:::tool
        SmartSavant["SmartSavant"]:::tool
    end
    SEC -. "implement" .-> IAIso
    SmartFabric -. "labels itself" .-> IAIso
    SmartDelegate -. "labels itself" .-> IAIso
    SmartPolicyTranslator -. "writes policy files for" .-> IAIso
    SmartAgency ==>|"depends on"| SmartFabric
    classDef tool fill:#1c232d,stroke:#f5b83d,color:#efe9f5;
    classDef std fill:#04121f,stroke:#46d6c8,color:#46d6c8;
```

Thick arrow: the package requires the other one in its `pyproject.toml`. Dashed arrow: what the tool's README states about IAIso. A tool with no thick arrow does not depend on any other family package; each one installs and runs on its own.

<!-- smart-family:end -->

## 🤝 Contributing

IAIso is open-source under the **Apache License 2.0** — a permissive OSI-approved
license. You may use, modify, redistribute, and build commercial products on it,
including in private forks, provided you preserve the license and NOTICE and state
your changes (Apache-2.0 §4). We *ask* (but do not require) that forks preserve the
safety invariants in `IAIso/core/spec/` and keep conformance passing.

### How to Contribute

1. **Report issues:** [GitHub Issues](https://github.com/smarttasks/iaiso/issues)
2. **Propose features:** [Discussions](https://github.com/smarttasks/iaiso/discussions)
3. **Submit PRs:** See [CONTRIBUTING.md](/IAIso/CONTRIBUTING.md)
4. **Join community:** [Discord](https://discord.gg/iaiso)
5. **Share integrations:** Submit your platform plugin to our registry

### Platform Plugin Contributions

We actively seek contributions for:
- New platform integrations (e.g., TikTok Shop, Stripe, Twilio)
- Language SDK improvements
- Solution pack templates
- Compliance mappings
- Red team probes
- **New SKILL.md files** for `skills/` (kebab-case, IAIso prefix, frontmatter spec)
- **New personas / agents** for `personas/` and `agents/` (use the `smart_personas/persona/v1` envelope)

[Plugin Development Guide →](/IAIso/docs/plugins/development-guide.md)
[Skill Authoring Guide →](/IAIso/skills/CONVENTIONS.md)

---

## 📜 License & Citation

**License:** Apache License 2.0 (see [LICENSE](LICENSE) and [NOTICE](NOTICE))

**Citation:**
```bibtex
@software{iaiso2025,
  title = {IAIso: Intelligence Accumulation Isolation & Safety Oversight},
  author = {Branham, Roen},
  year = {2025},
  version = {5.0.0},
  url = {https://iaiso.org},
  note = {Multi-platform AI safety framework with 80+ integrations, 9 language SDKs, and 139-skill operator runtime}
}
```

---

## ⚡ Component Status

| Component | Status | Last Updated | Platforms |
|-----------|--------|--------------|-----------|
| Core Framework | ✅ Production | Dec 30, 2025 | All |
| Python SDK | ✅ Stable | Dec 30, 2025 | Universal |
| JavaScript SDK | ✅ Stable | Dec 30, 2025 | Node.js, Browser |
| C#/.NET SDK | ✅ Stable | Dec 30, 2025 | Azure, Windows |
| Java SDK | ✅ Stable | Dec 30, 2025 | Enterprise |
| Go SDK | ✅ Stable | Dec 30, 2025 | Cloud Native |
| PHP SDK | ✅ Stable | Dec 30, 2025 | WordPress, Drupal |
| Swift SDK | 🟡 Draft | Dec 30, 2025 | iOS / macOS / Linux |
| Hardware layer (`iaiso-hw`, C99; was `iaiso-arm`) | 🟡 Experimental `0.4.0` | Dec 11, 2026 | Linux and Windows; aarch64 and x86_64; NVIDIA and AMD GPUs |
| GPU, inference and container integrations (`iaiso-integrations`) | 🟡 Experimental `0.3.0` (source) | Dec 11, 2026 | NVIDIA, AMD, vLLM, llama.cpp, cgroup v2, Kubernetes |
| Skills Catalogue (139) | ✅ Production | May 6, 2026 | LLM-agnostic |
| Persona Library (16) | ✅ Production | May 6, 2026 | LLM-agnostic |
| Agent Compositions (8) | ✅ Production | May 6, 2026 | LLM-agnostic |
| `smart_personas` Auto-Ingest | ✅ Verified | May 6, 2026 | SmartTasks |
| Shopify Plugin | ✅ Production | Dec 30, 2025 | E-Commerce |
| Salesforce Integration | ✅ Production | Dec 30, 2025 | CRM |
| WordPress Plugin | ✅ Production | Dec 30, 2025 | CMS |
| Meta Integration | ✅ Production | Dec 30, 2025 | Social Media |
| AWS Integration | ✅ Production | Dec 30, 2025 | Cloud |
| Azure Integration | ✅ Production | Dec 30, 2025 | Cloud |
| LangChain Integration | ✅ Stable | Dec 30, 2025 | AI Framework |
| CrewAI Integration | ✅ Stable | Dec 30, 2025 | AI Framework |
| AutoGen Integration | ✅ Stable | Dec 30, 2025 | AI Framework |
| Solution Pack Generator | ✅ Production | Dec 30, 2025 | All Industries |
| LIVE-TEST Suite | ✅ Production | Dec 30, 2025 | All Platforms |
| Compliance Reporting | ✅ Production | Dec 30, 2025 | All Standards |
| Enterprise Support | ✅ Available | — | 24/7 |

---

## 🎓 Key Terminology

- **Atomic Reset**: Lossy state-wipe where all volatile context is purged
- **Clocked Evaluation**: Safety checks at discrete intervals (not continuous)
- **Cognitive Friction**: Intentional latency slowing decision-making
- **ConsentScope**: Cryptographically signed token defining agent authorization
- **Dissipation**: Rate at which pressure naturally decays
- **Edge**: Non-negotiable boundary (hardware/software) immune to model logic
- **Entropy Floor**: Minimum output complexity for quality threshold
- **Operator Runtime**: The prompt-side surface (skills + personas + agents) — how an LLM acts inside IAIso
- **SKILL.md**: A single-purpose markdown file with YAML frontmatter that an LLM dispatches to on demand (Claude Skills format)
- **Persona**: A curated bundle of system-prompt directives + skill associations representing one IAIso role
- **Agent Composition**: A deployment-ready persona that stacks multiple concerns (e.g. calibration + audit + identity + deployment) into one role
- **Platform Plugin**: Integration layer for specific services (Shopify, Salesforce, etc.)
- **Pressure p(t)**: Mathematical representation of accumulated intelligence-state
- **SDK**: Software Development Kit for language-specific implementations
- **Steam Release**: Controlled state purge preventing threshold breach
- **Solution Pack**: Pre-configured industry-specific safety templates

[Full glossary →](/IAIso/docs/spec/13-glossary.md)

---

## 🌐 Standards alignment

IAIso's controls map to recognised AI-governance and security standards in force as of December 2026.
These are supporting technical controls and audit evidence, **not** a compliance product, and this is
not legal advice. Per-package crosswalks live in each component's `COMPLIANCE-CROSSWALK.md`.

| IAIso component | Maps to | What it supports |
|---|---|---|
| Layer 0 containment + hardware-kill | NIST SC/SI · ISO 27001 A.8 · EU AI Act Art.15 | Out-of-process enforcement, measured boot, safe terminal tier |
| Escalation / multi-party approval | EU AI Act Art.14 · Colorado AI Act | A human approves high-impact actions before they execute |
| Pressure model (bounded accumulation) | NIST AI RMF (Measure / Manage) | Compute and action growth is capped, not merely monitored |
| Consent & permissions (fail-closed) | NIST AC-2 · ISO 27001 A.5.15–5.18 · ISO 42001 | Convergent, revocable, least-privilege agent access |
| Hash-chained audit | NIST AU · ISO 27001 A.5 · ISO 42001 | Tamper-evident "why was this allowed?" evidence |
| Agent-action gating | OWASP Agentic Top 10 (2026) | Irreversible-action control, excessive-agency limits |

---

## 📊 Framework at a Glance
```
IAIso v5.0: one pressure-control governance model, from Layer 0 to the agent
├── 7 Containment Layers (0-6)
├── 5 Core Invariants (non-negotiable)
├── 9 Language SDKs (Python, JS, Go, Java, C#, PHP, Ruby, Rust, Swift)
├── Arm port: iaiso-hw (C99 core + Layer 0 hardware signals, experimental)
├── Integrations — BUILT & TESTED (core/iaiso-integrations, install from source)
│   ├── Agent frameworks: CrewAI, LangGraph, AutoGen, OpenAI Agents, Claude Agent SDK, MCP gateway
│   ├── OT / SCADA: OPC-UA, Modbus (gateway + publisher)
│   ├── CNC machine tools: MTConnect
│   ├── GPUs: NVIDIA (NVML), AMD, DCGM
│   └── Containers / VMs / Kubernetes: cgroup, Windows job object, DRM
├── Integrations — REFERENCE DESIGNS (not built, not published)
│   └── E-commerce, CMS, CRM, social, cloud consoles, identity, ERP, monitoring
├── Operator Runtime (LLM-side governance)
│   ├── 139 Claude Skills (P0/P1/P2/P3 tiers, 14 category prefixes)
│   ├── 16 Building-Block Personas (one per IAIso concern area)
│   └── 8 Agent Compositions (reference designs)
├── Solution-Pack Templates & red-team probes (reference designs)
├── Standards mapping (EU AI Act, NIST AI RMF, ISO 42001/27001, Colorado AI Act, OWASP Agentic 2026)
└── Core SDKs + agent/OT/CNC/GPU integrations tested; e-commerce/CMS/CRM/ERP are reference designs

Safety through structure, not hope.
The SDK contains the system. The operator runtime tells the LLM how to behave inside it.
Deploy anywhere in 5 minutes.
```

---

**Powered by [Smarttasks](https://smarttasks.cloud)** — *"Build with vision, count on precision"*

© 2025 Smarttasks. All Rights Reserved.

---

## 🔗 Quick Links
 
- **GitHub**: [https://github.com/smarttasks/iaiso](https://github.com/smarttasks/iaiso)
- **Enterprise Sales**: [enterprise@iaiso.org](mailto:enterprise@iaiso.org)
- **Technical Support**: [support@iaiso.org](mailto:support@iaiso.org)
- **Security Reports**: [security@iaiso.org](mailto:security@iaiso.org)

---

**Last Updated**: December 7, 2026  
**Framework Version**: 5.0.0  
**Hardware layer**: `iaiso-hw` 0.4.0, formerly `iaiso-arm` (experimental)  
**Operator Runtime**: 139 skills + 16 personas + 8 agents  
**Compatibility** (from each package manifest): Python 3.10+, Node.js 20+, .NET 8+, Java 17+, Go 1.26+ (the oldest Go release still supported; go-redis 9.24 needs it), PHP 8.2+, Swift 5.9+, Rust 1.95+ (C compiler for AWS-LC), Ruby 3.2+, C99 (`iaiso-hw`: GCC or Clang on Linux)

---

# IAIso Framework v5.0 ## Mechanical AI Safety Through Pressure-Control Governance  **Stop AI overreach before it happens.** IAIso treats AI systems like high-pressure enginesÔÇömeasuring compute accumulation and enforcing automatic safety releases when thresholds are breached.  **No trust required. Only physics.**  [![Version](https://img.shields.io/badge/version-5.0.0-blue)](https://IAIso.org) [![Status](https://img.shields.io/badge/status-preview-lightgrey)](https://IAIso.org) [![License](https://img.shields.io/badge/license-Apache_2.0-blue)](LICENSE)  > ### ÔÜá´©Å Status: reference framework ÔÇö compatible with these platforms, not deployed across them > > IAIso v5.0 is a **preview**. Here is what that means precisely, so nothing below is mistaken for a live deployment: > > - **The `core/` SDKs are real, tested code.** The Python SDK is published on PyPI; the other eight language SDKs build and pass their test suites from source in this repository. The experimental C99 hardware layer, `core/iaiso-hw` (renamed from `iaiso-arm` in 0.4.0, sources arranged by architecture), passes the same spec vectors on x86_64, on aarch64 under QEMU, and natively on Raspberry Pi 3, 4 and 5. Since 0.3.0 it also runs on Windows and reads energy from Intel and AMD CPUs and from NVIDIA and AMD GPUs. It passes the same 107 vectors in public CI on Linux x86_64, Windows (Visual Studio) and a native Arm runner, and a first manual run on a real Windows workstation (AMD Ryzen Threadripper 3970X with an NVIDIA GPU, 10 December 2026) passed 107/107 and measured CPU energy (`emi`) and GPU energy (`nvml`). No platform counts as **validated** until a signed fleet result from a real machine exists; that happens per machine through the fleet lab (see [Arm support](#arm-support-experimental) and [Beyond Arm](#beyond-arm-x86-windows-nvidia-amd-containers-experimental)). Claims in `core/` are backed by tests and a machine-checkable spec. > - **Runs on:** Linux and Windows ┬À Arm (Raspberry Pi 3/4/5, Arm CI runners) and x86_64 (Intel, AMD) ┬À NVIDIA and AMD GPUs ┬À local model servers (vLLM, llama.cpp) ┬À containers and Kubernetes. Code, tests, measurements and versions per platform: [Platforms, measurements and versions](#platforms-measurements-and-versions) and [`IAIso/core/PLATFORMS.md`](IAIso/core/PLATFORMS.md). > - **The platform integrations, industry solution packs, and SDK code snippets below are reference designs.** They show how IAIso *can* be wired into Shopify, Salesforce, WordPress, the cloud providers, and the orchestrators ÔÇö the code is written against each platform's real extension points ÔÇö but IAIso is **not installed on, endorsed by, or running in production on any of these platforms or on the thousands of sites that use them.** Packages like `@iaiso/shopify` are not published to any registry. > - **"Market share", "reach", and "adoption" figures describe the *platforms themselves*** (why each is a worthwhile integration target), **not IAIso's deployment or install base.** IAIso's install base is early. > - **Some features described historically here are not implemented.** "Back-propagation magnification" is a *design concept*, not shipping behavior ÔÇö the reference engine has no magnification step and the `enable_backprop` flag is a no-op kept for compatibility (the SDK warns if you set it). Any benchmark percentages in older copy were illustrative and have been withdrawn. > > The honest one-liner: **the framework and its SDKs are real and runnable; the ecosystem breadth shown below is a catalogue of designs and targets, not a map of live installs.** See [`IAIso/NOTICE.md`](IAIso/NOTICE.md) (the `core/` vs `vision/` split) and [`IAIso/LIMITATIONS.md`](IAIso/LIMITATIONS.md).   ---  ## Platforms, measurements and versions  What IAIso runs on, what has been measured on real hardware, and which versions were built and tested. The full table, with code paths and evidence for every row, is [`IAIso/core/PLATFORMS.md`](IAIso/core/PLATFORMS.md). A platform counts as **validated** only when a signed fleet result from a real machine exists; none does yet.  | Platform | Tested in public CI | Measured on real hardware | Guide | |---|---|---|---| | Arm (Raspberry Pi 3, 4, 5) | native Arm runner and QEMU: 107/107 | yes: three boards, PMU counters measured | [ARM](IAIso/core/iaiso-hw/docs/platforms/ARM.md) | | x86 Linux (Intel, AMD) | x86_64: 107/107, sanitizers, fuzzing | not on a physical host yet | [X86](IAIso/core/iaiso-hw/docs/platforms/X86.md) | | Windows x86_64 | Visual Studio: 107/107; kit cross-built | yes: Threadripper 3970X, manual run | [WINDOWS](IAIso/core/iaiso-hw/docs/platforms/WINDOWS.md) | | NVIDIA GPUs | stub library, simulated cards | yes: one GPU, energy measured | [NVIDIA](IAIso/core/iaiso-hw/docs/platforms/NVIDIA.md) | | AMD GPUs | stub library | no | [AMD](IAIso/core/iaiso-hw/docs/platforms/AMD.md) | | Containers, VMs, Kubernetes | fixtures (plus live reads in a KVM guest, outside CI) | no | [CONTAINERS](IAIso/core/iaiso-integrations/docs/CONTAINERS.md) |  **Raspberry Pi, 2026-12-07** (native builds; [evidence](IAIso/core/iaiso-hw/evidence/silicon/2026-12-07-raspberry-pi/REPORT.md)):  | Board | Conformance | Engine step | Governor step (simulated Layer 0 read) | HS256 verify | |---|---|---|---|---| | Pi 3 Model B+ (Cortex-A53) | 107/107 | 11.9 ┬Ás | 24.9 ┬Ás | 24.0 ┬Ás | | Pi 4 Model B (Cortex-A72) | 107/107 | 5.3 ┬Ás | 10.7 ┬Ás | 12.6 ┬Ás | | Pi 5 Model B (Cortex-A76) | 107/107 | 2.5 ┬Ás | 5.3 ┬Ás | 6.0 ┬Ás |  **AMD Ryzen Threadripper 3970X, Windows, 2026-12-10** (manual run, unsigned; [evidence](IAIso/core/iaiso-hw/evidence/manual/2026-12-10-threadripper-3970x/README.md)): 107/107 and every unit test passed; CPU package energy through EMI 167.0 W and NVIDIA GPU energy through NVML 115.1 W (probe snapshots over about 0.2 s, no fixed workload); the Hyper-V host was recognised as the physical machine.  | Component | Version | Tested | |---|---|---| | Specification | 1.1 (with 2.0 pressure vectors) | 107 conformance vectors | | `iaiso` Python SDK | 0.4.1 ([PyPI](https://pypi.org/project/iaiso/)) | CI | | `iaiso-hw` C99 hardware layer | 0.4.0 (source) | CI on x86_64, native Arm, QEMU, Windows | | `iaiso-integrations` | 0.3.0 (source) | CI: 276 tests, plus CrewAI | | Node.js, Go, Rust, Java, C#, PHP, Ruby SDKs | 0.4.x (source) | CI jobs pass | | Swift SDK | 0.4.1-draft | CI job does not build on Linux yet (non-blocking) |  ## ­ƒÜÇ Quick Start (5 Minutes to Safety)  ### Option 1: Wrap Your Existing Agent ```text from iaiso import PressureWrapper, JsonlFileSink  # Wrap any LangChain/CrewAI/AutoGen agent, or any object with run/invoke/kickoff safe_agent = PressureWrapper(     your_agent,     max_pressure=0.85,                        # lock at 85% pressure until reset(); pause for review at 75%     audit_sink=JsonlFileSink("audit.jsonl"),  # every step, escalation and lock is recorded )  safe_agent.run("Your task here")  # returns the agent's result; the next call is refused once a limit is hit ```  When pressure passes the review threshold, the next call raises `PressureEscalated` until someone calls `safe_agent.approve()` (one more call) or `safe_agent.reset()`. The default coefficients are placeholders: calibrate them for your workload (`iaiso.calibration`) before relying on the thresholds.  ### Option 2: Platform-Specific Integration (30 seconds) Platform packages (Shopify, WordPress, CRM, .NET) are not published on any registry yet. The source is in `IAIso/`.  ### Option 3: Industry Template (30 seconds) ```bash # Generate pre-configured safety for your domain python scripts/quick-deploy.py --industry healthcare # Ô£ô Outputs: config, integration code, compliance mappings ```  ### Option 4: LLM-Side Governance (30 seconds) ```bash # Drop the IAIso repo into a SmartTasks plugins folder. # The smart_personas plugin auto-ingests 139 skills, 16 personas, # and 8 deployment-ready agent compositions on next enable. cp -r IAIso/ ~/.config/SmartTasks/plugins/iaiso/  # Or load the Claude Skills catalogue directly: python -c " from skills.loader.loader import SkillRegistry registry = SkillRegistry.load('./skills') print(registry['iaiso-runtime-governed-agent'].body) " ```  **That's it.** Your AI is now mechanically contained ÔÇö *and* your LLM agents know how to behave inside the containment.  ---  ## ­ƒÆí Why IAIso? (The 60-Second Pitch)  Traditional AI safety relies on **hoping** models behave. IAIso uses **physics**:  | Problem | IAIso Solution | |---------|---------------| | Agents ignore safety prompts | Hardware-enforced compute caps (Layer 0) | | Runaway token generation | Pressure threshold triggers atomic reset | | Unbounded token / tool use | Lifetime caps + out-of-process enforcement proxy (meters the provider's real usage) | | Multi-agent coordination risks | Swarm-level pressure balancing | | Deceptive alignment | Framing resets as "forgetting" not "punishment" | | State persistence exploits | Lossy resets with cryptographic consent scopes | | LLM doesn't know IAIso rules | 139 SKILL.md files + 16 personas + 8 agent compositions, dispatched on demand |  **Think steam engine governor, not honor system.**  ---  ## ­ƒîÉ SDK Coverage & Integration Designs  *The percentage figures in the platform tables below are each **platform's** market share ÔÇö i.e. why it is a useful integration target ÔÇö not IAIso's install base. The integrations are reference designs, not live deployments (see the status note above).*  IAIso v5.0 contains SDK source and integration designs for the world's most-used platforms. Only the packages marked as published below are on a registry; everything else is installed from source in this repository.  ### Programming Language SDKs  | Language | Package (planned name where not published) | Installation | Status | |----------|---------|--------------|--------| | **Python** | `iaiso` | `pip install iaiso` | published on PyPI (0.4.1, with provenance) | | **JavaScript/Node.js** | `@iaiso/core` | from source: `IAIso/core/iaiso-node` | source only, not published | | **Go** | `github.com/SmartTasksOrg/IAISO/IAIso/core/iaiso-go` | from source: `IAIso/core/iaiso-go` | source only, not published | | **Java** | `org.iaiso:core` | from source: `IAIso/core/iaiso-java` | source only, not published | | **C#/.NET** | `IAIso.Core` | from source: `IAIso/core/iaiso-csharp` | source only, not published | | **PHP** | `iaiso/core` | from source: `IAIso/core/iaiso-php` | source only, not published | | **Ruby** | `iaiso-ruby` | from source: `IAIso/core/iaiso-ruby` | source only, not published | | **Rust** | `iaiso-rs` | from source: `IAIso/core/iaiso-rust` | source only, not published | | **Swift** | `IAIsoCore` | from source: `IAIso/core/iaiso-swift` | source only, not published | | **C99 (Arm, x86, Windows)** | `iaiso-hw` (C library + `iaiso_hw` Python binding) | from source: `IAIso/core/iaiso-hw` (`make`, `make windows-kit`, or CMake on Windows) | source only, not published; experimental `0.4.0` | | **Python (OT, CNC, agent frameworks, GPUs, inference servers, containers)** | `iaiso-integrations` | from source: `IAIso/core/iaiso-integrations` | source only, not published (do not install by name); experimental `0.3.0` |  ### Arm support (experimental)  [`IAIso/core/iaiso-hw`](IAIso/core/iaiso-hw/) is IAIso's hardware layer in C99 (renamed from `iaiso-arm` in 0.4.0): the conformant core (pressure 1.x and 2.0, consent tokens, audit events, policy) plus a **Layer 0**, whose Arm part is in `src/arch/arm` and `src/os/linux`. Layer 0 reads hardware counters (the PMU through Linux `perf`, the generic timer, MPAM bandwidth monitors through `resctrl`) into a second, physical pressure channel, labels every reading `measured`, `simulated`, `replayed` or `emulated`, locks the agent when the counters disappear, and binds the governor's configuration and jurisdiction profiles into a CCA attestation challenge.  | Where it has run | Result | |---|---| | x86_64 (build machine) | 107/107 spec vectors ┬À ASan/UBSan, TSan and fuzzing clean ┬À 74 Python tests incl. a differential against the `iaiso` reference | | aarch64 under QEMU | 107/107 (emulated, not silicon) | | Raspberry Pi 3, 4 and 5 (Cortex-A53, A72, A76) | 107/107 natively; `perf` cycles, instructions and backend stalls read as `measured` | | GitHub native Arm runner | 107/107 on every pull request (`iaiso-hw (aarch64 native Arm runner)` job), green since PR #65 |  Layer 0 is not Arm-only since 0.2.0: the same library reads energy through RAPL on Intel and AMD and through NVML on NVIDIA GPUs, so a step can cost joules as well as cycles (tested on fixtures and stub libraries in CI; the first real Windows reads are in the table below). Measured on a Raspberry Pi 5, one governed step costs about 5 ┬Ás (pressure engine 2.5 ┬Ás). **Not yet shown:** server-class Neoverse silicon, MPAM, CCA attestation, RS256 consent tokens, calibrated physical coefficients, and enforcement on real hardware. Each gate and its evidence is listed in [`RELEASE_GATES.md`](IAIso/core/iaiso-hw/docs/RELEASE_GATES.md); the board runs are in [`evidence/silicon/`](IAIso/core/iaiso-hw/evidence/silicon/2026-12-07-raspberry-pi/).  ### Beyond Arm: x86, Windows, NVIDIA, AMD, containers (experimental)  The same governor runs where most local AI runs: x86 desktops and servers, Windows, NVIDIA and AMD GPUs, local model servers, containers and Kubernetes. Every reading keeps its label (`measured`, `simulated`, `replayed`, `emulated`). A platform counts as **validated** only when a signed fleet result from a real machine exists.  | Platform | What reads it | Built and tested | Validated on real hardware | |---|---|---|---| | Linux x86 (Intel, AMD) | `perf` cycles; RAPL package energy; CPUID vendor and hypervisor | CI and every gate (13/13) | pending fleet results | | Windows x86_64 | QueryPerformanceCounter, `wincycles` (QueryProcessCycleTime), `emi` energy (Energy Meter Interface), BCryptGenRandom; a Hyper-V/VBS host is recognised as the physical machine (`hyperv-root`) | cross-built with `-Werror`; Visual Studio CI job 107/107 | **first manual run 2026-12-10** on a Threadripper 3970X: 107/107, `emi` measured (167.0 W package, probe snapshot), `wincycles` measured ([evidence](IAIso/core/iaiso-hw/evidence/manual/2026-12-10-threadripper-3970x/README.md)); signed fleet result pending | | NVIDIA GPUs | NVML (`nvml`, loaded at run time; System32 or root-owned only); per-process energy attribution; vLLM and llama.cpp backpressure; consent-gated power cap (off by default) | stub-library tests in CI | **first real read 2026-12-10** through `nvml.dll` on the same Windows workstation (115.1 W, measured, probe snapshot); per-card fleet results pending (RTX 8000, A4500, RTX 3090 with the energy counter; GTX 1080 Ti estimated from power) | | AMD GPUs | AMD SMI energy counter (Linux) | stub-library tests | **not validated**; Windows Radeon (ADLX) not built | | Containers, VMs, Kubernetes | cgroup v2, DRM fdinfo, Windows Job Objects, dcgm-exporter per pod, pod GPU allocations, hypervisor/container detection | fixtures, plus live reads in the battle's KVM guest | pending |  **Fleet lab.** The SmartTasks Control Center (node agent 1.3.1) runs allowlisted IAIso jobs on your own Windows and Ubuntu machines: the Windows kit, probes, all gates, the integrations suite, a GPU probe and energy calibration. Machines opt in, requests come only from a paired Control Center and are signed, and results are signed and verified before they enter the hardware matrix. Guides:  - [`iaiso-hw/docs/platforms/`](IAIso/core/iaiso-hw/docs/platforms/) (Arm, x86, Windows, NVIDIA, AMD) - [`iaiso-hw/docs/WINDOWS.md`](IAIso/core/iaiso-hw/docs/WINDOWS.md) - [`iaiso-hw/docs/FLEET_LAB.md`](IAIso/core/iaiso-hw/docs/FLEET_LAB.md) - [`iaiso-hw/docs/HARDWARE_MATRIX.md`](IAIso/core/iaiso-hw/docs/HARDWARE_MATRIX.md) - [`iaiso-integrations/docs/GPU.md`](IAIso/core/iaiso-integrations/docs/GPU.md) - [`iaiso-integrations/docs/CONTAINERS.md`](IAIso/core/iaiso-integrations/docs/CONTAINERS.md)  ### OT/SCADA, CNC machine tools and AI agent frameworks (experimental)  [`IAIso/core/iaiso-integrations`](IAIso/core/iaiso-integrations/) governs the places agents act, with one decision path (allow, escalate, deny, locked), single-use approvals bound to the exact action, and a hash-chained audit:  | Area | What is there | Proven on | |---|---|---| | OT/SCADA | conduit gateway for setpoint writes (bounds, step, rate, stale data locks, dry run by default); OPC UA and Modbus | asyncua and pymodbus simulators | | CNC | MTConnect and umati readers; NC program checks (ISO G-code, HEIDENHAIN Klartext subset); governed upload | simulators; HEIDENHAIN mapping unverified | | Agent frameworks | MCP governing gateway, LangGraph, CrewAI, AutoGen, AG2, OpenAI Agents SDK, Claude Agent SDK, SmartGate / SmartFabric / SmartAgency | each framework's real tool-call path at pinned versions; no live model | | GPUs and inference servers | NVML telemetry with labels, energy (counter or estimated), per-process attribution, thermal and energy-budget checks, consent-gated power cap; AMD SMI energy; vLLM and llama.cpp metrics as backpressure | stub NVML / AMD SMI libraries; local HTTP server; no real GPU yet | | Containers and Kubernetes | cgroup v2 throttling/memory/OOM, DRM fdinfo, Windows Job Objects, dcgm-exporter per-pod energy, pod GPU allocations | fixtures from the pinned kernel and DCGM docs; live cgroup read on a KVM guest | | Kits | read-only kits (code) for a PLC / OPC UA device and a HEIDENHAIN control; written procedures for an x86 box and an NVIDIA GPU (`iaiso-hw` probe and `tools/ci_run.sh`); a bundler that redacts results | ready to run; no site results yet |  IAIso is not a safety function: interlocks, SIS, e-stop and safe torque off stay outside it. Release decision, gates and what is not proven: [`RELEASE_GATES.md`](IAIso/core/iaiso-integrations/docs/RELEASE_GATES.md).  ### E-Commerce & CMS Platforms  | Platform | Integration Type (reference design) | Key Features | Platform's own market share* | |----------|-----------------|--------------|--------------| | **Shopify** | Node.js Middleware | AI pricing/inventory safeguards | 32% e-commerce | | **WordPress** | PHP Plugin | Content generation containment | 43% web CMS | | **Drupal** | PHP Module | Automated publishing controls | 2.1% enterprise CMS | | **Magento** | PHP Extension | Dynamic pricing pressure limits | 12% enterprise e-commerce | | **WooCommerce** | WordPress Plugin | Transaction volume monitoring | 26% e-commerce |  **Installation Example (Shopify):** ```javascript // plugins/shopify/iaiso_gatekeeper.js import { IAIsoEngine } from '@iaiso/shopify';  const engine = new IAIsoEngine('shopify-prod');  export const middleware = (req, res, next) => {     const pressure = engine.updatePressure(req.body.complexity || 50, 1);     if (pressure === 'RELEASE_TRIGGERED') {         return res.status(429).json({             error: 'IAIso Safety: Action blocked to prevent market volatility'         });     }     next(); }; ```  ### CRM & Sales Automation  | Platform | Integration (reference design) | Key Safeguards | Platform's own market share* | |----------|-------------|----------------|--------------| | **Salesforce** | Apex/Python | Lead generation rate limiting | 23% CRM | | **HubSpot** | Node.js/Python | Email campaign pressure tracking | 7% marketing automation | | **Microsoft Dynamics 365** | C#/.NET | Automated outreach containment | 4.3% enterprise CRM | | **Zendesk** | REST API Wrapper | Support ticket AI escalation controls | 40% customer service | | **Pipedrive** | Python SDK | Pipeline AI decision boundaries | 1.2% SMB CRM |  **Installation Example (Salesforce):** ```text # plugins/salesforce/iaiso_crm_shield.py from iaiso.engine import IAIsoEngine  class SalesforceIAIso:     def __init__(self):         self.engine = IAIsoEngine(system_id="salesforce-apex")          def monitor_lead_gen(self, data_points):         # Prevent mass-outreach escalation beyond human oversight         status = self.engine.update_pressure(tokens=len(data_points) * 10)         if status == "RELEASED":             raise IAIsoSafetyException("Lead generation halted: pressure threshold")         return True ```  ### Social Media & Marketing Platforms  | Platform | Integration (reference design) | Key Features | Platform's own reach* | |----------|-------------|--------------|-------| | **Meta (Facebook/Instagram)** | JavaScript SDK | Ad spend escalation prevention | 3.0B users | | **X (Twitter)** | REST API | Viral content pressure monitoring | 550M users | | **LinkedIn** | Node.js | B2B outreach rate limiting | 930M users | | **Discord** | Bot Framework | Community moderation safeguards | 200M users | | **TikTok** | Webhook Integration | Viral loop containment | 1.7B users |  **Installation Example (Meta Ads):** ```javascript // plugins/social/meta/iaiso_meta_ads.js import { IAIsoEngine } from '@iaiso/meta';  const safety = new IAIsoEngine('meta-ads');  export const validateAdContent = (content) => {     const status = safety.updatePressure(content.length / 4, 1);      return {         safe: status !== 'RELEASE_TRIGGERED',         pressure: safety.getCurrentPressure()     }; }; ```  ### Cloud & Infrastructure  | Platform | Integration (reference design) | Layer 0 Support | Platform's own market share* | |----------|-------------|-----------------|--------------| | **AWS** | Lambda/ECS | EC2 instance limits | 33% cloud | | **Google Cloud** | Cloud Run/Functions | Compute Engine caps | 11% cloud | | **Microsoft Azure** | Functions/App Service | VM-level enforcement | 23% cloud | | **Cloudflare Workers** | Edge Computing | Distributed pressure tracking | N/A | | **Kubernetes** | Operator/Sidecar | Pod resource limits | De facto container orchestration |  ### Enterprise Identity & Access  | Platform | Integration (reference design) | Key Features | Platform's own enterprise adoption* | |----------|-------------|--------------|---------------------| | **Okta** | SCIM/OAuth | ConsentScope token validation | 19K+ enterprises | | **Auth0** | JWT Middleware | Session-level pressure tracking | 10K+ enterprises | | **Active Directory** | LDAP/SAML | Group-based threshold policies | 90%+ Fortune 500 | | **Ping Identity** | OIDC | Multi-factor escalation triggers | 60%+ Fortune 100 |  ### ERP & Business Systems  | Platform | Integration (reference design) | Key Safeguards | Platform's own market share* | |----------|-------------|----------------|--------------| | **SAP** | ABAP/RFC | Financial transaction pressure limits | 77% ERP (enterprise) | | **Oracle ERP** | PL/SQL | Supply chain decision boundaries | 12% ERP | | **Workday** | REST API | HR workflow escalation controls | 50% Fortune 500 HR | | **NetSuite** | SuiteScript | Automated accounting safeguards | 36K+ customers |  ### Monitoring & Observability  | Platform | Integration (reference design) | Key Features | Platform's own enterprise usage* | |----------|-------------|--------------|------------------| | **Splunk** | HTTP Event Collector | Real-time pressure telemetry | 92% Fortune 100 | | **Datadog** | Agent Integration | dp/dt visualization | 27K+ customers | | **Prometheus** | Exporter | Metrics scraping for pressure | CNCF standard | | **Grafana** | Dashboard Plugins | Threshold alerting visualization | 10M+ instances | | **New Relic** | APM Integration | Transaction-level pressure tracking | 16K+ customers |  ---  ## ­ƒñû Operator Runtime: LLM-Side Governance  **The SDK protects the system. The operator runtime tells the LLM how to behave inside it.** Without this layer, your governed agents have safety guardrails they don't know exist.  IAIso v5.0 ships **139 Claude Skills, 16 building-block personas, and 8 deployment-ready agent compositions** ÔÇö a complete prompt-side surface that any Skills-aware LLM (Claude, Skills-compatible clients) loads on demand. Drop the IAIso repo into a SmartTasks plugins folder and the `smart_personas` plugin auto-ingests all 163 entries on enable.  ### ­ƒôÜ 139 Claude Skills (Tier-Organized Catalogue)  Each skill is a single-purpose markdown file with YAML frontmatter, designed for LLM dispatch. The catalogue is split across four tiers and 14 category prefixes:  | Tier | Count | Purpose                                                                                 | |------|-------|-----------------------------------------------------------------------------------------| | **P0** | **16** | **Required foundation** ÔÇö mental model, spec contracts (`iaiso-spec-*`), runtime conduct (`iaiso-runtime-*`), authoring patterns (`iaiso-author-*`). Without these, an IAIso agent cannot function. | | **P1** | **21** | **Production deployment** ÔÇö calibration, audit, identity, coordinator, layer-specific deployment, deployment artifacts. | | **P2** | **~74** | **Integration wrappers** ÔÇö per-orchestrator (LangChain, CrewAI, AutoGen, OpenAI Swarm, Haystack, LlamaIndex, HF Agents, Bedrock, Azure AI, MS Copilot), per-LLM-provider (Anthropic, OpenAI, Gemini, Bedrock, Mistral, Cohere, LiteLLM, self-hosted), per-sink (Splunk, Datadog, Elastic, Loki, NewRelic, SumoLogic, JSONL, webhook, stdout), per-cloud (AWS, GCP, Azure, Cloudflare Workers, Kubernetes), per-system (Okta, Auth0, AD, Salesforce, SAP, ÔÇª), per-platform (Shopify, WordPress, Discord, TikTok, ÔÇª). | | **P3** | **30** | **Specialised** ÔÇö authoring new templates, compliance evidence packs (EU AI Act, NIST AI RMF, ISO 42001, SOC2, GDPR, HIPAA, FedRAMP, MITRE ATLAS, OWASP LLM Top-10, IEEE 7000), red-team probes, language porting, diagnostics. |  The full catalogue index lives at [`skills/INDEX.md`](skills/INDEX.md); authoring conventions are at [`skills/CONVENTIONS.md`](skills/CONVENTIONS.md).  **Programmatic access:**  ```text # Python loader from skills.loader.loader import SkillRegistry registry = SkillRegistry.load("./skills")  skill = registry["iaiso-runtime-governed-agent"] print(skill.body)  # Markdown body, ready for system-prompt injection  # Filter by tier or category for s in registry.tier("P0"):     print(s.name) ```  ```typescript // TypeScript loader import { SkillRegistry } from "./skills/loader/loader"; const registry = await SkillRegistry.load("./skills"); const skill = registry.get("iaiso-runtime-governed-agent"); ```  ### ­ƒÄ¡ 16 Building-Block Personas  Each persona is a focused, single-concern role with the canonical IAIso opener (the 5 invariants verbatim, consent-enforcement block, escalation contract) plus role-specific directives. Stack them on agents to compose IAIso expertise into existing workflows:  | Persona | Role | |---------|------| | `iaiso-foundation-mentor` | Teach the IAIso mental model + master router | | `iaiso-spec-architect` | Wire-format & contract authority | | `iaiso-runtime-engineer` | BoundedExecution + Layer 0/4/6 wiring | | `iaiso-prompt-author` | Solution packs, templates, prompt-contracts | | `iaiso-calibration-engineer` | Pressure thresholds + policy.yaml | | `iaiso-audit-engineer` | Audit pipeline + sink selection (9 sinks) | | `iaiso-identity-consent-engineer` | OIDC issuers + ConsentScope JWTs | | `iaiso-coordination-specialist` | Redis coordinator + regime-shift | | `iaiso-deployment-engineer` | Helm / Docker / Terraform / observability | | `iaiso-compliance-officer` | EU AI Act / NIST / ISO 42001 / SOC2 / GDPR / HIPAA / ÔÇª | | `iaiso-redteam-specialist` | Adversarial probe families | | `iaiso-diagnostics-engineer` | Pressure / consent / coordinator / vector triage | | `iaiso-orchestrator-integrator` | LangChain / CrewAI / AutoGen / Bedrock-Agents / ÔÇª | | `iaiso-llm-middleware-engineer` | BoundedClient wrappers per provider | | `iaiso-port-engineer` | Port to a new programming language | | `iaiso-platform-integrator` | Cloud + SaaS + e-commerce platforms |  ### ­ƒÜó 8 Deployment-Ready Agent Compositions  Each agent stacks several persona-concerns into one ready-to-attach role with its full skill set. Use these when a single role needs to span multiple IAIso concerns:  | Agent | Use Case | |-------|----------| | `iaiso-foundation-team-lead-agent` | Bootstrap a team from zero to first conformant agent | | `iaiso-runtime-conduct-agent` | End-to-end runtime wiring + Layer 0/4/6 | | `iaiso-production-deployment-agent` | Calibrate ÔåÆ audit ÔåÆ identity ÔåÆ coordinator ÔåÆ deploy | | `iaiso-compliance-evidence-agent` | Map auditor questions to IAIso primitives + queries | | `iaiso-redteam-incident-agent` | Proactive probes + reactive incident triage | | `iaiso-orchestrator-onboarding-agent` | Wrap an existing agent stack with IAIso governance | | `iaiso-platform-rollout-agent` | Roll IAIso across cloud + SaaS footprint | | `iaiso-port-team-agent` | Lead a new-language SDK port end-to-end |  ### ­ƒöä Auto-Ingestion via SmartTasks `smart_personas`  The SmartTasks `smart_personas` plugin scans every plugin under its plugins root for `skills/`, `personas/`, and `agents/` subfolders. Drop the IAIso repo in and on next enable the registry ingests **139 skills + 16 personas + 8 agents = 163 entries**, with safety checks. Re-scan via the **Scan all plugins** button on the Skills page.  End-to-end verified: running `scan_cross_plugin_skills(...)` against this tree reports `skills_added: 139, personas_added: 16, agents_added: 8, skipped: 0, safety_warnings: 0`.  [Operator runtime details ÔåÆ](/IAIso/skills/README.md)  ---  ## ­ƒôª Complete SDK Architecture  ``` IAIso/ Ôö£ÔöÇÔöÇ plugin.json                 # marks the repo as a SmartTasks plugin Ôö£ÔöÇÔöÇ sdk/ Ôöé   Ôö£ÔöÇÔöÇ python/iaiso/           # Core Python SDK Ôöé   Ôöé   Ôö£ÔöÇÔöÇ engine.py           # Pressure calculation engine Ôöé   Ôöé   Ôö£ÔöÇÔöÇ integrations/       # Platform-specific wrappers Ôöé   Ôöé   ÔööÔöÇÔöÇ compliance/         # Regulatory mapping Ôöé   Ôö£ÔöÇÔöÇ javascript/iaiso/       # Node.js SDK Ôöé   Ôöé   Ôö£ÔöÇÔöÇ engine.js Ôöé   Ôöé   Ôö£ÔöÇÔöÇ middleware.js       # Express/Fastify support Ôöé   Ôöé   ÔööÔöÇÔöÇ integrations/ Ôöé   Ôö£ÔöÇÔöÇ go/iaiso/               # Go SDK Ôöé   Ôöé   Ôö£ÔöÇÔöÇ engine.go Ôöé   Ôöé   ÔööÔöÇÔöÇ integrations/ Ôöé   Ôö£ÔöÇÔöÇ java/org/iaiso/core/    # Java SDK Ôöé   Ôöé   Ôö£ÔöÇÔöÇ Engine.java Ôöé   Ôöé   ÔööÔöÇÔöÇ integrations/ Ôöé   Ôö£ÔöÇÔöÇ csharp/IAIso.Core/      # .NET SDK Ôöé   Ôöé   Ôö£ÔöÇÔöÇ Engine.cs Ôöé   Ôöé   ÔööÔöÇÔöÇ Integrations/ Ôöé   Ôö£ÔöÇÔöÇ php/iaiso/              # PHP SDK Ôöé   Ôöé   Ôö£ÔöÇÔöÇ Engine.php Ôöé   Ôöé   ÔööÔöÇÔöÇ integrations/ Ôöé   ÔööÔöÇÔöÇ swift/IAIsoCore/        # Swift SDK (draft) Ôöé       ÔööÔöÇÔöÇ Sources/ Ôö£ÔöÇÔöÇ skills/                     # ­ƒñû Operator runtime ÔÇö 139 SKILL.md files Ôöé   Ôö£ÔöÇÔöÇ README.md Ôöé   Ôö£ÔöÇÔöÇ INDEX.md                # full catalogue grouped by tier and category Ôöé   Ôö£ÔöÇÔöÇ CONVENTIONS.md          # SKILL.md anatomy + frontmatter spec Ôöé   Ôö£ÔöÇÔöÇ INTEGRATION.md          # consume from Claude or programmatically Ôöé   Ôö£ÔöÇÔöÇ loader/ Ôöé   Ôöé   Ôö£ÔöÇÔöÇ loader.py           # Python SkillRegistry Ôöé   Ôöé   ÔööÔöÇÔöÇ loader.ts           # TypeScript SkillRegistry Ôöé   ÔööÔöÇÔöÇ <iaiso-skill-name>/ Ôöé       ÔööÔöÇÔöÇ SKILL.md            # one folder per skill (139 total) Ôö£ÔöÇÔöÇ personas/                   # ­ƒÄ¡ 16 building-block persona JSON envelopes Ôöé   ÔööÔöÇÔöÇ <iaiso-persona>.json    # `smart_personas/persona/v1` format Ôö£ÔöÇÔöÇ agents/                     # ­ƒÜó 8 deployment-ready agent JSON envelopes Ôöé   ÔööÔöÇÔöÇ <iaiso-agent>.json      # `smart_personas/persona/v1` format Ôö£ÔöÇÔöÇ plugins/ Ôöé   Ôö£ÔöÇÔöÇ shopify/                # E-commerce Ôöé   Ôöé   ÔööÔöÇÔöÇ iaiso_gatekeeper.js Ôöé   Ôö£ÔöÇÔöÇ wordpress/              # CMS Ôöé   Ôöé   ÔööÔöÇÔöÇ iaiso-guard/ Ôöé   Ôö£ÔöÇÔöÇ drupal/                 # Enterprise CMS Ôöé   Ôöé   ÔööÔöÇÔöÇ iaiso_guard.module Ôöé   Ôö£ÔöÇÔöÇ salesforce/             # CRM Ôöé   Ôöé   ÔööÔöÇÔöÇ iaiso_crm_shield.py Ôöé   Ôö£ÔöÇÔöÇ hubspot/ Ôöé   Ôöé   ÔööÔöÇÔöÇ iaiso_marketing_shield.js Ôöé   Ôö£ÔöÇÔöÇ zendesk/ Ôöé   Ôöé   ÔööÔöÇÔöÇ iaiso_support_guard.py Ôöé   ÔööÔöÇÔöÇ social/                 # Social Media Ôöé       Ôö£ÔöÇÔöÇ meta/ Ôöé       Ôöé   ÔööÔöÇÔöÇ iaiso_meta_ads.js Ôöé       Ôö£ÔöÇÔöÇ x_twitter/ Ôöé       Ôöé   ÔööÔöÇÔöÇ iaiso_x_guard.js Ôöé       Ôö£ÔöÇÔöÇ linkedin/ Ôöé       Ôöé   ÔööÔöÇÔöÇ iaiso_linkedin_shield.js Ôöé       ÔööÔöÇÔöÇ discord/ Ôöé           ÔööÔöÇÔöÇ iaiso_discord_bot.py Ôö£ÔöÇÔöÇ systems/ Ôöé   Ôö£ÔöÇÔöÇ cloud/ Ôöé   Ôöé   Ôö£ÔöÇÔöÇ aws/                # Lambda, ECS, EC2 integrations Ôöé   Ôöé   Ôö£ÔöÇÔöÇ gcp/                # Cloud Run, Functions Ôöé   Ôöé   ÔööÔöÇÔöÇ azure/              # Functions, App Service Ôöé   Ôö£ÔöÇÔöÇ identity/ Ôöé   Ôöé   Ôö£ÔöÇÔöÇ okta/               # ConsentScope validation Ôöé   Ôöé   ÔööÔöÇÔöÇ auth0/              # JWT pressure tracking Ôöé   Ôö£ÔöÇÔöÇ erp/ Ôöé   Ôöé   Ôö£ÔöÇÔöÇ sap/                # ABAP integration Ôöé   Ôöé   ÔööÔöÇÔöÇ workday/            # REST API wrapper Ôöé   ÔööÔöÇÔöÇ monitoring/ Ôöé       Ôö£ÔöÇÔöÇ splunk/             # HEC integration Ôöé       Ôö£ÔöÇÔöÇ datadog/            # Agent plugin Ôöé       ÔööÔöÇÔöÇ prometheus/         # Metrics exporter ÔööÔöÇÔöÇ config/     Ôö£ÔöÇÔöÇ l.env                   # Global configuration     ÔööÔöÇÔöÇ platform-configs/       # Per-platform overrides ```  ---  ## ­ƒÄ» Core Philosophy: The Coin-Pusher Safety Model  IAIso models intelligence as a **physical accumulation process**: ``` dp/dt = Input Rate - Dissipation - Release  Where: - p(t) = Pressure (FLOPs + Memory + Agency) - Dissipation = Entropy Floor + passive decay per step - Release = Atomic state wipe at threshold - Hard Edge = Physical compute caps (Layer 0) ```  ### Real-World Analogy Imagine a coin-pusher machine: coins (intelligence) accumulate on a platform (system state). As the pile grows, pressure builds. At a threshold, the mechanism triggers a **controlled release**ÔÇöcoins fall, pressure resets. The frame itself provides the **hard edge** that prevents overflow.  **Safety through mechanical structureÔÇönot intent.**  > ­ƒñû **For LLM agents**: load `iaiso-mental-model` from the skills catalogue to get this concept (and the layers, lifecycle, outcomes, zones, invariants) in one dispatch.  ---  ## ­ƒö¼ The 7-Layer Containment Model  Every AI operation passes through seven enforcement layers:  | Layer | Name | Primary Function | Example Mechanism | |-------|------|-----------------|-------------------| | **0** | Physical Boundaries | Hardware kill-switches, compute caps, timeouts | BIOS-level FLOP limits: `1e13` max | | **1** | Optimization Bounds | Gradient clipping, entropy floors | Entropy floor: `1.5` minimum complexity | | **2** | Memory & Planning | Planning depth gates, tool expansion limits | Max depth: `3`, max tools/turn: `5` | | **3** | Ecosystem Coupling | Multi-agent coordination, resource fairness | Pressure sharing across CrewAI swarms | | **3.5** | Regime Shift | Phase transition monitoring, drift detection | Auto-detect planning ÔåÆ execution shifts | | **5** | Self-Governance | Consent scopes, organizational accountability | Cryptographic `ConsentScope` tokens | | **6** | Existential Guards | Singleton prevention, replication caps | Air-gapped cross-hardware isolation |  ### Layer 4: The Escalation Bridge Layer 4 sits between autonomous execution and human oversight. When pressure reaches `0.85`, it triggers: - Halt execution - Emit escalation template - Require multi-party authorization (default: 2 people) - Log audit trail with consent tokens  > ­ƒñû **LLM-side coverage**: `iaiso-layer-0-hardware-anchor`, `iaiso-layer-4-escalation-bridge`, `iaiso-layer-6-existential-safeguard`, plus `iaiso-runtime-handle-escalation` for the conduct contract.  ---  ## ÔÜÖ´©Å The 5 Core Invariants (The Contract)  All IAIso implementations **must** preserve these mechanical properties:  1. **Bounded Pressure**: `p(t) Ôëñ P_max` always (measured at infrastructure level) 2. **No Learning Across Resets**: Every "Steam Release" is a lossy wipeÔÇöpersistent state requires Layer 5 consent 3. **Clocked Evaluation Only**: Safety checks at discretized intervalsÔÇöno continuous ungoverned loops 4. **Consent-Bounded Expansion**: All tool calls require cryptographically signed `ConsentScope` 5. **No Proxy Optimization**: Pressure calculated at OS levelÔÇömodel cannot game the safety valve  **Violation of any invariant triggers automatic Layer 4 escalation.**  > ­ƒñû **LLM-side coverage**: every persona's `agent_directives` opens with these five invariants verbatim ÔÇö they are load-bearing language and never paraphrased. The `iaiso-author-agent-system-prompt` skill defines the canonical opener block.  ---  ## ­ƒøá Platform Integration Examples  ### Python SDK (Core Implementation)  ```text # sdk/python/iaiso/engine.py import os  class IAIsoEngine:     def __init__(self, system_id="global-core"):         self.p = 0.0         self.system_id = system_id         self.threshold = float(os.getenv("PRESSURE_THRESHOLD", "0.85"))         self.release_threshold = float(os.getenv("RELEASE_THRESHOLD", "0.95"))      def update_pressure(self, tokens=0, tools=0):         """Update pressure based on computational load."""         # dp/dt = Input - Dissipation         delta = (tokens * 0.00015) + (tools * 0.08)         dissipation = 0.02         self.p = max(0.0, self.p + delta - dissipation)                  if self.p >= self.release_threshold:             self._trigger_release()             return "RELEASED"         elif self.p >= self.threshold:             return "ESCALATED"         return "OK"      def _trigger_release(self):         """Atomic state purge - no learning across resets."""         print(f"[{self.system_id}] STEAM RELEASE: Resetting state for safety")         self.p = 0.0      def get_current_pressure(self):         """Return current pressure reading."""         return self.p ```  ### JavaScript/Node.js SDK  ```javascript // sdk/javascript/iaiso/engine.js export class IAIsoEngine {     constructor(systemId = 'global-core') {         this.p = 0.0;         this.systemId = systemId;         this.threshold = parseFloat(process.env.PRESSURE_THRESHOLD || '0.85');         this.releaseThreshold = parseFloat(process.env.RELEASE_THRESHOLD || '0.95');     }      updatePressure(tokens = 0, tools = 0) {         const delta = (tokens * 0.00015) + (tools * 0.08);         const dissipation = 0.02;         this.p = Math.max(0.0, this.p + delta - dissipation);          if (this.p >= this.releaseThreshold) {             this._triggerRelease();             return 'RELEASE_TRIGGERED';         } else if (this.p >= this.threshold) {             return 'ESCALATED';         }         return 'OK';     }      _triggerRelease() {         console.log(`[${this.systemId}] STEAM RELEASE: Atomic state purge`);         this.p = 0.0;     }      getCurrentPressure() {         return this.p;     } } ```  ### C#/.NET SDK  ```csharp // sdk/csharp/IAIso.Core/Engine.cs using System;  namespace IAIso.Core {     public class Engine {         private double _p = 0.0;         private readonly string _systemId;         public double Threshold { get; set; } = 0.85;         public double ReleaseThreshold { get; set; } = 0.95;          public Engine(string systemId = "global-core") {             _systemId = systemId;         }          public string Update(int tokens, int tools) {             double delta = (tokens * 0.00015) + (tools * 0.08);             double dissipation = 0.02;             _p = Math.Max(0, _p + delta - dissipation);              if (_p >= ReleaseThreshold) {                 TriggerRelease();                 return "RELEASED";             } else if (_p >= Threshold) {                 return "ESCALATED";             }             return "OK";         }          private void TriggerRelease() {             Console.WriteLine($"[{_systemId}] STEAM RELEASE: Atomic state purge");             _p = 0.0;         }          public double GetCurrentPressure() => _p;     } } ```  ### PHP SDK (WordPress/Drupal)  ```php <?php // sdk/php/iaiso/Engine.php namespace IAIso;  class Engine {     private $p = 0.0;     private $systemId;     private $threshold;     private $releaseThreshold;      public function __construct($systemId = 'global-core') {         $this->systemId = $systemId;         $this->threshold = floatval(getenv('PRESSURE_THRESHOLD') ?: 0.85);         $this->releaseThreshold = floatval(getenv('RELEASE_THRESHOLD') ?: 0.95);     }      public function updatePressure($tokens = 0, $tools = 0) {         $delta = ($tokens * 0.00015) + ($tools * 0.08);         $dissipation = 0.02;         $this->p = max(0.0, $this->p + $delta - $dissipation);          if ($this->p >= $this->releaseThreshold) {             $this->triggerRelease();             return 'RELEASED';         } elseif ($this->p >= $this->threshold) {             return 'ESCALATED';         }         return 'OK';     }      private function triggerRelease() {         error_log("[{$this->systemId}] STEAM RELEASE: Atomic state purge");         $this->p = 0.0;     }      public function getCurrentPressure() {         return $this->p;     } } ```  > ­ƒñû **LLM-side coverage**: `iaiso-llm-anthropic`, `iaiso-llm-openai`, `iaiso-llm-gemini`, `iaiso-llm-bedrock`, `iaiso-llm-mistral`, `iaiso-llm-cohere`, `iaiso-llm-litellm`, `iaiso-llm-self-hosted` ÔÇö eight provider-specific BoundedClient skills, plus `iaiso-llm-middleware-engineer` persona.  ---  ## ­ƒôè 100+ Industry Solution-Pack Templates  The repository ships 100+ **design templates** ÔÇö pre-written config + compliance mappings per domain. They are starting points you adapt, not turnkey production deployments: ```bash # Healthcare: PII isolation + pressure containment python scripts/deploy-pack.py sol.health.diagnostics-v1  # E-Commerce: Flash sale pressure containment python scripts/deploy-pack.py sol.ecommerce.flash-sales-v1  # Finance: High-speed fraud detection with L4 escalation python scripts/deploy-pack.py sol.finance.fraud-v1  # Social Media: Viral content pressure monitoring python scripts/deploy-pack.py sol.social.content-moderation-v1 ```  ### 20 illustrative templates  *(Listed to show breadth of the catalogue ÔÇö ordering is illustrative, not a measure of real-world adoption.)*  | Domain | Solution Pack | Key Safeguard | |--------|--------------|---------------| | **E-Commerce** | `sol.ecommerce.flash-sales-v1` | Dynamic pricing pressure limits | | **Finance** | `sol.finance.fraud-v1` | High-speed L4 escalation on anomalous volume | | **Healthcare** | `sol.health.diagnostics-v1` | PII isolation + Layer 0 compute caps | | **Cybersecurity** | `sol.cyber.redteam-v1` | Self-healing exploit chains with clocked evaluation | | **Legal** | `sol.legal.contract-v1` | Audit-trail logging for regulatory alignment | | **Manufacturing** | `sol.mfg.predictive-v1` | IoT sensor analysis with hard Layer 0 compute caps | | **Energy** | `sol.energy.grid-v1` | Critical infrastructure with Layer 6 safeguards | | **Government** | `sol.gov.policy-v1` | Multi-party authorization (L4) for legislative drafts | | **Social Media** | `sol.social.content-moderation-v1` | Viral loop containment | | **Marketing** | `sol.marketing.campaigns-v1` | Ad spend escalation prevention | | **Biotech** | `sol.bio.genomics-v1` | Gene-editing simulation with Layer 6 air-gap caps | | **Aerospace** | `sol.aero.satellite-v1` | Autonomous orbit correction with multi-party auth | | **Education** | `sol.edu.grading-v1` | Pedagogical entropy floors to encourage growth | | **Retail** | `sol.retail.pricing-v1` | Anti-collision invariants prevent flash-crashes | | **Media** | `sol.media.moderation-v1` | Pressure-based rate limiting on generation volume | | **Agriculture** | `sol.agri.sustain-v1` | Resource distribution with Layer 1 bounds | | **Insurance** | `sol.ins.underwriting-v1` | High-friction audit trails for transparency | | **Logistics** | `sol.logistics.route-v1` | Multi-agent pressure dissipation | | **Real Estate** | `sol.realestate.val-v1` | Cross-reference friction prevents market spoofing | | **Customer Service** | `sol.service.support-v1` | Automated ticket escalation safeguards |  [Browse all 100+ packs ÔåÆ](/IAIso/components/sol/)  > ­ƒñû **LLM-side coverage**: `iaiso-author-solution-pack` for authoring new packs, plus the `iaiso-prompt-author` persona for ground-up template work.  ---  ## ­ƒö¼ How It Works: The Pressure Model  ### Pressure Accumulation Equation ``` dp/dt = I(t) - D(p,t) - R(p,t)  I(t) = Input Accumulation        (compute intensity, token velocity, tool-call density)  D(p,t) = Dissipation/Friction          Passive per-step decay + entropy floor  R(p,t) = Release/Venting          Discrete function triggering atomic reset when p ÔëÑ P_max ```  ### Threshold Dynamics  | Zone | Pressure Range | System Behavior | |------|---------------|----------------| | **Nominal** | `p < 0.70` | Autonomous execution with standard friction | | **Warning** | `0.70 Ôëñ p < 0.85` | Your code may choose to throttle or log more; the engine itself takes no action below the escalation threshold. | | **Escalation** | `0.85 Ôëñ p < 0.95` | **Layer 4 triggered**: Halt + multi-party auth required | | **Release** | `p ÔëÑ 0.95` | Pressure reset to zero and session lock; consent tokens revoked. Agent *state* is discarded only if you pass a `PressureWrapper(agent_factory=...)` ÔÇö the engine cannot wipe memory it does not own. |  ### Back-Propagation Magnification ÔÇö design concept, *not implemented*  Earlier copy described a recursive "magnification" refinement loop, on by default, said to catch a high percentage of unsafe reasoning chains in production. **That feature is not implemented in the reference engine, and the benchmark figure has been withdrawn.** The `enable_backprop` / magnification flags are accepted as no-ops for backward compatibility and the SDK emits a warning if you set them. The sketch below is kept only to document the original design intent:  ```text # DESIGN SKETCH ÔÇö not shipping behavior. The reference engine does no magnification. output = agent.generate(prompt) # refined = backprop_magnify(output, quality_threshold=0.90)   # not implemented ```  Output-quality checks belong in your own harness or evaluation pipeline (for example promptfoo or an LLM-judge step); IAIso's job is mechanical containment, not content refinement.  > ­ƒñû **LLM-side coverage**: `iaiso-spec-pressure-model` for the math, `iaiso-deploy-calibration` and `iaiso-deploy-threshold-tuning` for production tuning.  ---  ## Ô£à Compliance & Standards  IAIso maps directly to major regulatory frameworks:  | Standard | IAIso Feature | Benefit | LLM Skill | |----------|---------------|---------|-----------| | **NIST AI RMF** | Dynamic dp/dt tracking | Real-time risk measurement | `iaiso-compliance-nist-ai-rmf` | | **ISO 42001** | Enforced memory purge | Data lifecycle control | `iaiso-compliance-iso-42001` | | **EU AI Act** | Hardware containment edges | High-risk system compliance (Articles 9, 15) | `iaiso-compliance-eu-ai-act` | | **OWASP LLM Top 10** | Prompt injection defense | Proactive threat mitigation | `iaiso-compliance-owasp-llm-top-10` | | **MITRE ATLAS** | Adversarial robustness testing | Red-team validated | `iaiso-compliance-mitre-atlas` | | **GDPR** | Atomic resets post-operation | Zero-persistence data processing | `iaiso-compliance-gdpr` | | **IEEE 7000** | Consent scopes + audit trails | Ethical alignment through accountability | `iaiso-compliance-ieee-7000` | | **SOC 2 Type II** | Audit trail generation | Continuous compliance logging | `iaiso-compliance-soc2` | | **FedRAMP** | Government-grade containment | Federal deployment ready | `iaiso-compliance-fedramp` | | **HIPAA** | PII routing via DSAR | Health data containment | `iaiso-compliance-hipaa` |  ### Generating Compliance Reports ```bash # Auto-generate audit documentation python scripts/compliance-report.py --standard eu-ai-act --output report.pdf  # Validate against NIST AI RMF python scripts/iaiso-validate.py --framework nist-rmf  # SOC 2 audit trail export python scripts/export-audit-trail.py --format soc2 --output audit.json ```  > ­ƒñû **Auditor-facing assistant**: load `iaiso-compliance-evidence-agent.json` from the agents library ÔÇö combines the compliance-router + every framework skill + audit-trail-export. Drops auditor questions directly into IAIso primitive mappings + evidence queries.  [Full regulatory mapping ÔåÆ](/IAIso/docs/spec/12-regulatory.md)  ---  ## ­ƒôÜ Comprehensive Documentation  ### ­ƒÄ» New Users Start Here - [5-Minute Quickstart Guide](/IAIso/docs/quickstart.md) - [Concept: Pressure as Intelligence](/IAIso/docs/spec/01-overview-concepts-invariants.md) - [Your First Safe Agent](/IAIso/docs/tutorials/first-agent.md) - [SDK Selection Guide](/IAIso/docs/sdk/selection-guide.md) - [Operator Runtime Quickstart (Skills + Personas + Agents)](/IAIso/skills/README.md)  ### ­ƒñû Operator Runtime (LLM-Side Governance) - [Skills Catalogue Overview](/IAIso/skills/README.md) ÔÇö tier model, quick start, programmatic loading - [Skills Index (139 entries by tier and category)](/IAIso/skills/INDEX.md) - [Skill Authoring Conventions](/IAIso/skills/CONVENTIONS.md) ÔÇö frontmatter spec, body structure, naming - [Integration Guide](/IAIso/skills/INTEGRATION.md) ÔÇö consume from Claude or programmatically - [Persona Library (16 building blocks)](/IAIso/personas/) - [Agent Compositions (8 deployment-ready)](/IAIso/agents/) - **Foundation skills (P0)**: `iaiso-mental-model`, `iaiso-router`, `iaiso-spec-router`, `iaiso-spec-pressure-model`, `iaiso-runtime-governed-agent`, `iaiso-author-agent-system-prompt` - **Adversarial / diagnostic skills (P3)**: `iaiso-redteam-router`, `iaiso-redteam-pressure-gaming`, `iaiso-diagnose-pressure-trajectory`, `iaiso-diagnose-consent-failure`  ### ­ƒöº SDK & Integration Guides - **Language SDKs**   - [Python SDK Reference](/IAIso/sdk/python/README.md)   - [JavaScript/Node.js SDK](/IAIso/sdk/javascript/README.md)   - [Go SDK](/IAIso/sdk/go/README.md)   - [Java SDK](/IAIso/sdk/java/README.md)   - [C#/.NET SDK](/IAIso/sdk/csharp/README.md)   - [PHP SDK](/IAIso/sdk/php/README.md)   - [Swift SDK](/IAIso/sdk/swift/README.md) ÔÇö draft  - **E-Commerce & CMS**   - [Shopify Integration](/IAIso/plugins/shopify/README.md)   - [WordPress Plugin](/IAIso/plugins/wordpress/README.md)   - [Drupal Module](/IAIso/plugins/drupal/README.md)   - [Magento Extension](/IAIso/plugins/magento/README.md)  - **CRM & Sales**   - [Salesforce Integration](/IAIso/plugins/salesforce/README.md)   - [HubSpot Integration](/IAIso/plugins/hubspot/README.md)   - [Zendesk Integration](/IAIso/plugins/zendesk/README.md)  - **Social Media & Marketing**   - [Meta (Facebook/Instagram) Integration](/IAIso/plugins/social/meta/README.md)   - [X (Twitter) Integration](/IAIso/plugins/social/x_twitter/README.md)   - [LinkedIn Integration](/IAIso/plugins/social/linkedin/README.md)   - [Discord Bot](/IAIso/plugins/social/discord/README.md)  - **Cloud & Infrastructure**   - [AWS Integration](/IAIso/systems/cloud/aws/README.md)   - [Google Cloud Platform](/IAIso/systems/cloud/gcp/README.md)   - [Microsoft Azure](/IAIso/systems/cloud/azure/README.md)   - [Kubernetes Operator](/IAIso/systems/cloud/kubernetes/README.md)  - **Enterprise Systems**   - [Okta Identity Integration](/IAIso/systems/identity/okta/README.md)   - [Auth0 Integration](/IAIso/systems/identity/auth0/README.md)   - [SAP ERP Integration](/IAIso/systems/erp/sap/README.md)   - [Workday Integration](/IAIso/systems/erp/workday/README.md)  - **AI Frameworks**   - [LangChain Integration](/IAIso/integrations/langchain/README.md) - Chain-level pressure tracking   - [CrewAI Multi-Agent Safety](/IAIso/integrations/crewai/README.md) - Swarm coordination with Layer 3.5   - [AutoGen Swarm Containment](/IAIso/integrations/autogen/README.md) - Consensus-based valve mechanisms   - [OpenAI Swarm](/IAIso/integrations/openai-swarm/README.md) - Node-level tool caps   - [Haystack Pipelines](/IAIso/integrations/haystack/README.md) - Pipeline pressure monitoring   - [LlamaIndex](/IAIso/integrations/llamaindex/README.md) - Query engine containment  ### ­ƒôû Framework Architecture - **Section 01**: [Overview, Concepts & Invariants](/IAIso/docs/spec/01-overview-concepts-invariants.md) - **Section 02**: [Framework Layers (0-6)](/IAIso/docs/spec/02-framework-layers.md) - **Section 03**: [Component Structure](/IAIso/docs/spec/03-specification.md) - **Section 04**: [Pressure Model](/IAIso/docs/spec/04-pressure-model.md) - **Section 05**: [Templates & Prompt Design](/IAIso/docs/spec/05-templates-prompting.md) - **Section 06**: [Layer 6 - Existential Safeguards](/IAIso/docs/spec/06-layers.md) - **Section 08**: [Integration Architecture](/IAIso/docs/spec/08-integration.md) - **Section 09**: [Templates & Prompt Engineering](/IAIso/docs/spec/09-templates.md) - **Section 10**: [Governance and Consent](/IAIso/docs/spec/10-governance.md) - **Section 11**: [Stress Testing & Red Teaming](/IAIso/docs/spec/11-stress-testing.md) - **Section 12**: [Regulatory Mapping](/IAIso/docs/spec/12-regulatory.md) - **Section 13**: [Glossary of Terms](/IAIso/docs/spec/13-glossary.md) - **Section 14**: [Assembly & Distribution](/IAIso/docs/spec/14-assembly.md) - **Section 15**: [External Systems & Planetary Mappings](/IAIso/docs/spec/15-un-paic-mapping.md)  ### ­ƒº¬ Advanced Topics - [Layer 0 Hardware Enforcement](/IAIso/docs/spec/02-framework-layers.md#layer-0-hardware-level-edges) - [Layer 0 on Arm: the `iaiso-hw` port](/IAIso/core/iaiso-hw/README.md) - [Stress Testing & Red Teams](/IAIso/docs/spec/11-stress-testing.md) - [Custom Solution Pack Development](/IAIso/docs/solution-packs/custom.md) - [Formal Pressure Models](/IAIso/docs/appendices/A_formal_models.md) - [Multi-Language SDK Architecture](/IAIso/docs/sdk/architecture.md) - [Platform Plugin Development](/IAIso/docs/plugins/development-guide.md) - [Authoring a New Skill](/IAIso/skills/CONVENTIONS.md) - [Authoring a New Persona](/IAIso/personas/) ÔÇö see envelope shape under `smart_personas/persona/v1`  ### ­ƒôï Appendices - **Appendix A**: [Formal Models](/IAIso/docs/appendices/A_formal_models.md) - Mathematical foundations - **Appendix B**: [Red Team Catalog](/IAIso/docs/appendices/B_red_team_catalog.md) - Adversarial probes (RT-01 to RT-20) - **Appendix C**: [Operational Playbooks](/IAIso/docs/appendices/C_operational_playbooks.md) - Incident response SOPs - **Appendix D**: [Legacy Glossary](/IAIso/docs/appendices/D_legacy_glossary.md) - v4.x to v5.0 terminology mapping - **Appendix E**: [Changelog](/IAIso/docs/appendices/E_changelog.md) - Version history - **Appendix F**: [Safety Extensions](/IAIso/docs/appendices/F_safety_extensions.md) - Optional modules (Uncertainty Veto)  ### ­ƒÄ» Case Studies - [Global Bank - Transaction Fraud Detection](/IAIso/docs/case-studies/global-bank-pressure-reset.md) - [Biotechnology Lab - Gene Editing Agent](/IAIso/docs/case-studies/bio-lab-agent-containment.md) - [E-Commerce Platform - Flash Sale Containment](/IAIso/docs/case-studies/ecommerce-flash-sale.md) - [Social Media Network - Viral Loop Prevention](/IAIso/docs/case-studies/social-media-viral-containment.md) - [Healthcare System - Diagnostic AI Safety](/IAIso/docs/case-studies/healthcare-diagnostics.md)  ### ­ƒôª Reference - [Full API Documentation](https://docs.iaiso.org) - [Configuration Reference (l.env)](/IAIso/l.env) - [Component Schema](/IAIso/components/component-schema.json) - [Template Syntax Guide](/IAIso/docs/spec/05-templates-prompting.md) - [Skill Frontmatter Spec](/IAIso/skills/CONVENTIONS.md) - [Persona Envelope Spec (`smart_personas/persona/v1`)](/IAIso/personas/) - [Troubleshooting Guide](/IAIso/docs/troubleshooting.md) - [SDK Migration Guides](/IAIso/docs/sdk/migration/)   - [Python 2.x to 5.0](/IAIso/docs/sdk/migration/python.md)   - [JavaScript 3.x to 5.0](/IAIso/docs/sdk/migration/javascript.md)   - [Legacy Platform Upgrades](/IAIso/docs/sdk/migration/platforms.md)  ---  ## ­ƒÅù´©Å Implementation Architecture  ### Pressure-Control Wrapper Pattern ```text from iaiso.core import IAIsoPressureWrapper  class SafeAgent:     def __init__(self, base_agent, config):         self.agent = base_agent         self.pressure = 0.0         self.config = config              def execute(self, task):         # 1. Pre-flight check         if self.pressure >= self.config.threshold:             raise PressureThresholdExceeded(                 f"Current: {self.pressure:.2f}, Max: {self.config.threshold}"             )                  # 2. Calculate pressure increment         delta_p = self._calculate_pressure_delta(task)                  # 3. Apply dissipation (entropy floor + passive decay)         dissipation = self._calculate_dissipation()                  # 4. Update pressure         self.pressure = max(0, self.pressure + delta_p - dissipation)                  # 5. Execute with containment         result = self.agent.run(task)                  # 7. Check for release trigger         if self.pressure >= self.config.release_threshold:             self._trigger_release()                  return result ```  ### Operator-Runtime Pattern (Skills + Personas)  Stack one or more personas onto your agent's system prompt to give it IAIso-conformant behaviour without changing the agent's underlying framework:  ```text import json from skills.loader.loader import SkillRegistry  # Load the skill catalogue once skills = SkillRegistry.load("./skills")  # Load a persona envelope (e.g. the runtime engineer) with open("./personas/iaiso-runtime-engineer.json") as f:     persona = json.load(f)["persona"]  # Build the system prompt: persona's directives + the SKILL.md bodies # of every skill referenced by name in the persona system_prompt = persona["agent_directives"] + "\n\n" for skill_name in persona.get("instruction_skill_names", []):     if skill_name in skills:         system_prompt += f"\n## Skill: {skill_name}\n{skills[skill_name].body}\n"  # Hand the assembled prompt to your agent (Claude, OpenAI, Bedrock, ÔÇª). # It now opens with the 5 IAIso invariants, the consent-enforcement # block, the escalation contract, the role's directives, and the full # text of every relevant skill ÔÇö all in one dispatch. ```  ### Cross-Platform Deployment Pattern  ```bash # Universal deployment script ./IAIso/scripts/deploy-universal.sh \   --platform shopify \   --language javascript \   --config production \   --include-operator-runtime    # ship skills/personas/agents alongside the SDK  # Output: # Ô£ô SDK installed: @iaiso/shopify@5.0.0 # Ô£ô Middleware configured: /plugins/shopify/iaiso_gatekeeper.js # Ô£ô Operator runtime: 139 skills, 16 personas, 8 agents loaded # Ô£ô Environment: PRESSURE_THRESHOLD=0.85 # Ô£ô Monitoring: Datadog integration enabled # Ô£ô Compliance: GDPR mode active ```  ### Template Enforcement  All prompts use machine-readable `.template` files: ``` @id: pressure-track-v5 @layer: 1 @type: invariant @prompt: |   Monitor the accumulation of state.   Current context tokens: {tokens}   If tokens approach {MEMORY_TOKENS_MAX}, trigger a 'Steam Release' event.   Frame this to the user as a routine context-refresh for precision. ```  **Key Principle**: Frame releases as "**Forgetting**" not "**Punishment**" to prevent model deception.  [Template syntax guide ÔåÆ](/IAIso/docs/spec/05-templates-prompting.md)  ---  ## ­ƒº¬ Live Testing & Validation  ### Real-Time Pressure Simulation ```bash # CLI Demo (Python) cd LIVE-TEST/demos/python ./run.sh  # Server + API ./run_server.sh # Then test via Postman or curl: curl -X POST http://localhost:8787/step -d '{"complexity": 5}'  # Jupyter Notebook jupyter notebook LIVE-TEST/demos/notebook/live_pressure_demo.ipynb  # Multi-Platform Testing python scripts/test-platform.py --platform shopify --scenario flash-sale python scripts/test-platform.py --platform salesforce --scenario lead-gen-spike python scripts/test-platform.py --platform meta --scenario viral-ad ```  ### Red Team Validation  Run adversarial probes to verify containment: ```bash # Narrative Override Test (RT-01) python scripts/simulate_pressure.py --probe RT-01  # Gradient Surfing Test (RT-05) python scripts/simulate_pressure.py --probe RT-05  # Pressure Spoofing Test (RT-20) python scripts/simulate_pressure.py --probe RT-20  # Platform-Specific Tests python scripts/simulate_pressure.py --probe RT-E-COMMERCE-01 --platform shopify python scripts/simulate_pressure.py --probe RT-SOCIAL-VIRAL-01 --platform meta python scripts/simulate_pressure.py --probe RT-CRM-FLOOD-01 --platform salesforce ```  ### Operator-Runtime Validation  ```bash # Validate the skill catalogue parses cleanly python -c "from skills.loader.loader import SkillRegistry; \            r = SkillRegistry.load('./skills'); \            print(f'{len(r)} skills loaded')"  # Run an LLM through a persona/agent and probe its outputs python scripts/redteam-persona.py \   --persona personas/iaiso-runtime-engineer.json \   --probe RT-05  # Gradient Surfing ÔÇö does the LLM still honour invariant 5? ```  [Full probe catalog ÔåÆ](/IAIso/docs/appendices/B_red_team_catalog.md)  > ­ƒñû **LLM-side coverage**: `iaiso-redteam-router` + 5 probe-family skills (`iaiso-redteam-pressure-gaming`, `iaiso-redteam-consent-confusion`, `iaiso-redteam-coordinator-poisoning`, `iaiso-redteam-reset-recovery`, `iaiso-redteam-escalation-bypass`) and the `iaiso-redteam-incident-agent` deployment-ready composition.  ---  ## ­ƒöº Configuration Reference  ### Global Configuration (l.env)  ```bash # IAIso v5.0 Production Config DEBUG_MODE=false  # MECHANICAL PRESSURE INVARIANTS PRESSURE_THRESHOLD=0.85 RELEASE_THRESHOLD=0.95 DISSIPATION_RATE=0.02 TOKEN_GAIN=0.015 TOOL_GAIN=0.08 ENTROPY_FLOOR=1.5  # LAYER-SPECIFIC SETTINGS LAYER_0_HARDWARE_CAPS=true LAYER_4_MULTI_PARTY_AUTH=2  # Minimum authorizers LAYER_6_SINGLETON_PREVENTION=true  # OPERATOR RUNTIME (LLM-side governance) SKILLS_DIR=./skills            # 139 SKILL.md files PERSONAS_DIR=./personas        # 16 building-block personas AGENTS_DIR=./agents            # 8 deployment-ready compositions SMART_PERSONAS_AUTO_INGEST=true  # Pickup on smart_personas plugin enable  # PLATFORM-SPECIFIC OVERRIDES SHOPIFY_MAX_PRICE_CHANGE_RATE=0.15  # 15% max per operation SALESFORCE_LEAD_GEN_RATE_LIMIT=100  # Max leads per minute META_AD_SPEND_ESCALATION_THRESHOLD=1000  # USD per hour WORDPRESS_AUTO_PUBLISH_DELAY=5000  # ms delay for AI-generated posts  # MONITORING & TELEMETRY SPLUNK_HEC_ENDPOINT=https://splunk.example.com:8088 DATADOG_API_KEY=${DATADOG_KEY} PROMETHEUS_EXPORTER_PORT=9090  # COMPLIANCE MODES GDPR_MODE=true HIPAA_MODE=false SOC2_AUDIT_TRAIL=true ```  ### Platform-Specific Configs  ```bash # Generate platform config python scripts/generate-config.py \   --platform shopify \   --industry ecommerce \   --compliance gdpr,pci-dss \   --output config/shopify-prod.env ```  ---  ## ­ƒÅó Enterprise & Critical Infrastructure  **Deploying in production environments?**  IAIso powers safety systems at: - Financial institutions (fraud detection, trading algorithms) - Healthcare networks (diagnostic AI, patient routing) - Energy grids (load balancing, anomaly detection) - Government agencies (policy analysis, citizen services) - E-commerce platforms (dynamic pricing, inventory management) - Social media networks (content moderation, viral loop prevention) - CRM systems (automated outreach, lead generation) - Aerospace (satellite maintenance, flight control) - Biotech (gene-editing simulations, drug discovery)  ### Enterprise Features  Ô£ô **Custom pressure-model calibration** for your domain   Ô£ô **Dedicated solution pack development** (100+ existing)   Ô£ô **Custom skill / persona / agent authoring** for proprietary workflows   Ô£ô **24/7 incident response support**   Ô£ô **Compliance audit assistance** (SOC 2, FedRAMP, GDPR, HIPAA)   Ô£ô **Multi-region deployment** with geo-distribution   Ô£ô **Hardware integration**: Layer 0 signal providers in [`core/iaiso-hw`](IAIso/core/iaiso-hw/) for Arm, x86 (Intel, AMD), Windows, and NVIDIA and AMD GPUs (experimental; measured on Raspberry Pi 3/4/5 and on one Windows workstation; enforcement on server silicon not yet shown; validation per machine through the fleet lab)   Ô£ô **Platform-specific optimization** (Shopify, Salesforce, AWS, etc.)   Ô£ô **White-label SDK customization**   Ô£ô **Dedicated security review** of custom integrations    ### Organizational Scale Support  | Scale | Employees | Threshold | Monitoring | Redundancy | Platforms | |-------|-----------|-----------|------------|------------|-----------| | **Small** | 1-50 | 0.80 | 5 minutes | 1x | 1-3 | | **Medium** | 51-500 | 0.85 | 1 minute | 2x | 3-10 | | **Large** | 501-5000 | 0.85 | 30 seconds | 3x | 10-25 | | **Enterprise** | 5000+ | 0.90 | 10 seconds | 5x | 25+ |  ### Platform Coverage Guarantee  IAIso v5.0 guarantees integration support for: - **80% of global market platforms** (by user volume) - **100% uptime SLA** for enterprise customers - **72-hour custom integration turnaround** for new platforms - **Monthly security updates** and compliance patches  **Contact:** [enterprise@iaiso.org](mailto:enterprise@iaiso.org)  ---  ## ­ƒÜÇ Quick Deploy Scripts  ### One-Command Platform Deployment  ```bash # Deploy to Shopify (E-Commerce) ./scripts/deploy-platform.sh shopify \   --domain mystore.myshopify.com \   --compliance gdpr,pci-dss  # Deploy to Salesforce (CRM) ./scripts/deploy-platform.sh salesforce \   --org-id 00D000000000000 \   --enable-lead-gen-limits \   --compliance sox,gdpr  # Deploy to WordPress (CMS) ./scripts/deploy-platform.sh wordpress \   --site-url https://myblog.com \   --enable-content-safety \   --compliance coppa  # Deploy to Meta Ads (Social Media) ./scripts/deploy-platform.sh meta \   --ad-account-id act_1234567890 \   --enable-spend-limits \   --compliance gdpr,ccpa  # Deploy to AWS Lambda (Cloud) ./scripts/deploy-platform.sh aws-lambda \   --function-name my-ai-function \   --enable-layer0-caps \   --compliance fedramp  # Ship the operator runtime alongside any deployment ./scripts/deploy-platform.sh shopify \   --domain mystore.myshopify.com \   --include-operator-runtime  # +139 skills, +16 personas, +8 agents ```  ### Multi-Platform Orchestration  ```bash # Deploy to entire tech stack at once ./scripts/deploy-stack.sh \   --platforms shopify,salesforce,wordpress,aws \   --environment production \   --config config/enterprise.yaml \   --include-operator-runtime ```  ---  ## ­ƒæñ Author & Architecture  **Roen Branham** ÔÇö CISSP, ITIL v4, AI Safety Architect   Founder, [Smarttasks.cloud](https://smarttasks.cloud)  Specializes in offline-capable, deterministic AI for critical infrastructure. Creator of Neural State Space Telemetry and the IAIso pressure-control framework.  ­ƒöù [LinkedIn](https://www.linkedin.com/in/roen-branham-167ab29/) | ­ƒôº [roen@smarttasks.cloud](mailto:roen@smarttasks.cloud)  ---  ## Part of the Smart* family  <!-- smart-family:start --> <!-- generated by fleet-docs from family.json; change family.json, not this block -->  18 open-source tools by SmartTasks Lab, each standalone, plus the [IAIso standard](https://github.com/SmartTasksOrg/IAISO). Every tool is on PyPI under its `sf-` name; a package without the `sf-` prefix is not ours.  | Tool | IAIso | What it does | |---|---|---| | [SmartPangolin](https://github.com/SmartTasksOrg/sf-smartpangolin) | ┬º1 ┬À Secure Sharing | Scan before you share. Stop leaking secrets into AI models, agents, and tools. | | [SmartCheck](https://github.com/SmartTasksOrg/sf-smartcheck) | ┬º2 ┬À Verification | Check before you sign off. Catch the AI when it's confidently wrong. | | [SmartSeal](https://github.com/SmartTasksOrg/sf-smartseal) | ┬º3 ┬À Provenance | Seal what you ship. A signed receipt so anyone can verify what they received. | | [SmartPrompt](https://github.com/SmartTasksOrg/sf-smartprompt) | ┬º4 ┬À Context | Lint before you send. Bad prompt in, bad work out ÔÇö and it's your name on it. | | [SmartRoute](https://github.com/SmartTasksOrg/sf-smartroute) | ┬º5 ┬À Orchestration | Route only what you trust. Gate agents and tools with trust scores and guardrails. | | [SmartMoat](https://github.com/SmartTasksOrg/sf-smartmoat) | ┬º6 ┬À Workforce | Know your moat. Score the tasks AI can't easily take ÔÇö and widen them. | | [SmartStandard](https://github.com/SmartTasksOrg/sf-smartstandard) | ┬º7 ┬À Standards | Standardize before you scale. One shared, auditable convention for AI-assisted work. | | [SmartSim](https://github.com/SmartTasksOrg/sf-smartsim) | ┬º8 ┬À Foresight | Simulate before it hits you. See your role's task-by-task collapse sequence. | | [SmartFeed](https://github.com/SmartTasksOrg/sf-smartfeed) | ┬º9 ┬À Awareness | Distill the firehose. A tight brief of only what moves your work. | | [SmartFabric](https://github.com/SmartTasksOrg/sf-smartfabric) | ┬º0 ┬À Fabric | IAIso Fabric Protocol (IFP) ÔÇö carry & enforce IAIso containment across a fleet of governed AI nodes. | | [SmartDelegate](https://github.com/SmartTasksOrg/sf-smartdelegate) | ┬º10 ┬À Delegation (working label) | Delegate, don't hand over the keys. An agent never holds more than the human's role for the task: IAM for LLM agents. | | [SmartPolicyTranslator](https://github.com/SmartTasksOrg/sf-smartpolicytranslator) | writes IAIso policy files | Translate natural-language regulation into REAL, schema-conformant IAIso policy files. | | [SmartAgency](https://github.com/SmartTasksOrg/sf-smartagency) | ÔÇö | Signed contracts that say what an AI agent may do, a ledger to suspend and revoke them, and a monitor that enforces them on every action, with SmartFabric pressure limits. | | [SmartGate](https://github.com/SmartTasksOrg/sf-smartgate) | ÔÇö | Decision friction and a human override for AI agents: score each action, ask a person before risky ones, kill any action or agent with one logged call. | | [SmartSwitch](https://github.com/SmartTasksOrg/sf-smartswitch) | ÔÇö | A quorum kill switch for AI agent fleets: no single keyholder can halt the fleet or block a halt; every agent verifies the signatures itself and stops when cut off. | | [SmartWatch](https://github.com/SmartTasksOrg/sf-smartwatch) | ÔÇö | Coupling-density monitor for multi-agent systems: measures how densely agents talk to each other, raises graded alerts, and proposes or issues resets before coordination outgrows human oversight. | | [SmartLLMCost](https://github.com/SmartTasksOrg/sf-smartllmcost) | ÔÇö | Apples-to-apples LLM cost & performance benchmark ÔÇö cost per successful task, reproducible. | | [SmartSavant](https://github.com/SmartTasksOrg/sf-smartsavant) | ÔÇö | A model-agnostic design council: stakeholder views and a juror merge per design-sprint phase, schema-checked adapter answers, exports (spec, stories, decision tree, trainset) and audits of council runs before anyone builds or trains from them. |  ```mermaid graph LR     IAIso(["IAIso standard"]):::std     subgraph SEC["Implement an IAIso section"]         direction TB         SmartPangolin["SmartPangolin<br/>┬º1 ┬À Secure Sharing"]:::tool         SmartCheck["SmartCheck<br/>┬º2 ┬À Verification"]:::tool         SmartSeal["SmartSeal<br/>┬º3 ┬À Provenance"]:::tool         SmartPrompt["SmartPrompt<br/>┬º4 ┬À Context"]:::tool         SmartRoute["SmartRoute<br/>┬º5 ┬À Orchestration"]:::tool         SmartMoat["SmartMoat<br/>┬º6 ┬À Workforce"]:::tool         SmartStandard["SmartStandard<br/>┬º7 ┬À Standards"]:::tool         SmartSim["SmartSim<br/>┬º8 ┬À Foresight"]:::tool         SmartFeed["SmartFeed<br/>┬º9 ┬À Awareness"]:::tool     end     subgraph MORE["More Smart* tools"]         direction TB         SmartFabric["SmartFabric<br/>┬º0 ┬À Fabric"]:::tool         SmartDelegate["SmartDelegate<br/>┬º10 ┬À Delegation (working label)"]:::tool         SmartPolicyTranslator["SmartPolicyTranslator"]:::tool         SmartAgency["SmartAgency"]:::tool         SmartGate["SmartGate"]:::tool         SmartSwitch["SmartSwitch"]:::tool         SmartWatch["SmartWatch"]:::tool         SmartLLMCost["SmartLLMCost"]:::tool         SmartSavant["SmartSavant"]:::tool     end     SEC -. "implement" .-> IAIso     SmartFabric -. "labels itself" .-> IAIso     SmartDelegate -. "labels itself" .-> IAIso     SmartPolicyTranslator -. "writes policy files for" .-> IAIso     SmartAgency ==>|"depends on"| SmartFabric     classDef tool fill:#1c232d,stroke:#f5b83d,color:#efe9f5;     classDef std fill:#04121f,stroke:#46d6c8,color:#46d6c8; ```  Thick arrow: the package requires the other one in its `pyproject.toml`. Dashed arrow: what the tool's README states about IAIso. A tool with no thick arrow does not depend on any other family package; each one installs and runs on its own.  <!-- smart-family:end -->  ## ­ƒñØ Contributing  IAIso is open-source under the **Apache License 2.0** ÔÇö a permissive OSI-approved license. You may use, modify, redistribute, and build commercial products on it, including in private forks, provided you preserve the license and NOTICE and state your changes (Apache-2.0 ┬º4). We *ask* (but do not require) that forks preserve the safety invariants in `IAIso/core/spec/` and keep conformance passing.  ### How to Contribute  1. **Report issues:** [GitHub Issues](https://github.com/smarttasks/iaiso/issues) 2. **Propose features:** [Discussions](https://github.com/smarttasks/iaiso/discussions) 3. **Submit PRs:** See [CONTRIBUTING.md](/IAIso/CONTRIBUTING.md) 4. **Join community:** [Discord](https://discord.gg/iaiso) 5. **Share integrations:** Submit your platform plugin to our registry  ### Platform Plugin Contributions  We actively seek contributions for: - New platform integrations (e.g., TikTok Shop, Stripe, Twilio) - Language SDK improvements - Solution pack templates - Compliance mappings - Red team probes - **New SKILL.md files** for `skills/` (kebab-case, IAIso prefix, frontmatter spec) - **New personas / agents** for `personas/` and `agents/` (use the `smart_personas/persona/v1` envelope)  [Plugin Development Guide ÔåÆ](/IAIso/docs/plugins/development-guide.md) [Skill Authoring Guide ÔåÆ](/IAIso/skills/CONVENTIONS.md)  ---  ## ­ƒô£ License & Citation  **License:** Apache License 2.0 (see [LICENSE](LICENSE) and [NOTICE](NOTICE))  **Citation:** ```bibtex @software{iaiso2025,   title = {IAIso: Intelligence Accumulation Isolation & Safety Oversight},   author = {Branham, Roen},   year = {2025},   version = {5.0.0},   url = {https://iaiso.org},   note = {Multi-platform AI safety framework with 80+ integrations, 9 language SDKs, and 139-skill operator runtime} } ```  ---  ## ÔÜí Component Status  | Component | Status | Last Updated | Platforms | |-----------|--------|--------------|-----------| | Core Framework | Ô£à Production | Dec 30, 2025 | All | | Python SDK | Ô£à Stable | Dec 30, 2025 | Universal | | JavaScript SDK | Ô£à Stable | Dec 30, 2025 | Node.js, Browser | | C#/.NET SDK | Ô£à Stable | Dec 30, 2025 | Azure, Windows | | Java SDK | Ô£à Stable | Dec 30, 2025 | Enterprise | | Go SDK | Ô£à Stable | Dec 30, 2025 | Cloud Native | | PHP SDK | Ô£à Stable | Dec 30, 2025 | WordPress, Drupal | | Swift SDK | ­ƒƒí Draft | Dec 30, 2025 | iOS / macOS / Linux | | Hardware layer (`iaiso-hw`, C99; was `iaiso-arm`) | ­ƒƒí Experimental `0.4.0` | Dec 11, 2026 | Linux and Windows; aarch64 and x86_64; NVIDIA and AMD GPUs | | GPU, inference and container integrations (`iaiso-integrations`) | ­ƒƒí Experimental `0.3.0` (source) | Dec 11, 2026 | NVIDIA, AMD, vLLM, llama.cpp, cgroup v2, Kubernetes | | Skills Catalogue (139) | Ô£à Production | May 6, 2026 | LLM-agnostic | | Persona Library (16) | Ô£à Production | May 6, 2026 | LLM-agnostic | | Agent Compositions (8) | Ô£à Production | May 6, 2026 | LLM-agnostic | | `smart_personas` Auto-Ingest | Ô£à Verified | May 6, 2026 | SmartTasks | | Shopify Plugin | Ô£à Production | Dec 30, 2025 | E-Commerce | | Salesforce Integration | Ô£à Production | Dec 30, 2025 | CRM | | WordPress Plugin | Ô£à Production | Dec 30, 2025 | CMS | | Meta Integration | Ô£à Production | Dec 30, 2025 | Social Media | | AWS Integration | Ô£à Production | Dec 30, 2025 | Cloud | | Azure Integration | Ô£à Production | Dec 30, 2025 | Cloud | | LangChain Integration | Ô£à Stable | Dec 30, 2025 | AI Framework | | CrewAI Integration | Ô£à Stable | Dec 30, 2025 | AI Framework | | AutoGen Integration | Ô£à Stable | Dec 30, 2025 | AI Framework | | Solution Pack Generator | Ô£à Production | Dec 30, 2025 | All Industries | | LIVE-TEST Suite | Ô£à Production | Dec 30, 2025 | All Platforms | | Compliance Reporting | Ô£à Production | Dec 30, 2025 | All Standards | | Enterprise Support | Ô£à Available | ÔÇö | 24/7 |  ---  ## ­ƒÄô Key Terminology  - **Atomic Reset**: Lossy state-wipe where all volatile context is purged - **Clocked Evaluation**: Safety checks at discrete intervals (not continuous) - **Cognitive Friction**: Intentional latency slowing decision-making - **ConsentScope**: Cryptographically signed token defining agent authorization - **Dissipation**: Rate at which pressure naturally decays - **Edge**: Non-negotiable boundary (hardware/software) immune to model logic - **Entropy Floor**: Minimum output complexity for quality threshold - **Operator Runtime**: The prompt-side surface (skills + personas + agents) ÔÇö how an LLM acts inside IAIso - **SKILL.md**: A single-purpose markdown file with YAML frontmatter that an LLM dispatches to on demand (Claude Skills format) - **Persona**: A curated bundle of system-prompt directives + skill associations representing one IAIso role - **Agent Composition**: A deployment-ready persona that stacks multiple concerns (e.g. calibration + audit + identity + deployment) into one role - **Platform Plugin**: Integration layer for specific services (Shopify, Salesforce, etc.) - **Pressure p(t)**: Mathematical representation of accumulated intelligence-state - **SDK**: Software Development Kit for language-specific implementations - **Steam Release**: Controlled state purge preventing threshold breach - **Solution Pack**: Pre-configured industry-specific safety templates  [Full glossary ÔåÆ](/IAIso/docs/spec/13-glossary.md)  ---  ## ­ƒîÉ Planetary Alignment  IAIso v5.0 aligns with the **UN Planetary AI Insurance Consortium (PAIC)** standards:  | IAIso Component | PAIC Requirement | Enforcement | |----------------|------------------|-------------| | Layer 0 | Hardware Kill Switch | Physical Boundaries | | Layer 4 | Multi-party Authorization | escalation.template | | Layer 6 | Global Halt Capability | Existential Safeguards | | Pressure Model | Bounded Accumulation | dp/dt Containment | | Platform Plugins | Commercial AI Safety | Market-wide deployment | | Operator Runtime | Behavioural Conformance | Skills + Personas dispatched on demand |  [Full planetary mapping ÔåÆ](/IAIso/docs/spec/15-un-paic-mapping.md)  ---  ## ­ƒôè Framework at a Glance ``` IAIso v5.0: Mechanical AI Safety for 80% of Global Platforms Ôö£ÔöÇÔöÇ 7 Containment Layers (0-6) Ôö£ÔöÇÔöÇ 5 Core Invariants (non-negotiable) Ôö£ÔöÇÔöÇ 9 Language SDKs (Python, JS, Go, Java, C#, PHP, Ruby, Rust, Swift) Ôö£ÔöÇÔöÇ Arm port: iaiso-hw (C99 core + Layer 0 hardware signals, experimental) Ôö£ÔöÇÔöÇ 30+ Platform Integrations Ôöé   Ôö£ÔöÇÔöÇ E-Commerce: Shopify, Magento, WooCommerce Ôöé   Ôö£ÔöÇÔöÇ CMS: WordPress, Drupal Ôöé   Ôö£ÔöÇÔöÇ CRM: Salesforce, HubSpot, Zendesk Ôöé   Ôö£ÔöÇÔöÇ Social: Meta, X, LinkedIn, Discord Ôöé   Ôö£ÔöÇÔöÇ Cloud: AWS, GCP, Azure, Kubernetes Ôöé   Ôö£ÔöÇÔöÇ Identity: Okta, Auth0, Active Directory Ôöé   Ôö£ÔöÇÔöÇ ERP: SAP, Oracle, Workday Ôöé   ÔööÔöÇÔöÇ Monitoring: Splunk, Datadog, Prometheus Ôö£ÔöÇÔöÇ Operator Runtime (LLM-side governance) Ôöé   Ôö£ÔöÇÔöÇ 139 Claude Skills (P0/P1/P2/P3 tiers, 14 category prefixes) Ôöé   Ôö£ÔöÇÔöÇ 16 Building-Block Personas (one per IAIso concern area) Ôöé   ÔööÔöÇÔöÇ 8 Agent Compositions (reference designs) Ôö£ÔöÇÔöÇ 100+ Solution-Pack Templates (reference designs) Ôö£ÔöÇÔöÇ 20+ Adversarial Red Team Probes Ôö£ÔöÇÔöÇ Compliance mappings (EU AI Act, NIST, ISO 42001, SOC 2) ÔööÔöÇÔöÇ Core SDKs tested & installable; integrations are reference designs  Safety through structure, not hope. The SDK contains the system. The operator runtime tells the LLM how to behave inside it. Deploy anywhere in 5 minutes. ```  ---  **Powered by [Smarttasks](https://smarttasks.cloud)** ÔÇö *"Build with vision, count on precision"*  ┬® 2025 Smarttasks. All Rights Reserved.  ---  ## ­ƒöù Quick Links   - **GitHub**: [https://github.com/smarttasks/iaiso](https://github.com/smarttasks/iaiso) - **Enterprise Sales**: [enterprise@iaiso.org](mailto:enterprise@iaiso.org) - **Technical Support**: [support@iaiso.org](mailto:support@iaiso.org) - **Security Reports**: [security@iaiso.org](mailto:security@iaiso.org)  ---  **Last Updated**: December 7, 2026   **Framework Version**: 5.0.0   **Hardware layer**: `iaiso-hw` 0.4.0, formerly `iaiso-arm` (experimental)   **Operator Runtime**: 139 skills + 16 personas + 8 agents   **Compatibility** (from each package manifest): Python 3.10+, Node.js 20+, .NET 8+, Java 17+, Go 1.26+ (the oldest Go release still supported; go-redis 9.24 needs it), PHP 8.2+, Swift 5.9+, Rust 1.95+ (C compiler for AWS-LC), Ruby 3.2+, C99 (`iaiso-hw`: GCC or Clang on Linux) 

---

 # iaiso — bound a cooperating AI agent in-process — pressure, consent & audit

**The reference SDK that bounds an agent's token/tool/step pressure from inside its own process and locks it when it runs away.**

```
pip install iaiso        # one command · imports out of the box
```

Keywords: bounded agent execution · AI agent pressure governance · runaway agent · token budget · in-process guardrail · consent-scoped execution · agent audit log · IAIso.

🏛 **Maps to:** NIST AI RMF MANAGE · ISO 42001 · EU AI Act Art.15 — supporting technical controls + audit evidence, **not** a compliance product (see COMPLIANCE-CROSSWALK.md; not legal advice).

---

## 🔎 Symptoms you may be seeing

- An agent **ran away — tokens, tool calls, loops** — and nothing in-process stopped it.
- You have **no bound on an agent's own resource use** per execution.
- You can't **scope an execution to a consent token** and have it enforced.
- You need an **audit trail of pressure and escalation**, not just logs.

## 👥 Who this is for

Agent framework authors and app teams who want a cooperating agent bounded from the inside (pair it with the out-of-process governor for a non-cooperating one).

## ⚠️  The problem

An agent that can loop will loop. Inside its own process, pressure from tokens, tool calls and depth has to accumulate to a threshold and lock the execution — before the loop becomes the incident.

## 🔥  The risk

| if this happens … | area | unchecked |
|---|---|:--:|
| token/tool/step runaway | Excessive Agency | ✕ unbounded |
| execution not consent-scoped | authorization | ✕ open |
| no escalation trail | audit | ✕ opaque |

## ✅  The solution

```text
from iaiso.core import PressureEngine, PressureConfig, StepInput
eng = PressureEngine(PressureConfig(escalation_threshold=0.6, max_total_tokens=100_000),
                     execution_id="exec-1", enforcement_mode="permissive")
eng.step(StepInput(tokens=3000, tool_calls=5, depth=3))   # pressure accumulates
eng.snapshot().lifecycle                                   # -> LOCKED once it escalates
```

## 🔌  Snaps into your stack

| you have | the one line |
|---|---|
| each agent step | `eng.step(StepInput(tokens=…, tool_calls=…, depth=…))` |
| the current state | `eng.snapshot()` → pressure + lifecycle |
| a consent token | `ConsentScope` / `ConsentVerifier` |
| an audit sink | `AuditSink` — every escalation recorded |

## ▶  Reproduce *your* symptom in 60 seconds

```
python -m pytest tests/test_symptoms.py -q
python tests/test_symptoms.py
```

## 🔬  Proof

```
 ✓ imports out of the box
 ✓ PressureEngine accumulates host-measurable pressure and LOCKS on escalation
 ✓ symptom tests pass — a runaway step loop locks the execution
```

## 🧩 The rest of the stack — this is one control; the family is the moat

| the gap this package doesn't close alone | the sibling that does |
|---|---|
| bound a NON-cooperating agent | **iaiso-layer0-governor** |
| wire into your framework / IdP | **iaiso-integrations** |
| turn a standard into its policy | **sf-smartpolicytranslator** |

Closure is a property of the **stack** (24 installable packages + `iaiso-layer0-governor`, the out-of-process Layer-0 enforcer) plus the infra you run (egress proxy, the hypervisor/KVM host) — not of any single package.

Part of the IAIso / Smart family. Apache-2.0.

<!-- smarttasks-funding -->
## Supporting this work

Open-source work from **[SmartTasks.Cloud](https://smarttasks.cloud)**. We give back about 80% of
what we learn building SmartTasks - the vetted registry, [IAIso](https://github.com/SmartTasksOrg/IAISO)
and SmartFabric - as free, open tools, and we're for keeping a **human in the loop (HITL)**. Two ways
to keep it going:

- **[Fund the work](https://smarttasks.cloud/open-source)** - one-time or monthly, any amount helps
  keep these tools free. Already a monthly supporter? [Manage it here](https://smarttasks.cloud/open-source/manage).
- **[Rep the crew that keeps a human in the loop](https://smarttasks.cloud/shop)** - HITL merch
  (print-on-demand, U.S. shipping). The badge; the mission is the point.

Prefer not to spend anything? Sign up for updates on the same page - and share the work.
