# iaiso-hw

IAIso's hardware layer in C99: the conformant core plus Layer 0 providers for **Arm, x86 (Intel and AMD), Linux,
Windows, and NVIDIA and AMD GPUs**. Status: **0.4.0, experimental.** Renamed from `iaiso-arm` in 0.4.0; the old
header (`iaiso_arm.h`), Python package (`iaiso_arm`), override variable (`IAISO_ARM_LIB`) and kit script
(`Run-IaisoArmTests.ps1`) still work.

It has two halves:

1. **A conformant core**: the pressure engine (1.x and 2.0 semantics), consent tokens (HS256), audit events and
   policy validation. It runs the same spec vectors as every other port.
2. **A Layer 0**: hardware signal providers, a physical pressure channel (the dual-channel governor),
   attestation binding and an actuator hook. See `docs/DESIGN.md` and the Layer 0 section below.

## Platforms

| Platform | Source | Status, tests and measurements |
|---|---|---|
| Arm | `src/arch/arm`, `src/os/linux` | [docs/platforms/ARM.md](docs/platforms/ARM.md): 107/107 on Raspberry Pi 3, 4, 5 |
| x86 (Intel, AMD) | `src/arch/x86`, `src/os/linux` | [docs/platforms/X86.md](docs/platforms/X86.md) |
| Windows | `src/os/windows` | [docs/platforms/WINDOWS.md](docs/platforms/WINDOWS.md): 107/107 on a Threadripper 3970X |
| NVIDIA GPUs | `src/gpu/nvidia` | [docs/platforms/NVIDIA.md](docs/platforms/NVIDIA.md): energy measured on one GPU |
| AMD GPUs | `src/gpu/amd` | [docs/platforms/AMD.md](docs/platforms/AMD.md): stub-tested only |

Everything platform-independent (engine, policy, consent, crypto, the Layer 0 core) is in `src/core`. The overview for
the whole project, with versions, is [`../PLATFORMS.md`](../PLATFORMS.md).

## Build and test

```bash
make test         # host build + every conformance vector
make test-qemu    # aarch64 static build, run under qemu-aarch64 (emulated, not silicon)
make sanitize     # ASan + UBSan build and run
```

Requirements: a C99 compiler; for `test-qemu`, `aarch64-linux-gnu-gcc` and `qemu-aarch64-static`.

To run every gate the way CI does, on any Linux machine (an Arm server, a Raspberry Pi, a laptop):

```bash
bash tools/ci_run.sh host out/      # native: all gates, probe, auto-provider check, bench
bash tools/ci_run.sh qemu out/      # aarch64 under QEMU (emulated)
```

It writes `out/results.json`, `run.log`, `probe.json`, `bench.json` and `summary.md`, and exits 1 if a gate fails.

## Continuous integration

