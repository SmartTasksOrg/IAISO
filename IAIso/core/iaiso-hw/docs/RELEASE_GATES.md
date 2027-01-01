# iaiso-hw release gates (0.1.0, extended for 0.2.0)

Every row is a command and its measured result from the sprint battle's proof of work. "Not proven" lists what no
run has shown.

| Gate | Command | Result |
|---|---|---|
| G1 spec vectors, x86_64 | `make test` | 190/190 locally (battle 4: 107 + 83 gauge vectors); 107/107 in CI at 0.4.0; the 190 are not yet run in CI (CI runs on pull requests, so the first run comes with this branch's PR) |
| G1 spec vectors, aarch64 | `make test-qemu` | 190/190 locally (battle 4; QEMU user mode: emulated); 107/107 in CI at 0.4.0 |
| G1 spec vectors, Arm silicon | native `make` on Raspberry Pi 3, 4 and 5 | 107/107 on Cortex-A53, A72 and A76 (operator run 2026-12-07, see `evidence/silicon/2026-12-07-raspberry-pi/`); the 83 gauge vectors have not run on the boards yet |
| G2 Layer 0 off equals the spec engine | `test_hw` G2 | identical event streams over 16 steps |
| G3 labels | `test_hw` G3, `test_binding` | every physical event labelled; QEMU labelled `emulated` |
| G4 counter edges | `test_hw` G4 | wrap, missing counter and zero elapsed covered |
| G5 JWT | `test_core`, fuzz | `none`, tampered signatures, keys under 256 bits, `alg` with an embedded NUL and out-of-range leeway rejected; constant-time compare |
| G6 tighten-only | `test_profile` | 2,000 random pairs, no loosening; composed id names every profile or is refused (ARM-D14, found from the Pi logs) |
| G7 fingerprint | `test_binding` | validates; hand-set Layer 0 fails FAB-I-006; with a gauge summary (battle 4) still validates and never sets `hardware_attested` |
| GA1 Pressure Gauge (battle 4) | `make test` (conformance `gauge`), `make sanitize`, `make test-qemu`, `make windows` | 83/83 gauge vectors in C on x86_64, aarch64 QEMU and under ASan/UBSan, the same 83 in Python (`iaiso.gauge`), locally in battle 4; `gauge.c` cross-builds for Windows (not run on Windows yet) |
| GA2 JSON strings with U+0000 (battle 4, B4-SEC-D01) | `test_core` | re-serialised strings and consent metadata keep embedded NULs (`\u0000`); failed before the fix |
| HW1 energy providers (0.2.0) | `test_energy`, `test_energy_binding` | RAPL sum, wrap, double-count traps, backwards fail, EACCES as `nobody`; NVML stub (all/one GPU, old driver, missing driver, backwards); combo labels and work units; provider loss locks; fixtures and stubs labelled `simulated`. No real RAPL or GPU in this build |
| HW2 strict counter parsing (0.2.0) | `test_hw` strict numbers, `make fuzz` (`fuzz_replay`) | negative, junk, space, overflow, 9-column, out-of-range valid_mask, energy-without-column and NUL traces refused (HW-D07); long comments and CRLF read; sysfs counters must be digits and one newline (HW-D04, HW-D06); fuzz_replay 844,392 runs in 120 s and 419,727 in 60 s with no finding (battle 2 round 6) |
| G8 no simulated measurement | `probe`, labels | perf/resctrl unavailable on the build machine and reported as such; on the three Pis `linux-perf` and `arm-generic-timer` read `measured` with live cycle counts and resctrl reported unavailable |
| Differential vs Python reference | `make test-python` | 60/60 sequences identical within 1e-9; gauge (battle 4 verifier): C and `iaiso.gauge` agree on 83 differential tests (seeded hostile readings and raw JSON text: invalid UTF-8, lone surrogates, out-of-range numbers; C's declared limits tested as such) and on a 20,000-reading campaign, 0 disagreements (campaign log in the battle-4 proof of work) |
| Memory safety | `make sanitize` | ASan/UBSan clean on conformance, test_core, test_hw, test_profile, test_energy |
| Fuzzing | `make fuzz` | parsers only: 2,921,078 runs in 180 s and 2,390,127 runs in 120 s; after the verifier fixes the target also signs each input so the claims path behind the MAC is fuzzed: 1,048,589 runs in 240 s. No crash or sanitizer report. Battle 4 adds `fuzz_gauge` (readings and aggregation input; output must be well-formed UTF-8 and parse back as JSON): 1,312,076 runs in a 120 s budget (121 s wall), clean (log in the battle-4 proof of work). Minutes, not days |
| Concurrency | `make tsan` | 16,000 concurrent verifications, no race reported |
| Performance | `make bench` | one x86_64 build machine, three runs: engine step 1.27 to 1.47 µs, governor step 2.65 to 2.91 µs, HS256 verify 2.79 to 3.61 µs (the independent verifier measured the upper values). Machine-specific, not a promise |
| Performance, Arm silicon | `make bench` on Raspberry Pi, two runs each | engine step: Pi 5 (A76) 2.51–2.52 µs, Pi 4 (A72) 5.27–5.44 µs, Pi 3 (A53) 11.87–13.53 µs; governor step 5.22–5.29 / 10.74–10.75 / 24.92–27.77 µs; HS256 verify 5.98–5.99 / 12.50–12.59 / 23.95–26.61 µs. Board-specific, not a promise |
| Performance (QEMU) | `make bench-qemu` | emulator speed, not an Arm core: not a performance claim |

## Continuous gates

From this change on, `.github/workflows/ci.yml` (job `arm-port`) runs these gates on every pull request on x86_64,
aarch64 under QEMU and a native GitHub Arm runner (`tools/ci_run.sh`). A row above changes only when a run's
artifact is added to `evidence/` through a STAPP; until the first native-runner run is added, its results are on
the run page only.

## Not proven

- Server-class Arm silicon: no Neoverse, Graviton, Axion or Grace run exists. The Raspberry Pi runs (Cortex-A53,
  A72, A76) are operator runs; per-host results, logs and the runner are in `evidence/silicon/2026-12-07-raspberry-pi/`.
- perf counters were read live on the Pis by `probe`; whether the governor's `auto` provider chose them there is
  not recorded, and `inherit` across agent threads is not shown. resctrl/MPAM monitors: no run (the Pi cores have no MPAM).
- Sanitizers, fuzzing and TSan on Arm silicon (they ran on x86_64 only); armv7 (32-bit) on hardware.
- CCA: no realm guest; the configfs-tsm fetch, its generation check and token verification have never run.
- RS256 consent (a spec MUST).
- Calibration of the physical coefficients (ARM-R07) and the value of the complexity signature (ARM-R08).
- Firmware or RTOS builds of the engine (needs newlib/picolibc).
- CRA, NIS2 and EU AI Act retention references in the profiles (not in the evidence corpus; not legal advice).
