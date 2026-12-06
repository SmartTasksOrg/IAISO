# iaiso-arm 0.1.0 release gates

Every row is a command and its measured result from the sprint battle's proof of work. "Not proven" lists what no
run has shown.

| Gate | Command | Result |
|---|---|---|
| G1 spec vectors, x86_64 | `make test` | 107/107 |
| G1 spec vectors, aarch64 | `make test-qemu` | 107/107 (QEMU user mode: emulated) |
| G2 Layer 0 off equals the spec engine | `test_hw` G2 | identical event streams over 16 steps |
| G3 labels | `test_hw` G3, `test_binding` | every physical event labelled; QEMU labelled `emulated` |
| G4 counter edges | `test_hw` G4 | wrap, missing counter and zero elapsed covered |
| G5 JWT | `test_core`, fuzz | `none`, tampered signatures, keys under 256 bits, `alg` with an embedded NUL and out-of-range leeway rejected; constant-time compare |
| G6 tighten-only | `test_profile` | 2,000 random pairs, no loosening |
| G7 fingerprint | `test_binding` | validates; hand-set Layer 0 fails FAB-I-006 |
| G8 no simulated measurement | `probe`, labels | perf/resctrl unavailable on the build machine and reported as such |
| Differential vs Python reference | `make test-python` | 60/60 sequences identical within 1e-9 |
| Memory safety | `make sanitize` | ASan/UBSan clean on conformance, test_core, test_hw, test_profile |
| Fuzzing | `make fuzz` | parsers only: 2,921,078 runs in 180 s and 2,390,127 runs in 120 s; after the verifier fixes the target also signs each input so the claims path behind the MAC is fuzzed: 1,048,589 runs in 240 s. No crash or sanitizer report. Minutes, not days |
| Concurrency | `make tsan` | 16,000 concurrent verifications, no race reported |
| Performance | `make bench` | one x86_64 build machine, three runs: engine step 1.27 to 1.47 µs, governor step 2.65 to 2.91 µs, HS256 verify 2.79 to 3.61 µs (the independent verifier measured the upper values). Machine-specific, not a promise |
| Performance (QEMU) | `make bench-qemu` | emulator speed, not an Arm core: not a performance claim |

## Not proven

- Any reading from real Arm silicon: no Neoverse, Graviton, Axion, Grace or Raspberry Pi run exists.
- perf counters (`inherit`), resctrl/MPAM monitors: unavailable on the build machine.
- CCA: no realm guest; the configfs-tsm fetch, its generation check and token verification have never run.
- RS256 consent (a spec MUST).
- Calibration of the physical coefficients (ARM-R07) and the value of the complexity signature (ARM-R08).
- Firmware or RTOS builds of the engine (needs newlib/picolibc).
- CRA, NIS2 and EU AI Act retention references in the profiles (not in the evidence corpus; not legal advice).
