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

## Not yet in evidence

- The per-host `results/<host>.json` files, run logs, `make bench` output and `run-on-pi.sh` are not in the repo.
  Until they are, the figures above are the operator's report, checked for consistency, not re-verifiable data.
- Versions of the PyPI packages used on the boards (`iaiso`, `sf-smartfabric`, `pytest`) are not recorded; the
  build's differential test used `iaiso` 0.4.1.
- Which tree the boards built is stated by zip checksum only. The expected source tree is
  `58a62ed1acb600240ad1deb8276a628f7f2e1ebc` (arm-port at STAPP-IAISO-ARM-VERIFY-FIXES).
- Whether `python/tests/test_r4_review.py` ran with perf available (it is the test where the Python `Governor`
  picks `linux-perf` through `provider="auto"`) is not stated. If it did, the governor drove the physical channel
  from real counters; if not, only the probe read them.

## What changes in the release gates

- G1 gains a native-silicon row: 107/107 on Cortex-A53, A72 and A76 (operator-reported).
- G3 and G8: `measured` labels observed on real Arm hardware for `arm-generic-timer` and `linux-perf`.
- "Not proven" no longer says no Raspberry Pi run exists. Still not proven: Neoverse-class silicon, MPAM, CCA,
  calibration (ARM-R07), sanitizers on Arm, armv7.
