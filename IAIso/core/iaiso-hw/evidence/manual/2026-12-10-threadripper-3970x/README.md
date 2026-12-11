# Manual run: AMD Ryzen Threadripper 3970X workstation, Windows, 2026-12-10

**What this is.** The operator's console output from one run of the Windows kit, transcribed byte for byte into
`probe.json` and `test_win_fleet.json`. It was run by hand, not through the fleet lab, so it is **not signed** and
does not make this machine "validated" in [HARDWARE_MATRIX.md](../../../docs/HARDWARE_MATRIX.md). Only a signed fleet
result does that. The kit's own result file (`iaiso-arm-windows-20261210T134552Z.json`) stayed on the machine.

**Build under test.** iaiso-arm 0.3.0 (the probe reports `"version":"0.3.0"`) with the PR #65 follow-up applied
(commits `d0397b4` and `bf6b768`). Kit integrity check: ok.

| Check | Result |
|---|---|
| Conformance vectors | 107/107 (pressure 20/20, pressure-v2 13/13, hostile 22/22, events 7/7, consent 23/23, policy 22/22) |
| test_core, test_profile, test_win, test_amd | ok, 0 failures each |
| CPU | AuthenticAMD, AMD Ryzen Threadripper 3970X 32-Core Processor |
| Hypervisor check | `hyperv-root`: the Windows host runs on Hyper-V (VBS), recognised as the physical machine |
| Providers measured | `qpc-timer`, `wincycles`, `emi(v2,1 channel)`, `nvml` |
| Providers unavailable | `perf`, `resctrl`, `rapl` (Linux only), `amdsmi` (Linux only) |

**Energy readings from the probe.** Each provider reads its counter twice, about 0.2 s apart; the average power is
the energy difference over the window. The probe does not run a fixed workload, so these are snapshots of the
machine's draw at that moment, not calibrated figures (see `iaiso-energy-calibration` in the fleet lab for that).

| Provider | Energy delta | Window | Average power |
|---|---|---|---|
| `emi(v2,1 channel)` (CPU package, Energy Meter Interface) | 33,561,510 µJ | 200,931,000 ns | 167.0 W |
| `nvml` (NVIDIA GPU energy counter) | 24,801,000 µJ | 215,405,400 ns | 115.1 W |

The NVIDIA GPU's model is not in the probe output. NVML's total-energy counter exists only on Volta or later GPUs,
so it was not the GTX 1080 Ti.

**Earlier run the same day.** The first run (result file `iaiso-arm-windows-20261210T123019Z.json`, before the PR #65
follow-up) also passed 107/107 and read about 182 W (EMI) and 119 W (NVML). It reported the host as a VM ("Microsoft
Hv") and printed a garbled EMI name. Those two defects were fixed in PR #65, and this run confirms both fixes. Its raw
output is not in this repository, so its figures are given as approximate.
