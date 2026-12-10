# Changelog

## 0.2.0 (experimental)

- Round 6 hardening (battle 2): HW-D04 replay traces and sysfs/resctrl counters accept only strict decimals (signs,
  spaces, junk, overflow and extra columns were accepted, and "-1" read as 2^64-1); a comment line of any length is
  skipped. New libFuzzer target `fuzz_replay` in `make fuzz`. HW-D05: the CRLF case is now written by the test,
  because `.gitattributes` normalised the fixture to LF.
- Round 7 verifier: HW-D06 replay traces refuse a valid_mask outside the 7 defined bits (it was masked) and NUL
  bytes; sysfs and resctrl counters must be digits plus at most one newline ("123\0junk" and trailing spaces were
  accepted); hwmon temperatures use the same strict reader. HW-D07: a 7-column line claiming energy is refused (it was
  cleared), and the reader keeps at most 512 bytes of a line, so a comment of any length is skipped in bounded memory.
- Round 7: REL-D01 `IAISO_ARM_VERSION` / `iaiso_capi_version()` report 0.2.0 (they still said 0.1.0 after the ABI
  grew); `test_binding` checks it.
- 0.2.0 Layer 0 beyond Arm (battle 2, round 2): energy counter (`IAISO_HW_ENERGY`, microjoules) and `c_energy`
  weight in the physical work unit; providers `rapl` (powercap, wraparound, no double counting of sub-zones, MMIO
  and psys), `nvml` (dlopen, all GPUs or one), `combo` (up to 4) and `auto+energy`; hwmon temperature as metadata
  (`IAISO_HW_TEMP`); signature adds watts and instructions per joule; replay traces take an optional energy column;
  the probe reports RAPL, NVML and the hottest sensor with the reason each is missing. ABI: `iaiso_hw_snapshot`,
  `iaiso_hw_weights` and `iaiso_hw_signature` grew fields at their ends; rebuild bindings. Links with `-ldl`.
  Tests: `test_energy` (fixture sysfs trees, stub NVML, rerun as `nobody` to cover the permission-denied path) and
  5 binding tests.
- Round 2 review fixes: HW-D01 an NVML library is labelled `measured` only if root-owned and not writable by others
  (impostor-library test); HW-D02 and HW-D03 documented as threats AT16 (multiple RAPL wraps) and AT15 (host-wide
  energy, noisy neighbour).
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
