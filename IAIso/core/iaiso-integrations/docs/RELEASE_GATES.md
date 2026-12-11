# iaiso-integrations 0.1.0 and 0.2.0: release gates

**Release decision (battle 4, round 7): ship the Pressure Gauge adapters (`gauge/`) as experimental, source only.** Gates GAUGE1-GAUGE4 below pass on public sample data, kernel ABI formats and fake device trees; none has read a real Broadcom switch, NIC, RAID controller, Emulex HBA, XPU or vCenter ([docs/GAUGE.md](GAUGE.md#not-validated)).

| Gate | Command | Result |
|---|---|---|
| GAUGE1 adapters | `pytest tests/test_gauge_*.py` | 276 tests: SoC 43, switch 36, I/O 40, XPU and vSphere 17, fleet and PSI 127 (100 of them random tighten-only pairs), live check 3, hostile input 10 (300 seeds over 15 entry points: parsers raise only ValueError, readers never raise); fail-before files in the battle proof of work |
| GAUGE2 one gauge for every family | `test_every_adapter_family_on_one_gauge` | Pi, switch, GPU and vSphere nodes evaluated and rolled up; no invalid signals |
| GAUGE3 trust | TI-29..TI-34 | see THREAT_MODEL.md |
| GAUGE4 live check | `tools/gauge_live_check.py` on the build machine | 21 measured signals (PSI, netdev); on the operator's Pi boards: pending |

**Release decision (battle 3, round 7): ship 0.2.0 as experimental, source only; the GPU1, INF1 and K8S1 gates below were added for it, and an independent verifier's 7 integrations findings were fixed with tests (`test_r7_verifier_b3.py`).**

**Release decision (battle 2, round 7): ship 0.1.0 as experimental, source only.** Every gate below passes on
simulators and real framework call paths. Nothing has run against a real PLC, a real CNC control or a live model,
so no module is production-ready for writes to equipment. Read-only use (kits, readers, dry runs) is the intended
first step on real equipment.

| Package | Decision | Why |
|---|---|---|
| `core` | ship (experimental) | spec-conformant `iaiso` engine underneath; approvals (single use, digest-bound, one approver, revocable by a named person other than the agent), audit and profiles tested, including thread races |
| `agents` | ship (experimental) | conformance scenario passes on 7 frameworks at pinned versions; AG-D01..D09 fixed; the Claude adapter hands escalations to the host (no IAIso approval there); no live-LLM run yet |
| `ot` | ship read-only and dry-run; writes experimental | gateway proven on OPC UA and Modbus simulators only; DNP3 and IEC 61850 not built |
| `cnc` | ship readers and program checks; upload experimental | HEIDENHAIN mapping UNVERIFIED; Klartext subset unconfirmed; tested on simulators |
| `kits` | ship | read-only by construction; the bundler redacts what it can recognise (see its docstring) and refuses keys and binaries: review `REDACTION_REPORT.txt` before sending |

## Gates

| Gate | Test | Result (battle 2) |
|---|---|---|
| I1 shared semantics | `tests/test_core.py` | allow / deny / escalate / locked, stale signals, approvals single-use and digest-bound, tighten-only profiles |
| OT1 gateway | `test_ot_gateway.py`, `test_ot_opcua.py`, `test_ot_modbus.py`, `test_ot_publisher.py`, `test_ot_r3_review.py` | dry run by default; bounds, step, rate, approval step; read-only tags; stale data locks; OPC UA type checks without coercion; Modbus refuses values a register cannot hold exactly, so the checked value is the written value (OT-D10; OPC UA Float is 32-bit, so a value may be stored to about 1e-7 relative); per-site checks; serialised proposals |
| OT2 fault and fuzz | `test_r6_hardening.py`, `test_r7_verifier.py` | NaN/inf readings refused (OT-D08); a failed read blocks writes on its site at once (OT-D12); NaN policy limits refused (OT-D12); Modbus encoding fuzzed (OT-D09) |
| CNC1 readers and upload | `test_cnc.py`, `test_cnc_opcua.py`, `test_cnc_r4_review.py` | MTConnect hardened XML; umati ChannelState from the pinned nodeset; checked bytes are sent bytes; inch conversion; machine coordinates escalate |
| CNC2 parser fuzz and review | `test_r6_hardening.py`, `test_r7_verifier.py` | DTD refused in any encoding, non-UTF-8 refused (CNC-D06, CNC-D09); unreadable words escalate (CNC-D07); dialect from the first line only; arcs checked with a conservative full-circle box (ISO I/J/K/R; Klartext CC/C in any plane, CR, APPR/DEP); transforms, other work offsets, polar and threading modes, feed/speed modes, macro calls, codes from variables, control flow, Q parameters, selected programs, FUNCTION blocks, unknown Klartext blocks escalate; cycle 200-299 feeds, Z planes and XY centre/size checked, other cycle parameters escalate (CNC-D08, CNC-D10, CNC-D11); `;` handling is configurable (`ProgramRules.semicolon`); 400 hypothesis examples per parser |
| AG1 adapter conformance | `test_agents.py`, `tests_crewai/` | same scenario on MCP 1.30.0, LangGraph 1.2.25, AutoGen 0.7.5, AG2 1.4.1, OpenAI Agents SDK 0.26.2, Claude Agent SDK 0.2.190, CrewAI 1.15.50 |
| AG2 adapter review | `test_ag_r5_review.py`, `test_r7_verifier.py` | host permissions not loosened (AG-D02); MCP errors audited as failed (AG-D03); post hook linked (AG-D04); no ungoverned run path (AG-D05); Claude hook fails closed (AG-D06); MCP name collisions not exposed (AG-D08); dict schemas get the approval field (AG-D09); tool scopes one-to-one, long names hashed unforgeably (AG-D10, AG-D11) |
| S1 concurrency and secrets | `test_r6_hardening.py` | one ALLOW from a 16-thread approval race; audit chain intact under 8 writers; consent token never in audit or refusals |
| K1 kits and bundle | `test_ot_kit.py`, `test_kit_bundle.py`, `test_r7_verifier.py` | kits read-only; bundle redacts URL credentials, settings and XML elements whose name suggests a secret, command-line passwords, .netrc passwords, tokens, IPv4/IPv6, given hosts and file names, UTF-16 text; refuses keys, keystores, binaries and symbolic links (KIT-D01, KIT-D02, KIT-D03); it finds only what it recognises; audit left verifiable |
| GPU1 NVIDIA layer (0.2.0) | `test_gpu.py` | energy quality counter/estimated; attribution only from SM samples; stale GPU locks; backwards counter is an error; thermal escalation; energy budget deny; actuator off by default, scoped consent, board range, approval above default, read-back, restore, probing locks; replay strict; NVML struct layouts and WDDM "not available" against a stub library; Windows trust rule parity with iaiso-hw |
| INF1 inference servers (0.2.0) | `test_inference.py` | strict Prometheus parsing and size caps; LAN-only fetch, credentials refused, no redirects (real local HTTP server); token deltas re-baseline on restart; KV-cache escalation; stale metrics lock |
| K8S1 containment (0.2.0) | `test_containment.py` | cgroup v2 strict parsing, v1 and `..` refused, throttling/memory/OOM risk and escalation, stale cgroup locks; DRM fdinfo de-duplication and busy share; DCGM both generations, units, pod energy, shared GPUs credit nothing, driver reload; Kubernetes init-container rule; platform facts; Job Object rate decoding |
| SC1 supply chain and CI | CI `install-lines`, `integrations` | no install line names an unheld package (SC-D01); pinned constraints; SmartTasks wheels hash-checked; the test step fails when a test fails (CI-D01: pipefail was missing) |

Counts: 184 tests in the main environment and 1 in the CrewAI environment. An independent verifier that had not seen
the build re-ran every gate and found 12 defects the suite missed; its two re-checks of the fixes found more (round 7). All
are fixed with tests that failed before the fix (`test_r7_verifier.py`, `test_r7_verifier_2.py`,
`test_r7_verifier_3.py`). A fourth review would likely find more edge cases in the NC checker and the bundler: both
are gates in front of a person, not proofs.

## Not proven

- Any real PLC, RTU, OPC UA server security mode against real equipment; DNP3; IEC 61850 (`NotImplementedError`).
- Any real CNC control; HEIDENHAIN OPC UA NC Server node ids (template UNVERIFIED); Klartext subset; FANUC FOCAS and
  SINUMERIK native interfaces; the unreadable-value rule for Klartext.
- A live model driving any adapter; the SmartAgency check against a real contract.
- The draft compliance profiles (CISA AI-in-OT, IEC 62443 SL2, NERC CIP, EU AI Act Annex III, EU Machinery
  Regulation): no assessor has reviewed them.
- The `integrations` CI job on GitHub (simulated locally in fresh environments; first run on push).
- The NC checker is a gate in front of a person, not a proof: anything outside its documented lists is not checked.
- The bundler finds only what it recognises; host names you do not pass with `--host` stay in the files, and
  unusual forms (for example `pass word=x` with a space) are not caught.
- Long tool names (over 64 encoded characters) are hashed to 64 bits: two names an attacker chooses could collide
  with about 2^32 work; this matters only if a token grants one of the attacker's own names.
- NC checker: positions are checked on L, C, CR, APPR, DEP and CYCL CALL POS blocks and in ISO words; other Klartext
  blocks that move the tool are escalated only if unrecognised. No real control has confirmed the Klartext forms.
- Hash-pinned dependencies (constraints pin versions only); PyPI ownership of `sf-smartgate` and `sf-smartagency`
  is not recorded in `names.json`.

## Integration checklist

1. Install from your clone with the pinned constraints (`README.md`, Install). Never install by name from a registry.
2. Keep the consent signing key on an operator host; issue short-lived, per-agent tokens with the narrowest scopes.
3. Put the audit file on append-only storage and run `iaiso-audit verify` in monitoring.
4. Agents: give the agent only governed tools (or only the MCP gateway); keep your framework's own permission
   controls on (the Claude hook defers to them on allow).
5. OT: run the OT kit read-only and in dry run against your plant first; send the bundled results; enable writes per
   tag only after review. Prove interlocks and SIS work with the gateway stopped.
6. CNC: run the CNC kit (browse, state, check, dryrun); fill and verify the mapping on a programming station before
   any upload; use the DNC share path until then.
7. Re-run `pytest` and the kits after any dependency upgrade; compare with `constraints/`.
