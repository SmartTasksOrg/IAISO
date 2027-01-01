# iaiso-integrations threat model

Scope: the OT gateway, the CNC readers and governed upload, the agent framework adapters, and the kits. The C Layer 0
(`iaiso-hw`) has its own model (`IAIso/core/iaiso-hw/docs/THREAT_MODEL.md`, AT1-AT16).

**What IAIso is not.** It is not a safety function. Safety instrumented systems, interlocks, emergency stop, safe
torque off and certified functional safety stay outside it and must keep working with IAIso stopped. IAIso governs
actions an AI proposes; it cannot make an unsafe plant safe.

## Assets and trust boundaries

| Asset | Where it lives | Boundary it must not cross |
|---|---|---|
| Consent signing key | operator host (issuer) | never on the agent host, never in logs or bundles |
| Consent tokens | agent process (short-lived) | never in the audit, refusal texts or the model's context (tested) |
| Plant setpoints, NC programs | PLC / control | written only through a gateway with `allow_writes=True`, bounds and a scoped token |
| Audit chain | append-only storage | edited copies are detectable (`iaiso-audit verify`) |
| Approvals | `ApprovalBroker` (memory) | bound to one action digest, single use, expiring |

Boundaries: model -> framework adapter -> `ToolGate` / gateway -> device. The model and every tool argument are
untrusted. Upstream MCP servers are untrusted for their descriptions and results; the gateway is the agent's only path
to them (a deployment rule the code cannot enforce).

## Threats

