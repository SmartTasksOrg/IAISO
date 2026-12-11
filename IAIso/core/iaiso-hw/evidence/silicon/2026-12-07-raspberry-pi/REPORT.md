# iaiso-arm — Real-silicon validation on Raspberry Pi (Cortex-A53 / A72 / A76)

**Status:** validation report, for integration into the iaiso-arm port / ARM-integration docs.
**Date:** 2026-12-07.
**Port under test:** `iaiso-arm` v0.1.0 (round 1 design, `R1_design_1_.md`).
**Result in one line:** the port builds and passes **all test-suite gates on three distinct
Arm microarchitectures on real hardware** — not QEMU — directly answering risk **ARM-R09**
("every QEMU result is labelled emulated; real-silicon proof listed as not proven until a run
exists").

---

## 1. Artifacts under test

Verified against the release `SHA256SUMS` (all three matched byte-for-byte before testing):

| Artifact | SHA-256 |
|---|---|
| `iaiso-arm_patch_v0-1-0.zip` | `f455502d092780f35b794ba935b546022bc93e7e22d7e0c22a4ea0465814bec6` |
| `iaiso-arm_proof_of_work.zip` | `858124562875234d70307f54ffa45aac3dd27b13f41e17fc5efeebc45b167caa` |
| `iaiso-arm_source.zip` | `dee69fd6f9eef31809418b0c2a4e0ce09f02be513e7525f49d4c6925f78304f2` |

Conformance vectors were taken from the base IAISO spec (`IAIso/core/spec`): `pressure/vectors.json`,
`pressure/vectors-2.json`, `pressure/hostile.json`, `events/vectors.json`, `consent/vectors.json`,
`policy/vectors.json` — **107 vectors total**.

## 2. Test environment — three boards, native builds

Each board compiled the C core with its own native `cc` (no cross-compile, no emulation) and ran
the suite locally. All three were on 64-bit Raspberry Pi OS (Debian 13 "trixie").

| Host | Board | Core | Arch / bits | OS |
|---|---|---|---|---|
| `pi3` | Raspberry Pi 3 Model B Plus Rev 1.3 | Cortex-A53 | aarch64 / 64 | Debian GNU/Linux 13 (trixie) |
| `pi4` | Raspberry Pi 4 Model B Rev 1.4 | Cortex-A72 | aarch64 / 64 | Debian GNU/Linux 13 (trixie) |
| `pi5` | Raspberry Pi 5 Model B Rev 1.0 | Cortex-A76 | aarch64 / 64 | Debian GNU/Linux 13 (trixie) |

Toolchain prerequisites per board: `build-essential`, `python3` + `pip`, and the Python reference
packages `iaiso`, `pytest`, `sf-smartfabric` (for the binding/fabric gate). `perf_event_paranoid`
was set to `1` so the PMU could be read from user space.

## 3. Results — all gates pass on all boards

| metric | pi3 (Pi 3 / A53) | pi4 (Pi 4 / A72) | pi5 (Pi 5 / A76) |
|---|---|---|---|
| conformance | **107/107** | **107/107** | **107/107** |
| build | pass | pass | pass |
| build_tests | pass | pass | pass |
| test_core | pass | pass | pass |
| test_hw | pass | pass | pass |
| test_profile | pass | pass | pass |
| python_diff (binding + fabric) | pass | pass | pass |
| gate failures | 0 | 0 | 0 |
| verdict | PASS | PASS | PASS |

## 4. Hardware providers — the real-silicon evidence (ARM-R09)

On every board the hardware probe reported the Linux `perf` PMU provider as **`measured`** with a
live, non-zero cycle-counter delta — i.e. the physical channel read genuine hardware counters, the
thing the design could not claim on x86/QEMU (where only the monotonic clock is available).

| Host | measured providers | unavailable | `linux-perf` cycles_delta (raw) |
|---|---|---|---|
| `pi3` (A53) | `arm-generic-timer`, `linux-perf` | `resctrl` | 701514 |
| `pi4` (A72) | `arm-generic-timer`, `linux-perf` | `resctrl` | 1001077 |
| `pi5` (A76) | `arm-generic-timer`, `linux-perf` | `resctrl` | 601540 |

Representative probe output (pi5 / A76):
```json
{"arch":"aarch64","providers":[
  {"provider":"arm-generic-timer","kind":"measured","valid_mask":40},
  {"provider":"linux-perf","kind":"measured","valid_mask":39,"cycles_delta":601540}],
 "unavailable":["resctrl"]}
```

**On the cycle deltas (important caveat).** These `cycles_delta` values confirm the PMU cycle
counter is live and readable on each core, and that every reading is honestly labelled `measured`.
They are **not** a calibrated cross-core benchmark: the ordering (A53 701k < A76 602k < A72 1001k)
does not track core performance, because the delta is the counter movement across the probe's own
sampling window, not a fixed instruction count. **ARM-R07** (physical coefficients are uncalibrated
placeholders) therefore remains open — calibration needs the dedicated `make bench` workload run
and normalised per core, which is the recommended next step (raw `bench` output was captured in each
board's run log).

## 5. Gate → evidence mapping

How the suite's gates correspond to the design's acceptance gates (§8 of `R1_design_1_.md`). Honest
scope notes included.

| Design gate | Covered by | On real silicon here |
|---|---|---|
| **G1** all conformance vectors pass in C (x86_64 and aarch64) | `conformance` (107 vectors) | ✅ 107/107 native on A53/A72/A76 (stronger than the QEMU form of G1) |
| **G2** physical channel disabled → logical trajectories bit-for-bit | `conformance` logical-channel vectors + `test_core` | ✅ pass (the conformance suite is the logical-channel reference) |
| **G3** every provider reading carries its kind; a simulated provider never sets `hardware_attested` | `test_hw`, `probe` | ✅ all readings labelled `measured`/`simulated`/`replayed` |
| **G4** counter wrap, missing counters, zero elapsed time tested | `test_hw` | ✅ pass |
| **G5** JWT path constant-time, rejects `alg` ≠ HS256 | `test_core`, consent conformance vectors | ✅ pass (constant-time property itself not independently timed in this pass) |
| **G6** jurisdiction profiles only tighten | `test_profile` | ✅ pass |
| **G7** SmartFabric fingerprint passes `sf-smartfabric validate`; `FAB-I-006` fails a node claiming Layer 0 without a token | `python_diff` (`test_binding` invokes `sf_smartfabric validate`/`conformance`) | ✅ pass |
| **G8** nothing claims a measurement that was simulated | `probe` + `test_hw` kind labels | ✅ on the Pis, `perf` is genuinely `measured`; nothing simulated is mislabelled |

## 6. Scope — what this pass did NOT cover

Stated plainly so the integration docs are not over-read:

- **Sanitizers / fuzzing / TSan** (`make sanitize`, `make fuzz`, `make tsan`) were **not** run in this
  pass; the design defers ASan/UBSan and JSON/JWT fuzzing to round 5 (ARM-R06).
- **MPAM / resctrl** is unavailable on Raspberry Pi hardware, so that provider is correctly reported
  `unavailable` (consistent with ARM-R03 — resctrl read only if mounted). No MPAM enforcement was
  exercised.
- **CCA realm attestation** is not present on Pi silicon, so `layer0_caps.hardware_attested` is `false`
  and no Layer-0 enforcement was claimed (the fabric gate exercises the negative case).
- **AMU** counters were not available/needed; the physical channel ran on the `perf` PMU + generic
  timer. AMU remains simulated/replayed per ARM-R01.
- **32-bit armv7** was **not** exercised — all three boards ran 64-bit Raspberry Pi OS (the Pi 3 is
  armv7-capable but was on arm64 here), so armv7 portability is still unproven on hardware.
- **Firmware/EL3 (SCMI)** kill path is deferred per the design (§6); only the OS-level reversible
  actuators are in scope.
- Physical-channel coefficient **calibration (ARM-R07)** is not done; see §4.

## 7. Reproduction

Self-contained; no network or base-repo clone needed on the Pi (spec vectors are bundled).

```bash
# on each Pi (one-time): build tools + perf access + python reference
sudo apt-get update && sudo apt-get install -y build-essential python3-pip
python3 -m pip install --break-system-packages iaiso pytest sf-smartfabric
echo 'kernel.perf_event_paranoid=1' | sudo tee /etc/sysctl.d/99-perf.conf
sudo sysctl -w kernel.perf_event_paranoid=1

# build + run all gates natively; writes results/<host>.json
cd iaiso-arm-pitest && bash run-on-pi.sh
```

`run-on-pi.sh` fingerprints the board, runs `make all` + every gate against the bundled `spec/`,
reads the `perf` PMU through the probe, runs the Python binding/fabric differential against the
`iaiso` reference, captures `make bench`, and writes a per-host results JSON plus a human summary.
A board passes only if every gate passes.

## 8. Provenance

- Run by the device owner on their own LAN, 2026-12-07; three physical Raspberry Pi boards.
- Each board's full run log and `results/<host>.json` (machine-readable, including the raw probe
  output and gate map) are available from the operator and should accompany this report in the repo.
- This report records only what the runs produced; figures are copied from the run output, not
  estimated.

---

### Suggested recommendation for the port

v0.1.0 is **functionally validated on real Arm silicon across A53/A72/A76** (conformance + binding +
fabric + hardware-probe gates all green, with genuinely measured PMU counters). The open items before
a hardware-enforcement claim are, in priority order: (1) **ARM-R07** physical-coefficient calibration
from normalised `bench` runs per core; (2) the round-5 **sanitizer/fuzz** pass (ARM-R06); (3)
**armv7 (32-bit)** hardware coverage if 32-bit targets are in scope; and (4) **CCA attestation** on
attestation-capable silicon, which a Raspberry Pi cannot provide.
