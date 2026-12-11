# Arm

**Status:** measured on real silicon (Raspberry Pi 3, 4 and 5); server-class Arm features are designed but not yet
shown on hardware. Experimental, `iaiso-hw 0.4.0`.

## Code

| What | Where |
|---|---|
| Generic timer (CNTVCT_EL0, CNTFRQ_EL0) and CPU identity (MIDR_EL1; implementer 0x00 = emulator) | [`src/arch/arm/arm_cpu.c`](../../src/arch/arm/arm_cpu.c) |
| Attestation binding: the governor's configuration bound into a CCA realm-token challenge | [`src/arch/arm/attest_cca.c`](../../src/arch/arm/attest_cca.c) |
| PMU counters through Linux perf (cycles, instructions, backend stalls) | [`src/os/linux/perf.c`](../../src/os/linux/perf.c) |
| MPAM memory-bandwidth monitoring through Linux resctrl | [`src/os/linux/resctrl.c`](../../src/os/linux/resctrl.c) |

## Tested in CI

| Job | What runs |
|---|---|
| `iaiso-hw (aarch64 native Arm runner)` | every gate natively on a GitHub Arm runner: every spec vector (107 at 0.4.0; 190 since battle 4, rerun on this branch), unit tests, Python binding |
| `iaiso-hw (aarch64 under QEMU (emulated))` | an aarch64 build under QEMU: every spec vector (190 locally since battle 4), test_core, test_hw, test_profile; every reading is labelled `emulated` (no binding, sanitizers, fuzzing, test_energy or test_amd) |

## Measured on real hardware

Raspberry Pi OS (Debian 13), native builds, 2026-12-07. Evidence: [`evidence/silicon/2026-12-07-raspberry-pi/`](../../evidence/silicon/2026-12-07-raspberry-pi/REPORT.md).

| Board | Core | Conformance | Providers measured | Engine step | Governor step | HS256 verify |
|---|---|---|---|---|---|---|
| Raspberry Pi 3 Model B+ | Cortex-A53 | 107/107 | arm-generic-timer, linux-perf | 11.9 µs | 24.9 µs | 24.0 µs |
| Raspberry Pi 4 Model B | Cortex-A72 | 107/107 | arm-generic-timer, linux-perf | 5.3 µs | 10.7 µs | 12.6 µs |
| Raspberry Pi 5 Model B | Cortex-A76 | 107/107 | arm-generic-timer, linux-perf | 2.5 µs | 5.3 µs | 6.0 µs |

Step times are from `make bench` on each board (`proof/<board>/make-bench.txt`). The governor step includes a Layer 0
read from the simulated provider (`tools/bench.c`), not a PMU read. The PMU cycle counter was live on every board; the probe's cycle deltas are not a cross-core benchmark.

## Not proven yet

- Server-class Arm (Neoverse) silicon.
- MPAM: resctrl was not mounted on the Pi boards, so the provider reported `unavailable`.
- AMU counters: simulated and replayed only.
- CCA attestation: no realm hardware; without a TSM provider the call fails and nothing is fabricated.
- Calibrated physical coefficients (risk ARM-R07).

## Run it

```
make -C IAIso/core/iaiso-hw test            # any Linux, native
make -C IAIso/core/iaiso-hw test-qemu       # aarch64 under QEMU from x86
bash IAIso/core/iaiso-hw/evidence/silicon/2026-12-07-raspberry-pi/run-on-pi.sh   # on a Pi: the full board run
```