| ID | Threat | Mitigation | Evidence |
|---|---|---|---|
| TI-01 | Model calls a tool outside its consent scope | scope `tool.<name>` / `ot.write.<site>.<tag>` / `cnc.upload.<machine>`, checked on every call; refusal adds pressure; repeated probing locks | `test_agents.py`, `test_core.py` |
| TI-02 | Name spoofing: `a.b` vs `a_b` share a scope | one-to-one scope encoding for names up to 64 encoded characters; longer names keep whole tokens and end in `-y` plus 64 bits of SHA-256, a form no short name can produce (AG-D10, AG-D11); colliding MCP display names are not exposed (AG-D08) | `test_tool_scope_mapping_and_collisions`, `test_ag_d10_*` |
| TI-03 | Approval replay or reuse for different arguments, or a bad revocation | approval bound to the action digest (args included), single use, peeked before and spent only if the action passes; holds under a 16-thread race; one approver; a named person other than the agent can revoke it (OT-D11, OT-D13) | `test_approval_used_once_under_thread_race`, OT-D03 |
| TI-04 | Approval argument dropped by the framework's schema | `iaiso_approval` added to every adapter's schema, dict schemas included (AG-D01, AG-D09); a non-string value is refused (AG-D06). The Claude hooks have no field: escalation goes to the host (TI-19) | `test_ag_d01_*`, `test_ag_d09_*` |
| TI-05 | Governance loosens the host's own permission system | Claude hook returns no decision on ALLOW (AG-D02); profiles only tighten | `test_ag_d02_*` |
| TI-06 | Bypass by calling an ungoverned entry point of a wrapped tool, or by making the governance hook fail | every public run path gated (AG-D05); the Claude hook denies on any error and its matcher blocks on failure (AG-D06); colliding MCP names are not exposed (AG-D08) | `test_ag_d05_*`, `test_ag_d06_*`, `test_ag_d08_*` |
| TI-07 | Audit says "executed" for a failed call, or loses the link to the decision | MCP error results -> `action.failed` (AG-D03); Claude post hook carries digest and decision (AG-D04) | `test_ag_d03_*`, `test_ag_d04_*` |
| TI-08 | XML attacks on MTConnect (entity expansion, external entities) | DOCTYPE/ENTITY refused anywhere in the document (CNC-D03); the document must be valid UTF-8 and declare no other encoding, so the check cannot be bypassed by encoding (CNC-D06, CNC-D09); size cap; hypothesis fuzzing | `test_cnc_d06_*`, `test_fuzz_safe_parse_bytes` |
| TI-09 | NC program the checker cannot read is treated as checked | dialect from the first line only (CNC-D08); unreadable values escalate (CNC-D07); arcs (ISO I/J/K/R, Klartext CC/C in any plane, CR, APPR/DEP) are checked against the envelope with a conservative full-circle box; transforms, other work offsets, polar and threading modes, feed/speed modes, macro calls, codes from variables, control flow, Q parameters, radii from Q, selected programs, FUNCTION blocks, unknown Klartext blocks escalate; cycle 200-299 feeds, Z planes and XY centre/size are checked and other cycle parameters escalate (CNC-D08, CNC-D10, CNC-D11); non-ASCII, NUL, oversize refused; inch converted (CNC-D01); machine coordinates escalate (CNC-D02). Constructs outside these lists are not checked | `test_fuzz_check_program_*`, `test_cnc_r4_review.py`, `test_r7_verifier.py` |
| TI-10 | Upload of different bytes than were checked | checked bytes are the bytes sent; optional token binding of `program_sha256`; never replaces the running program | `test_cnc.py` |
| TI-11 | Sensor fault (NaN / inf) or a NaN policy disables step and approval limits | non-finite readings refused (OT-D08); any failed read refuses writes on its site at once and the tag goes stale and locks (OT-D12); NaN or zero limits refused when a policy is built (OT-D12) | `test_ot_d08_*`, `test_ot_d12_*` |
| TI-12 | Value that cannot be encoded crashes the gateway, or is rounded past a limit | Modbus encoding refuses non-finite, out-of-range (OT-D09) and inexact values (OT-D10); fuzzed | `test_fuzz_modbus_validate`, `test_ot_d10_*` |
| TI-13 | Stale plant data drives a write | every tag refreshed before a write; any tag older than `max_age_s` locks writes | `test_ot_gateway.py` |
| TI-14 | Two proposals interleave check and write | per-gateway `asyncio.Lock` (OT-D07); governor and approvals hold thread locks | `test_ot_r3_review.py`, `test_audit_chain_intact_under_concurrent_writers` |
| TI-15 | Secrets in evidence sent back from a site | `kits.bundle` refuses keys, keystores, `.env`, binaries and symbolic links; redacts URL credentials, settings and XML elements whose name suggests a secret (quoted, escaped or not), command-line `-p`/`--password` values, .netrc-style passwords, tokens, IPv4 (zero-padded too)/IPv6, given hosts (and their short names), users, e-mails, in text and file names (KIT-D01, KIT-D02, KIT-D03); audit copied unchanged unless asked. Only what it recognises: review the report | `test_kit_bundle.py`, `test_kit_d01_*` |
| TI-16 | Dependency confusion: an install line names a PyPI package the owners do not hold | `iaiso-integrations` installed from the clone only; `scripts/check_install_lines.py` in CI (SC-D01); tested versions pinned in `constraints/` | CI `install-lines` |
| TI-17 | Prompt injection through tool results or refusal texts | refusal texts carry only IAIso's own reason and an approval id; results go back unchanged (IAIso does not filter content) | not mitigated by IAIso: use your framework's content controls |
| TI-18 | Plant-side compromise (PLC firmware, OPC UA server) | out of scope; use OPC UA SignAndEncrypt with certificates, IEC 62443 zones and conduits | `docs/OT.md` deployment checklist |
| TI-19 | Claude Agent SDK: an escalation is released by host code, not a person | escalate maps to the host's "ask" (prompt or `can_use_tool`; `allowed_tools`/`bypassPermissions` skip it); recorded as `released_by: host-permission-flow` (AG-D07); use `escalate_as="deny"` where the host auto-allows | `test_ag_d04_*` |
| TI-20 | A test gate that cannot fail | CI test step runs with `bash` and `pipefail` (CI-D01) | `.github/workflows/ci.yml` job `integrations` (the failing-before demonstration is in the battle 2 proof-of-work package, not in this repository) |
| TI-21 | Impostor NVML library makes simulated readings pass as measured | load from the driver's location only (System32 on Windows); explicit paths must be absolute; `measured` only from a root-owned library (Linux) or System32 / DriverStore (Windows); a stub is always `simulated` (GPU-D01, WIN-D03) | `test_nvml_binding_reads_and_labels_stub`, `test_windows_trust_rule_matches_c` |
| TI-22 | An agent changes a GPU's power limit | actuator off by default; operator enable; consent scope per node and GPU; board range; raising above the default needs a person; read-back; restore; probing locks the agent | `test_actuator_*`, `test_probing_the_actuator_locks_the_agent` |
| TI-23 | A GPU or model server stops reporting and the agent runs unwatched | per-GPU and per-server signals in `SignalWatch`; a failed poll leaves them stale and watched actions lock | `test_failed_poll_goes_stale_and_locks`, `test_backpressure_escalates_and_stale_locks` |
| TI-24 | The metrics fetch is turned into SSRF or follows a redirect off the LAN | loopback and private hosts only unless allowed; no credentials, no redirects, no proxy; timeout and size cap | `test_fetch_refuses_urls`, `test_fetch_from_local_server_and_no_redirects` |
| TI-25 | Host-wide GPU energy blamed on one agent (noisy neighbour) | per-process attribution is labelled an estimate; budgets can use the agent's own PIDs; device totals stated as host-wide | `docs/GPU.md` |
| TI-26 | A container or VM reading is taken for a bare-metal measurement | probe `hypervisor`, `platform_facts`, fingerprint `l3_compute.virtualized`; documented per environment; posture never raises attestation | `test_platform_facts_from_fixture_root`, `test_posture_cannot_raise_attestation` |
| TI-27 | A shared GPU's energy is blamed on one pod | DCGM per-pod energy only when a GPU has exactly one pod; shared GPUs are listed, not split | `test_dcgm_pod_energy_and_shared_gpus` |
| TI-28 | A corrupted cgroup file reads as no pressure | strict parsing raises; a missing reading leaves the signal stale (fail closed) | `test_cgroup_strict`, `test_cgroup_check_throttling_memory_and_oom` |
| TI-29 | Forged or replayed telemetry lowers the gauge (battle 4) | provenance on every signal; measured only from the host's own sources; a report can only lower its provenance; the gauge shows the least trusted kind | `test_label_for`, `test_provenance_only_goes_down`, `test_netdev_primes_then_gives_rates` |
| TI-30 | An impostor `vcgencmd`, `devlink` or `storcli` answers for the hardware | Pi firmware read through the kernel mailbox device (root-owned char device only); tools only from root-owned, non-writable absolute paths, symlinks resolved and every parent directory root-owned and closed (or sticky), fixed argv, no shell, timeout, output bounded | `test_gencmd_refuses_a_regular_file_or_a_symlink_to_one`, `test_gencmd_default_mode_requires_root_owner`, `test_run_trusted_rules`, `test_run_trusted_timeout_exit_and_no_shell`, `test_run_trusted_checks_the_real_file_and_its_directories`, `test_run_trusted_bounds_output` |
| TI-31 | A counter reset (or a 32-bit wrap) is used to hide or fake an event burst | a 64-bit counter going backwards is a reset: 0 for that interval and listed under `resets`; never a spike | `rate_64bit_backwards_is_reset`, `test_counter_clear_is_a_reset_not_a_spike` |
| TI-32 | A missing, stale or malformed reading reads as no pressure | strict parsers; unavailable is listed, never zero; required signals fail closed; unknown states fail closed | `test_nothing_readable_fails_closed_when_required`, `test_unknown_pfcwd_status_fails_closed`, `missing_required_fails_closed`, `test_node_gauge_reports_a_broken_adapter_instead_of_failing` (a broken adapter fails closed) |
| TI-33 | Saturating a monitored resource to make the gauge escalate (denial of service) | by design: the gauge reports the worst bottleneck; operators choose required ids and thresholds in tighten-only profiles; the gauge itself never actuates | `test_an_overlay_never_loosens`, `docs/GAUGE.md` |
| TI-34 | Oversized or hostile dumps (names, sizes) | object names bounded and sanitised (no `..`, no leading `/`); C evaluator caps 4096 signals; JSON strings keep embedded NULs | `test_unsafe_names_are_skipped`, `test_expand_binding_keys`, `test_json_nul_round_trip`, `test_pool_names_are_sanitised_and_bracket_references_resolve`, `test_hostile_input_meets_the_adapter_contract`, `fuzz_gauge` |

## Not proven

- No run against a real PLC, a HEIDENHAIN control or a live LLM driving the adapters (simulators and framework call paths only).
- Dependency pins carry no hashes; `sf-smartgate` and `sf-smartagency` ownership on PyPI is not recorded in `names.json`.
- DNP3 and IEC 61850 adapters are not built (`NotImplementedError`).
