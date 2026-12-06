# iaiso-arm design note (round 1, locked by the judge)

Status: design. Evidence locators point into the round 1 council atlas (`pow/r1/atlas/council`). Decisions marked
**unmet evidence** must be answered by a test or a live log in a later round, or dropped.

## 1. What the port is

`iaiso-arm` is an IAIso SDK for the Arm stack. It has two halves:

1. **A spec-conformant C core** (`libiaiso_arm`): the pressure engine, consent tokens (HS256), audit events and
   policy validation, passing the same vectors as every other port (`spec/pressure/vectors.json`, `vectors-2.json`,
   `hostile.json`, `spec/events`, `spec/consent`, `spec/policy`). The core is C99 so it builds freestanding for
   firmware and RTOS targets and hosted for Linux. It allocates nothing on the hot path.
2. **An Arm Layer 0** that answers two of the spec's own non-goals, hardware-level enforcement and attestation
   (`iaiso_spec/pressure/README.md#L274-L288`), without changing the spec equation.

## 2. Layer map, silicon to jurisdiction

| Arm layer | Mechanism | Who owns it (EL) | What iaiso-arm does in this release | IAIso layer |
|---|---|---|---|---|
| A0 silicon signals | PMU cycle and event counters; AMU core, constant, instructions, memory-stall counters; MPAM monitors | PMU: EL0 via perf when allowed; AMU: EL1+ only (EL0 access is UNDEFINED on Linux); MPAM: MSCs via resctrl | Read PMU through perf; AMU simulated or replayed in user space; MPAM bandwidth read from resctrl `mon_data` | 0 |
| A1 firmware / secure world | TF-A enables AMU and MPAM for lower ELs; RMM serves realm attestation (RSI) | EL3, Realm EL2 | Consume what firmware enables. No EL3 code in this release | 0 |
| A2 OS | Linux arm64 perf, resctrl, configfs-tsm (CCA guest driver) | EL1 | Providers for perf, resctrl and the CCA token | 0, 3 |
| A3 runtime | C ABI, freestanding build, Python binding | EL0 | `libiaiso_arm` + ctypes binding into the `iaiso` SDK | 1 to 4 |
| A4 application / agent loop | the existing SDKs | EL0 | logical channel unchanged | 1 to 5 |
| A5 fleet | SmartFabric node fingerprint, coordinator | n/a | `layer0_caps.hardware_attested` backed by a token, not a flag | 3, 4, 6 |
| A6 organisation | signed policy profile | n/a | thresholds, coefficients, retention | 5 |
| A7 jurisdiction | EU AI Act, ISO/IEC 42001, CRA, NIS2 profiles | n/a | profiles that can only tighten bounds | 5 |

Evidence: AMU counters and the EL0 restriction `file://linux_arm64_docs/arch/arm64/amu.rst#L1-L66`,
`file://linux_arm64_docs/arch/arm64/amu.rst#L67-L119`; firmware enablement
`file://tf_a/docs/components/activity-monitors.rst#L1-L34`; PMU user access through perf
`file://linux_arm64_docs/arch/arm64/perf.rst#L87-L139`; MPAM via resctrl and its firmware dependency
`file://linux_arm64_docs/arch/arm64/mpam.rst#L1-L54`, `file://linux_arm64_docs/arch/arm64/mpam.rst#L100-L120`;
CCA realms and RSI attestation `file://linux_arm64_docs/arch/arm64/arm-cca.rst#L1-L47`.

## 3. Architecture: the dual-channel governor

The spec equation (`file://iaiso_spec/pressure/README.md#L83-L128`) is kept exactly. Hardware work enters as a
**second, independent spec-conformant engine**:

- **Logical channel**: the normal engine. Inputs are tokens, tool calls and depth from the agent loop. This is the
  engine the conformance vectors test.
- **Physical channel**: a second engine with its own `PressureConfig`. Its only input is *work units* `W` per step,
  passed as `tokens = W`, with `tool_calls = 0` and `depth = 0`. `W` is computed from counter deltas between two
  snapshots: `W = cycles/1e6 * c_cyc + backend_stall_cycles/1e6 * c_stall + mbm_bytes/1e6 * c_bw`.
