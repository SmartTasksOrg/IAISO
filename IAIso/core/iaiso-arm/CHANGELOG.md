# Changelog

## Unreleased

- CI: `tools/ci_run.sh` runs every gate (conformance, unit tests, Python differential, ASan/UBSan, TSan, fuzzing)
  plus the probe, the `provider="auto"` check and the benchmark, and writes `results.json` and a run summary. The
  new `arm-port` job in `.github/workflows/ci.yml` runs it on x86_64, aarch64 under QEMU and a native GitHub Arm
  runner, keeping the results as a 90-day artifact. CI never commits; results enter `evidence/` through a STAPP.
- Evidence: operator-run validation on Raspberry Pi 3, 4 and 5 (Cortex-A53, A72, A76, 64-bit Raspberry Pi OS):
  107/107 spec vectors natively, all test gates pass, `linux-perf` read as `measured`. Report kept as received with
  a review (`evidence/silicon/2026-12-07-raspberry-pi/`); release gates and README updated. No code change.
- Evidence: per-board results, logs, bench output, package versions and the runner added. Arm benchmarks recorded.
- Fix ARM-D14 (found from the Pi logs): `iaiso_profile_tighten` cut the composed profile id at 30 bytes per side and
  dropped profile names; it now names every profile whole or refuses. `test_profile` sorts the profile files so the
  order no longer depends on the filesystem. `test_hw` prints the timer's kind by name.

## 0.1.0 (experimental)

Built in a five-round governed sprint battle; every change landed as a STAPP (see the proof-of-work package).

- Core: pressure engine (1.x and 2.0), consent HS256, events, policy; 107/107 spec vectors on x86_64 and aarch64
  (QEMU). Round 2 fixes ARM-D01..D05 (tag cap, saturating totals, wall-clock timestamps, reentrant verify,
  freestanding scope).
- Layer 0: timer, perf, resctrl, simulated and replay providers with labels; dual-channel governor; fail-closed
  provider loss; CCA challenge binding and configfs-tsm fetch. Round 3 fixes ARM-D06..D08.
- Upper layers: flat C API, Python binding (differential test against the Python reference), SmartFabric fingerprint
  bound to attestation, tighten-only profiles. Round 4 fixes ARM-D09, D10, D12.
- Round 5 fix ARM-D13: the governor refuses providers without work counters (the timer); README example corrected.
- Independent verifier fixes: HS256 keys under 256 bits refused, `alg` and object keys with embedded NUL rejected,
  leeway bounded, CSPRNG secret generator added, fuzz target extended to the signed-claims path, sanitize target runs
  test_profile, release gates restated with run times and per-machine bench ranges.
- Hardening: libFuzzer, ASan/UBSan, TSan, micro-benchmark, threat model, quickstart.
