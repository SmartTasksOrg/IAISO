# IAIso hardware matrix

A platform is **validated** only by a verified fleet result from a real machine. The Control Center checks the
result's signature before storing it. Regenerate this table with
`python -m control_center.fleet_lab matrix` and bring it in through a STAPP. CI never writes it.

## Verified fleet results

| Machine | CPU | Virtualised | Jobs (verified, all passed) | Layer 0 measured here | Date (UTC) |
|---|---|---|---|---|---|
| battle sandbox ([evidence](../evidence/fleet/2026-12-10-battle-sandbox/)) | Intel Xeon (KVM guest) | yes, `KVMKVMKVM` | iaiso-arm-gates (13/13, 107/107), iaiso-arm-probe, iaiso-gpu-probe, iaiso-energy-calibration, iaiso-integrations-tests (244 at commit `71d5fa6`; 269 in the release) | monotonic clock only: no perf, RAPL, GPU or energy source in the guest | 2026-12-10 |

The sandbox row proves the fleet path itself: a real agent, pairing, signing, allowlisted jobs and verification.
It validates no hardware provider.

## Pending: the maintainers' machines

| Machine | Run these jobs | What they will validate |
|---|---|---|
| Threadripper workstation (Windows) | `iaiso-arm-windows-kit`, `iaiso-arm-probe`, `iaiso-energy-calibration`, `iaiso-gpu-probe` | Windows build on real Windows, wincycles, EMI availability and access rights on AMD Zen, BCryptGenRandom, the PowerShell runner |
| RTX A4500 host | `iaiso-gpu-probe` (+ `iaiso-integrations-tests`) | NVML energy counter, per-process attribution, `measured` trust label |
| Quadro RTX 8000 host | `iaiso-gpu-probe` | as above (Turing) |
| RTX 3090 host | `iaiso-gpu-probe` | as above (Ampere, 1 s averaged power) |
| GTX 1080 Ti host | `iaiso-gpu-probe` | Pascal without the energy counter: `estimated` energy from power |
| Intel PC (Ubuntu) | `iaiso-arm-gates`, `iaiso-arm-probe`, `iaiso-energy-calibration` | perf (Intel has no generic backend-stall event), RAPL, joules per gigacycle |
| AMD PC (Ubuntu) | `iaiso-arm-gates`, `iaiso-arm-probe`, `iaiso-energy-calibration` | perf and RAPL on Zen |
| Any Radeon host with ROCm | `iaiso-gpu-probe` | AMD SMI energy (currently unvalidated) |

First manual run on the Threadripper 3970X (Windows, kit runner, 2026-12-10). This is not a signed fleet result, so
the row above stays pending. Conformance 107/107; `test_core`, `test_profile`, `test_win` and `test_amd` passed; EMI
measured (v2 device, 1 package channel, about 182 W under load), NVML measured (about 119 W), wincycles counting. It
found two defects, both fixed in the PR #65 follow-up: the Hyper-V root partition (VBS on) was labelled a VM, and
`test_win` read the EMI provider name after closing the provider.

## Earlier evidence

- Raspberry Pi 3, 4 and 5: native 107/107, `perf` measured (battle 2, [`evidence/silicon/`](../evidence/silicon/)).
- aarch64 under QEMU: 107/107 (emulated).
