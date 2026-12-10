# iaiso-arm threat model

This extends `core/docs/THREAT_MODEL.md` (the IAIso threat model) to the Arm port. The IAIso boundary still holds:
the engine bounds a cooperating agent in its own process. Layer 0 adds evidence from below the process and a way to
bind the governor's configuration to an attested platform; it does not make the process boundary disappear.

| Id | Threat | Where | Mitigation (0.1; AT14-AT16 from 0.2) | Residual |
|---|---|---|---|---|
| AT1 | Agent under-reports tokens/tool calls | logical channel | physical channel counts hardware work the agent cannot edit | a compromised process can still kill its own governor (IAIso T3) |
| AT2 | Counter spoofing by a host or hypervisor | Layer 0 providers | `provider_kind` labels; only attestation is evidence of the platform | a VM host shapes the guest PMU; no measured-platform proof without a verified token |
| AT3 | Emulator readings passed off as silicon | Layer 0 | QEMU detected through MIDR implementer 0x00 and labelled `emulated`; never attested | another emulator may report a real implementer id |
| AT4 | Provider disappears (perf revoked, trace ends) | governor | three failed reads lock Layer 0 (`provider_lost`) | an attacker who can revoke perf can force a lock (denial of service, fails closed) |
| AT5 | Silent degradation to a provider with no work counters | binding, governor | `auto` raises instead of falling back to the timer (ARM-D09); the governor refuses any provider without work counters (ARM-D13) | none known |
| AT6 | Fingerprint claims Layer 0 by flag | fleet | fingerprint built from the Governor; FAB-I-006 fails a hand-set claim (ARM-D10) | token signatures are not verified yet: attested means bound, not verified |
| AT7 | Attestation replay | attestation | nonce hash in the challenge; one TSM entry per request with a generation check (ARM-D08) | verifier must keep nonces single-use (not implemented here) |
| AT8 | JWT forgery or algorithm confusion | consent | HS256 only; `none`, every other alg and an `alg` with an embedded NUL rejected; keys under 256 bits refused; CSPRNG secret generator; constant-time MAC compare | RS256 (spec MUST) not implemented |
| AT9 | Parser memory corruption | JSON, policy, consent | bounds-checked parser, depth limit 64; 6.4 million libFuzzer runs with ASan/UBSan (1.0 million of them through the signed-claims path), no finding | fuzzing time is minutes, not days |
| AT10 | Cap bypass by integer wrap | engine | saturating lifetime totals (ARM-D02) | none known |
| AT11 | Audit loss through oversized tags | events | tags capped on a UTF-8 boundary with `tag_truncated` (ARM-D01) | tags longer than 200 bytes are cut |
| AT12 | Data race in shared verification | consent | reentrant verify (ARM-D04); TSan run over 16,000 concurrent verifications | TSan covers the code paths exercised, not all |
| AT13 | Policy downgrade by an organisation or jurisdiction profile | profiles | composition only tightens (property test, 2,000 pairs) | a deployment can skip profiles altogether |
| AT14 | Fake NVML library passed off as a measurement (`IAISO_NVML_LIB`, a path, `LD_LIBRARY_PATH`) | Layer 0 energy | a library is labelled `measured` only if the file is root-owned and not group- or world-writable (HW-D01); the test stub carries a marker symbol | root can install anything; `LD_PRELOAD` of a root-owned library is out of scope (same as AT1) |
| AT15 | Noisy neighbour: host-wide energy (RAPL package, NVML device) drives another tenant's agent into a lock | Layer 0 energy | documented: energy providers are for dedicated hosts and GPUs (HW-D03); `perf` stays per-process; `auto+energy` adds energy only when present | on shared hosts this is a denial-of-service vector; per-process energy attribution is not available from these interfaces |
| AT16 | Undercount by RAPL wrapping more than once between reads | Layer 0 energy | wrap correction assumes at most one wrap; documented sampling bound (HW-D02) | an agent idle for longer than one wrap period (about 15 minutes per package at 300 W) and then busy is undercounted for that step |
