# Review of the 2026-12-07 Raspberry Pi silicon report

`REPORT.md` in this folder is the operator's report, kept as received except for one redaction made at the
operator's request: the board hostnames are replaced by `pi3`, `pi4` and `pi5`, and the home directory by
`/home/<user>`, here and in every file under this folder. Nothing else was changed. The SHA-256 values in this review
are of the files as received, before redaction (report `395f968ec7bbee49249d2dfc7c3528accf1dd9cd5a16bf10eaaa71ed7fe27c21`);
the operator keeps the originals. This file records what was checked
against the code, what was corrected, and what the report does not yet prove. Nothing here was re-run by the
reviewer: the reviewer has no access to the boards.

## Checked against the code

| Claim in the report | Check | Holds |
|---|---|---|
| Artifacts match the release checksums | `iaiso-arm_patch_v0-1-0.zip` SHA-256 equals the delivered file (`f455502d…bec6`) | yes |
| 107 vectors from six files | 20 pressure + 13 pressure 2.0 + 22 hostile + 7 events + 23 consent + 22 policy = 107, as `tests/conformance.c` counts them | yes |
| `linux-perf` `valid_mask` 39 on the Pi 5 | 39 = cycles (1) + instructions (2) + `STALL_BACKEND` (4) + timer (32): the ARMv8 common event 0x24 opened on Cortex-A76 | yes |
| `arm-generic-timer` `valid_mask` 40 | 40 = constant cycles (8) + timer (32) | yes |
| Readings labelled `measured` | `MIDR_EL1` implementer is Arm (0x41) on A53/A72/A76, not QEMU (0x00), so `measured` is the correct label (threat AT3) | yes |
| `resctrl` unavailable | Cortex-A53/A72/A76 have no MPAM; the provider refuses when resctrl is not mounted (ARM-R03) | yes |
| `hardware_attested` false | no CCA on these cores; `iaiso_attest_tsm_report` returns an error and never fabricates a token | yes |
| Gate IDs G1–G8 and risks ARM-R01/R03/R06/R07/R09 | match §7 and §8 of the round 1 design note | yes |

## Corrections

1. §4 orders the cycle deltas as "A53 701k < A76 602k < A72 1001k". By value the order is
   A76 601,540 < A53 701,514 < A72 1,001,077. The report's conclusion stands: the deltas show live counters,
   not relative core speed.
2. §6 says sanitizers and fuzzing are deferred to round 5. Round 5 ran them on the x86_64 build machine
   (see `docs/RELEASE_GATES.md`). What this pass did not do is run them on Arm silicon.

## Raw evidence (added in STAPP-IAISO-ARM-PI-FIXES)

`proof/<host>/` holds each board's `results/<host>.json`, run log, `make bench` output and `pip show` output, and
`run-on-pi.sh` is the operator's runner, all as received (zip SHA-256
`cb7469139d9436da0d37a61a203d77a2eeaf80d981e48f35fd3968d358b3d87e`). Checked against them:

- Every board: 107/107, all seven gates pass, `perf_event_paranoid` 1, `linux-perf` `valid_mask` 39 and
  `arm-generic-timer` `valid_mask` 40, both `measured`; resctrl unavailable.
- `iaiso` 0.4.1 and `sf-smartfabric` 0.5.1 on all three boards (Python 3.13), the same versions the build used.
- `run-on-pi.sh` runs the whole `python/tests` folder: 74 passed on each board, the same 74 as the build.
- The source tree the boards built is identified by the release zip checksum only; the runner does not record a
  git tree hash or a hash of its bundled `spec/` folder.

### Benchmarks (`make bench`, two runs per board: run log and `make-bench.txt`)

| Board | Core | engine step | governor step | HS256 verify |
|---|---|---|---|---|
| Pi 5 (`pi5`) | Cortex-A76 | 2.51–2.52 µs | 5.22–5.29 µs | 5.98–5.99 µs |
| Pi 4 (`pi4`) | Cortex-A72 | 5.27–5.44 µs | 10.74–10.75 µs | 12.50–12.59 µs |
| Pi 3 (`pi3`) | Cortex-A53 | 11.87–13.53 µs | 24.92–27.77 µs | 23.95–26.61 µs |

These are the first real Arm performance figures for the port. They order as the cores do (A76 < A72 < A53),
unlike the probe's cycle deltas. They are latency per call, not counter data, so they do not calibrate the
physical-channel coefficients (ARM-R07 stays open).

## Defect found from these logs: ARM-D14

`test_profile` printed a different composed profile id on each board, and each lost names:
`base+cra+eu-ai-act-high-risk+n+iso-42001` (Pi 3, Pi 5) and `base+nis2+iso-42001+cra+eu-ai-+org-default` (Pi 4).
`iaiso_profile_tighten` built the id with `"%.30s+%.30s"`, cutting each side at 30 bytes, and the test composed
the profiles in `readdir` order, which differs between filesystems. The x86_64 build log showed the same symptom
(`...+nis2++iso-42001`) and the reviewer missed it. Thresholds were unaffected (min/max composition is order-free);
the record of which profiles applied was wrong for C callers. The Python binding builds the id itself and was not
affected. Fix: the composed id names every profile whole or the composition is refused with a reason; the test
sorts the files and checks every id is present. Fail-before output is in the proof-of-work package.

## Still open

- Whether `test_r4_review.py::test_d09` took its perf branch on the boards: the test passes whether `auto` picks
  `linux-perf` or refuses, and the logs do not say which. One line on a board settles it:
  `python3 -c "from iaiso_arm import Governor; print(Governor(physical={}, provider='auto').provider_name)"`.
- The composed id buffer is 64 bytes; the five shipped profiles use 54. A sixth long profile id is now refused
  rather than truncated; raising the limit changes the C ABI and is left for a release.

## What changes in the release gates

- G1 gains a native-silicon row: 107/107 on Cortex-A53, A72 and A76 (operator-reported).
- G3 and G8: `measured` labels observed on real Arm hardware for `arm-generic-timer` and `linux-perf`.
- "Not proven" no longer says no Raspberry Pi run exists. Still not proven: Neoverse-class silicon, MPAM, CCA,
  calibration (ARM-R07), sanitizers on Arm, armv7.