- **Combined outcome**: the more severe of the two outcomes (`LOCKED > RELEASED > ESCALATED > OK`). A release on the
  physical channel locks the governor and calls the actuators.

Because the physical channel is itself a spec engine, it emits normal `engine.*` events. Each event's metadata
carries `channel` (`logical` or `physical`) and `provider_kind` (`measured`, `simulated` or `replayed`), so no
simulated reading can pass as a measured one.

## 4. Data model

```
iaiso_hw_snapshot { u64 ts_ns; u64 cycles; u64 instructions; u64 stall_backend; u64 const_cycles;
                    u64 mbm_bytes; u32 valid_mask; u8 kind; }   // kind: MEASURED | SIMULATED | REPLAYED
```

Deltas are taken modulo 2^64, so a counter wrap is never negative. A counter that is not valid in either snapshot
contributes 0, never a guess. `const_cycles` gives a frequency proxy (`cycles / const_cycles`) only where the AMU
constant counter or the generic timer is real.

## 5. Attestation binding

The governor's identity is bound into a CCA realm token: `challenge = SHA-256(canonical governor config, including
the jurisdiction profile id) || SHA-256(nonce)`, 64 bytes, the maximum the Linux CCA guest driver accepts. In the
fleet fingerprint, `layer0_caps.hardware_attested` is true **only** when such a token exists and its challenge
recomputes. Otherwise it is false, and SmartFabric's `FAB-I-006` fails any node that claims Layer 0 enforcement
(`file://smartfabric/src/conformance.py#L250-L259`, `file://smartfabric/README.md#L137-L151`). Verifying the token's
signature chain (CCA platform and realm keys) is deferred; see §7.

## 6. Kill path

A physical release does two things: it emits `engine.locked`, exactly as the spec requires, and it calls registered
actuators. The reference actuators are OS level and reversible: a resctrl `schemata` memory-bandwidth cap and a
cgroup freeze. A firmware path (SCMI or EL3) is deferred. A lock is never retried or silently degraded.

## 7. Risk register

| Id | Risk | Response |
|---|---|---|
| ARM-R01 | AMU registers are UNDEFINED at EL0 on Linux | user-space AMU is simulated or replayed and labelled; a real AMU provider needs EL1 (deferred) |
| ARM-R02 | `perf_user_access` is off by default; PMU may be virtualised in a VM | provider reports `valid_mask`; no counter, no contribution |
| ARM-R03 | MPAM without firmware support traps to EL3 and the boot fails | resctrl is read only if mounted; we never touch MPAM registers |
| ARM-R04 | counter spoofing by a host or a co-tenant | the physical channel is evidence, not proof; proof comes from attestation (§5) |
| ARM-R05 | attestation replay | nonce in the challenge; token verified per nonce |
| ARM-R06 | memory-safety flaws in the C JSON and JWT parsers | bounds-checked parser, fuzzing, ASan and UBSan in round 5 |
| ARM-R07 | physical coefficients have no calibration | **unmet evidence**: defaults are placeholders, like the spec's own |
| ARM-R08 | "complexity signature" (IPC, stall share) as a risk signal | **unmet evidence**: emitted as metadata only, not as pressure |
| ARM-R09 | QEMU user mode is not silicon | every QEMU result is labelled emulated; real-silicon proof listed as not proven until a run exists |

## 8. Acceptance gates for the design

- G1: all conformance vectors pass in C on x86_64 and on aarch64 under QEMU.
- G2: with the physical channel disabled, logical trajectories are bit-for-bit the reference trajectories.
- G3: every provider reading carries its kind; a simulated provider can never set `hardware_attested`.
- G4: counter wrap, missing counters and zero elapsed time are tested.
- G5: the JWT path compares signatures in constant time and rejects `alg` other than HS256.
- G6: jurisdiction profiles only tighten (property test).
- G7: the SmartFabric fingerprint passes `sf-smartfabric validate`, and `FAB-I-006` fails a node that claims Layer 0
  without a token.
- G8: nothing in the release claims a measurement that was simulated.