[![ci](https://github.com/SmartTasksOrg/IAISO/actions/workflows/ci.yml/badge.svg)](https://github.com/SmartTasksOrg/IAISO/actions/workflows/ci.yml)

The `arm-port` job in `.github/workflows/ci.yml` runs `tools/ci_run.sh` on every pull request and every push to
`main`, three ways:

| Job | Runner | What it shows |
|---|---|---|
| x86_64 | `ubuntu-24.04` | conformance, unit tests, Python differential, ASan/UBSan, TSan, 60 s of fuzzing |
| aarch64 under QEMU | `ubuntu-24.04` | the aarch64 build passes the same vectors; labelled emulated |
| aarch64 native | `ubuntu-24.04-arm` | the same gates as x86_64 on real Arm cores, plus what the probe can read there |

GitHub's Arm runners are virtual machines. A `measured` perf reading on them comes from the host's virtualised PMU:
real Arm cores, but shaped by the hypervisor, as the Layer 0 section says.

**How CI results become evidence in the repo.** CI never commits. Each job keeps its results as a run artifact
(`iaiso-hw-ci-<job>`, 90 days) and shows a summary on the run page, so every pull request carries its own evidence
while it is reviewed. To make a run part of the permanent record (for a release, or the first native Arm run),
download it and add it under `evidence/ci/<date>-run<id>/` through a STAPP, the same way the Raspberry Pi runs were
added:

```bash
gh run download <run-id> --repo SmartTasksOrg/IAISO --pattern 'iaiso-hw-ci-*' --dir evidence-in/
```

Committing from CI would need a write token in the workflow and would bypass review and the protected `main`
branch; keeping the step deliberate keeps every evidence change reviewable.

## Conformance

| Section | Vectors | x86_64 | aarch64 (QEMU user mode) |
|---|---|---|---|
| pressure (`vectors.json`, 1.x semantics) | 20 | 20 | 20 |
| pressure-v2 (`vectors-2.json`, 2.0 semantics) | 13 | 13 | 13 |
| hostile (`hostile.json`) | 22 | 22 | 22 |
| events | 7 | 7 | 7 |
| consent | 23 | 23 | 23 |
| policy | 22 | 22 | 22 |

What the vectors do not prove:

- **HS256 keys must be at least 32 bytes** (the spec's 256-bit rule): shorter keys are refused by issue and verify.
  `iaiso_consent_generate_secret()` is the spec's `generate_hs256_secret()` equivalent.
- **RS256 is not implemented.** `spec/consent/README.md` section 1 makes RS256 a MUST. iaiso-hw verifies HS256
  only and rejects every other `alg`, including `none`. It passes all consent vectors because they are HS256.
- **QEMU is not silicon.** The aarch64 column is emulated execution of real aarch64 code.
- **Freestanding scope.** Only `src/crypto.c` builds with `-ffreestanding` and no C library (`make freestanding`).
  The engine, JSON and policy code need `snprintf`/`strtod`, so firmware and RTOS targets need newlib or picolibc.
  That combination has not been built yet.

## Behaviour that differs from the Python reference

- Event tags longer than 200 bytes are cut on a UTF-8 boundary and the event carries `"tag_truncated": true`.
  The engine renders events into a fixed buffer and must not drop the audit fields.
- Lifetime totals saturate at 2^64-1 instead of wrapping, so a cap cannot be bypassed.
- Event timestamps are Unix wall time by default; conformance runs pin them to 0.

## Using the engine

```c
#include "iaiso_hw.h"

static double now(void *ctx) { (void)ctx; return monotonic_seconds(); }
static void sink(void *ctx, const iaiso_event *ev) { (void)ctx; puts(ev->data_json); }

iaiso_config cfg;
iaiso_config_default(&cfg);            /* 2.0 semantics */
iaiso_engine e;
char err[IAISO_ERR_LEN];
if (iaiso_engine_init(&e, &cfg, "exec-1", now, NULL, sink, NULL, err)) { /* err names the field */ }
iaiso_step_input in = { .tokens = 500, .tool_calls = 1 };
switch (iaiso_engine_step(&e, &in)) {
case IAISO_ESCALATED: /* ask a human */ break;
case IAISO_RELEASED: case IAISO_LOCKED: /* stop */ break;
default: break;
}
```

The engine never allocates in `iaiso_engine_step`. Events are rendered into a buffer inside the engine and passed
to the sink as complete JSON objects. One engine per execution; engines are not thread-safe.

## Layer 0: the dual-channel governor

```c
iaiso_hw_provider hw;
if (iaiso_hw_perf_provider(&hw) != 0) { /* perf denied: no physical channel; do not fall back to the timer */ }
iaiso_config logical, physical;
iaiso_config_default(&logical);
iaiso_config_default_physical(&physical); /* cools with time; calibrate coefficients on real traces */
iaiso_governor g;
iaiso_governor_init(&g, &logical, &physical, "exec-1", &hw, NULL, now, NULL, sink, NULL, err);
iaiso_governor_set_actuator(&g, throttle, NULL);   /* called once when Layer 0 locks */
iaiso_outcome o = iaiso_governor_step(&g, &in);    /* the more severe of the two channels */
```

| Provider | Source | Who can read it | Label |
|---|---|---|---|
| `arm-generic-timer` | `CNTVCT_EL0`, `CNTFRQ_EL0` | EL0 on Linux | measured; emulated under QEMU (MIDR implementer 0x00) |
| `linux-perf` | `perf_event_open`: cycles, instructions, `STALL_BACKEND` (0x24) | EL0 when `perf_event_paranoid` allows | measured |
| `resctrl-mbm` | MPAM memory-bandwidth monitors via resctrl `mbm_total_bytes` | when resctrl is mounted | measured |
| `simulated` | deterministic model | anyone | simulated |
| `replay` | recorded CSV trace | anyone | replayed |

`linux-perf` counts the calling thread and the threads it starts afterwards (`inherit`); measuring another
process or a cgroup is not implemented. `measured` means read from this environment's hardware interface; in a VM
the host virtualises the PMU and can shape what the guest sees, so only attestation, not the label, is evidence
of the platform.

The timer has no work counters, so `iaiso_governor_init` refuses it for the physical channel (ARM-D13): a clock
cannot add pressure, and accepting it would make Layer 0 look active while it does nothing.

AMU counters are not offered from user space: Linux makes EL0 AMU access UNDEFINED. Every physical-channel event
carries `channel`, `provider` and `provider_kind`. If a provider fails three reads in a row, Layer 0 locks
(`layer0.locked`, reason `provider_lost`) instead of running blind. `tools/probe` prints what a machine offers;
in this build environment perf and resctrl were unavailable on both x86_64 and QEMU. On Raspberry Pi 3, 4 and 5
(Cortex-A53, A72, A76) the operator's run read `linux-perf` and `arm-generic-timer` as `measured` with live cycle
counts (`evidence/silicon/2026-12-07-raspberry-pi/`).

Attestation: `iaiso_attest_challenge` binds `SHA-256(canonical config) || SHA-256(nonce)` into a 64-byte
challenge, and `iaiso_attest_tsm_report` asks a CCA realm's configfs-tsm interface for a token. It returns an error
anywhere else and never fabricates a token. Token signature verification is not implemented yet.

### Energy, GPUs and temperature (0.2.0)

Layer 0 is not Arm-only. The same library reads energy on x86 and NVIDIA GPUs, so a governed step can cost joules,
not only cycles:

| Provider string | Source | Counts as work | Label |
|---|---|---|---|
| `rapl` / `rapl:<sysfs-root>` | Linux powercap `<vendor>-rapl:N` package zones (`energy_uj`, wraparound at `max_energy_range_uj`) on Intel and AMD | energy (joules) | `measured` on `/sys`, `simulated` for any other root |
| `nvml` / `nvml:<gpu-index>` | `libnvidia-ml.so.1` loaded at run time (`nvmlDeviceGetTotalEnergyConsumption`); no build dependency | energy (joules) | `measured`, or `simulated` when the library is the test stub |
| `combo:<p>,<p>[,thermal]` | up to 4 providers merged (cycles from the first that has them, energy summed); `thermal` attaches the hottest hwmon sensor | union | the least trustworthy child's label |
| `amdsmi` / `amdsmi:<gpu-index>` | AMD Radeon/Instinct through `libamd_smi.so` loaded at run time (`amdsmi_get_energy_count`; Linux bare metal) | energy (joules) | `measured` from a root-owned library, `simulated` for the test stub; **not validated on Radeon hardware** |
| `auto+energy` | `perf`, plus RAPL, NVML, AMD SMI and thermal metadata where present | union | as above |

The physical work unit gains `energy_uj / 1e6 * c_energy` (1 unit per joule, a placeholder until calibrated). The
signature reports power in watts and instructions per joule. Temperature is metadata only: it never adds pressure.
**Energy is host-wide.** RAPL counts the whole package and NVML the whole GPU, so on a shared host other tenants'
work adds to your agent's pressure, and a noisy neighbour can push it into a lock (threat AT15). Use the energy
providers on dedicated hosts and GPUs; `perf` stays per-process. RAPL wrap correction assumes at most one wrap
between reads (about 15 minutes per package at 300 W, AT16). A library is labelled `measured` only if it is
root-owned and not writable by others (AT14).
Sub-zones, `intel-rapl-mmio` and `psys` zones are skipped so energy is not counted twice. A counter that goes
backwards without a known range fails the read, and three failed reads lock Layer 0. On most kernels RAPL is
readable by root only; see [`docs/HARDWARE_KITS.md`](docs/HARDWARE_KITS.md) for the trade-off before granting
access.

### Windows (0.3.0)

The same library builds for x86_64 Windows: `make windows-kit` (cross-build with MinGW-w64 or `zig cc`) or CMake on
the machine itself (see [`docs/WINDOWS.md`](docs/WINDOWS.md)).

| Provider string | Source | Counts as work | Label |
|---|---|---|---|
| `timer` | QueryPerformanceCounter | no (a clock is not work) | `measured` |
| `wincycles` | QueryProcessCycleTime: cycles of every thread in this process, user + kernel | cycles | `measured` |
| `emi` / `emi:<channels>` | Energy Meter Interface (`GUID_DEVICE_ENERGY_METER`), v1/v2; default channels `*PKG*`, `*` for all | energy (joules) | `measured`, or an error that names why |
| `nvml` / `nvml:<gpu-index>` | `nvml.dll` from System32 only | energy (joules) | `measured` only when loaded from System32 |
| `auto` / `auto+energy` | `wincycles`, plus EMI and NVML where present | union | the least trustworthy child's label |

`wincycles` counts cycles, not instructions, and has no stall counter, so the IPC and stall-share signature fields
stay empty on Windows. EMI energy is host-wide like RAPL (threat AT15). Status: built and unit-tested in CI; EMI,
NVML and the cycle counter are validated per machine by the fleet lab, and none were run on physical Windows
hardware during the battle.

Per-machine status: [`docs/HARDWARE_MATRIX.md`](docs/HARDWARE_MATRIX.md). How results are gathered:
[`docs/FLEET_LAB.md`](docs/FLEET_LAB.md).

## Upper layers: binding, fleet, organisation, jurisdiction

**Python.** `python/iaiso_hw` wraps the flat C API (`include/iaiso_capi.h`) with ctypes:

```python
from iaiso_hw import Governor
g = Governor(logical={"escalation_threshold": 0.8}, physical={}, provider="auto",
             profiles=["profiles/eu-ai-act-high-risk.json"])   # tighten-only, id bound into attestation
g.step(tokens=500, tool_calls=1)          # "ok" | "escalated" | "released" | "locked"
for ev in g.to_iaiso_events():            # into any sink of the iaiso Python SDK
    sink.emit(ev)
```

`provider="auto"` means perf. Where perf is denied it raises instead of falling back to the timer, which has no
work counters and could never add pressure; ask for `"timer"` explicitly if that is what you want.

`make test-python` runs 60 random step sequences through both the C engine and the iaiso Python reference and
requires identical outcomes, lifecycles and pressures (within 1e-9).

**Fleet.** `python/iaiso_hw/fabric.py` builds a SmartFabric node fingerprint from a `Governor`: provider kind,
config and canonical text come from the governor, never from the caller. `layer0_caps.hardware_attested` is
true, and layer 0 appears in `enforced_layers`, only when the provider is `measured` and a CCA token's challenge
recomputes from this node's canonical config and nonce. Setting the flag by hand fails `FAB-I-006`; the tests check
both directions with `sf-smartfabric conformance`.

**Organisation and jurisdiction.** `profiles/*.json` compose with `iaiso_profile_tighten`, which can only tighten:
lower thresholds, higher coefficients, less dissipation, smaller caps and budgets, longer retention. A property
test checks 2,000 random pairs. The EU AI Act and ISO/IEC 42001 profiles follow the IAIso compliance skills; the
CRA and NIS2 profiles are drafts whose references are not in the evidence corpus. None of them is legal advice.

## License

Apache-2.0, like the rest of IAIso.
