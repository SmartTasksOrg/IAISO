# IAIso hardware matrix

A platform is **validated** only by a verified fleet result from a real machine. The Control Center checks the
result's signature before storing it. Regenerate this table with
`python -m control_center.fleet_lab matrix` and bring it in through a STAPP. CI never writes it.

## Verified fleet results

| Machine | CPU | Virtualised | Jobs (verified, all passed) | Layer 0 measured here | Date (UTC) |
|---|---|---|---|---|---|
| battle sandbox ([evidence](../evidence/fleet/2026-12-10-battle-sandbox/)) | Intel Xeon (KVM guest) | yes, `KVMKVMKVM` | iaiso-arm-gates (13/13, 107/107), iaiso-arm-probe (recorded under the 0.3.x ids), iaiso-gpu-probe, iaiso-energy-calibration, iaiso-integrations-tests (244 at commit `71d5fa6`; 269 in the release) | monotonic clock only: no perf, RAPL, GPU or energy source in the guest | 2026-12-10 |

The sandbox row proves the fleet path itself: a real agent, pairing, signing, allowlisted jobs and verification.
It validates no hardware provider.

## Pending: the maintainers' machines

| Machine | Run these jobs | What they will validate |
|---|---|---|
| Threadripper workstation (Windows) | `iaiso-hw-windows-kit`, `iaiso-hw-probe`, `iaiso-energy-calibration`, `iaiso-gpu-probe` | Windows build on real Windows, wincycles, EMI availability and access rights on AMD Zen, BCryptGenRandom, the PowerShell runner |
| RTX A4500 host | `iaiso-gpu-probe` (+ `iaiso-integrations-tests`) | NVML energy counter, per-process attribution, `measured` trust label |
| Quadro RTX 8000 host | `iaiso-gpu-probe` | as above (Turing) |
| RTX 3090 host | `iaiso-gpu-probe` | as above (Ampere, 1 s averaged power) |
| GTX 1080 Ti host | `iaiso-gpu-probe` | Pascal without the energy counter: `estimated` energy from power |
| Intel PC (Ubuntu) | `iaiso-hw-gates`, `iaiso-hw-probe`, `iaiso-energy-calibration` | perf (Intel has no generic backend-stall event), RAPL, joules per gigacycle |
| AMD PC (Ubuntu) | `iaiso-hw-gates`, `iaiso-hw-probe`, `iaiso-energy-calibration` | perf and RAPL on Zen |
| Any Radeon host with ROCm | `iaiso-gpu-probe` | AMD SMI energy (currently unvalidated) |

Manual runs on the Threadripper 3970X (Windows, kit runner, 2026-12-10). They are not signed fleet results, so the row
above stays pending. Both passed 107/107 and every unit test. The first read about 182 W (EMI) and 119 W (NVML) and
found two defects, both fixed in the PR #65 follow-up: the Hyper-V root partition (VBS on) was labelled a VM, and
`test_win` read the EMI provider name after closing the provider. The second, after the fixes, recorded EMI 167.0 W and
NVML 115.1 W (probe snapshots) and the host as `hyperv-root`; its output is in
[`evidence/manual/2026-12-10-threadripper-3970x/`](../evidence/manual/2026-12-10-threadripper-3970x/README.md).

## Earlier evidence

- Raspberry Pi 3, 4 and 5: native 107/107, `perf` measured (battle 2, [`evidence/silicon/`](../evidence/silicon/)).
- aarch64 under QEMU: 107/107 (emulated).
