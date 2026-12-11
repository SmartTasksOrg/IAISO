# Platforms: what IAIso runs on, how it is tested, what has been measured

Checked on 2026-12-11. The CI results are for 0.4.0; the Raspberry Pi runs used 0.1.0 and the Threadripper run 0.3.0
(the same vectors). Every row links to its code, its tests and, where they exist, measurements from real hardware.
A platform counts as **validated** only when a signed fleet result from a real machine exists; none does yet. The
hardware layer is [`iaiso-hw`](iaiso-hw/) (C99; renamed from `iaiso-arm` in 0.4.0) and the Python integrations are
[`iaiso-integrations`](iaiso-integrations/).

## Support at a glance

| Platform | Code | Tested in public CI | Measured on real hardware | Guide |
|---|---|---|---|---|
| Arm (Raspberry Pi 3, 4, 5) | `iaiso-hw/src/arch/arm`, `src/os/linux` | native Arm runner and QEMU: every spec vector (175 since battle 4) | yes: three boards, PMU counters measured | [ARM.md](iaiso-hw/docs/platforms/ARM.md) |
| Arm server (Neoverse, MPAM, CCA) | same | designed, not run | no | [ARM.md](iaiso-hw/docs/platforms/ARM.md) |
| x86 Linux (Intel, AMD) | `iaiso-hw/src/arch/x86`, `src/os/linux` | x86_64: every spec vector (175), sanitizers, fuzzing | not on a physical host yet (signed run in a KVM guest) | [X86.md](iaiso-hw/docs/platforms/X86.md) |
| Windows x86_64 | `iaiso-hw/src/os/windows` | Visual Studio: every spec vector; kit cross-built | yes: one manual run, Threadripper 3970X | [WINDOWS.md](iaiso-hw/docs/platforms/WINDOWS.md) |
| NVIDIA GPUs | `iaiso-hw/src/gpu/nvidia`, `iaiso_integrations/gpu/nvidia` | stub library and simulated cards | yes: one GPU on the Threadripper, energy measured | [NVIDIA.md](iaiso-hw/docs/platforms/NVIDIA.md) |
| AMD GPUs | `iaiso-hw/src/gpu/amd`, `iaiso_integrations/gpu/amd` | stub library | no | [AMD.md](iaiso-hw/docs/platforms/AMD.md) |
| Containers, VMs, Kubernetes | `iaiso_integrations/containment` | fixtures (live reads in a KVM guest during battle 3, outside CI) | no | [CONTAINERS.md](iaiso-integrations/docs/CONTAINERS.md) |
| Local model servers (vLLM, llama.cpp) | `iaiso_integrations/inference` | recorded metrics | no | [GPU.md](iaiso-integrations/docs/GPU.md#inference-servers) |
| Broadcom SoCs (Raspberry Pi), broadband, set-top: Pressure Gauge | `iaiso_integrations/gauge/broadcom/soc.py`, `gauge/linux.py` | injected mailbox, fake trees | not yet (live check pending on the Pi boards) | [GAUGE.md](iaiso-integrations/docs/GAUGE.md) |
| Broadcom switches (SAI / SONiC): Pressure Gauge | `iaiso_integrations/gauge/broadcom/switch.py` | public SONiC sample databases | no | [GAUGE.md](iaiso-integrations/docs/GAUGE.md) |
| NICs, PCIe, MegaRAID, Emulex: Pressure Gauge | `iaiso_integrations/gauge/broadcom/io.py` | ABI formats, public storcli fixture, fake trees | no | [GAUGE.md](iaiso-integrations/docs/GAUGE.md) |
| AI accelerators (contract), vSphere: Pressure Gauge | `iaiso_integrations/gauge/accelerator.py`, `gauge/vmware.py` | simulated GPUs, govmomi-shaped samples | no | [GAUGE.md](iaiso-integrations/docs/GAUGE.md) |

## Measurements from real hardware

**Raspberry Pi, 2026-12-07** (native builds, Raspberry Pi OS; [evidence](iaiso-hw/evidence/silicon/2026-12-07-raspberry-pi/REPORT.md)).

| Board | Core | Conformance | Engine step | Governor step (simulated Layer 0 read) | HS256 verify |
|---|---|---|---|---|---|
| Pi 3 Model B+ | Cortex-A53 | 107/107 | 11.9 µs | 24.9 µs | 24.0 µs |
| Pi 4 Model B | Cortex-A72 | 107/107 | 5.3 µs | 10.7 µs | 12.6 µs |
| Pi 5 Model B | Cortex-A76 | 107/107 | 2.5 µs | 5.3 µs | 6.0 µs |

**AMD Ryzen Threadripper 3970X workstation, Windows, 2026-12-10** (manual run, unsigned; [evidence](iaiso-hw/evidence/manual/2026-12-10-threadripper-3970x/README.md)).

| Reading | Value |
|---|---|
| Conformance and unit tests | 107/107; test_core, test_profile, test_win, test_amd pass |
| CPU package energy (`emi`) | 167.0 W (33,561,510 µJ over 0.201 s; probe snapshot, no fixed workload) |
| NVIDIA GPU energy (`nvml`) | 115.1 W (24,801,000 µJ over 0.215 s; probe snapshot) |
| Hypervisor | Hyper-V root partition (VBS on) recognised as the physical host |

**Signed fleet run, 2026-12-10** ([evidence](iaiso-hw/evidence/fleet/2026-12-10-battle-sandbox/README.md)): the full fleet
path (pairing, signed requests, signed results) on an Intel Xeon KVM guest. It proves the fleet path, not a hardware
provider.

## Versions built and tested

| Component | Version | Where | Tested |
|---|---|---|---|
| Specification | 1.2 (with 2.0 pressure vectors and the Pressure Gauge 1.0) | [`spec/`](spec/) | 175 vectors (107 + 68 gauge) |
| `iaiso` (Python SDK) | 0.4.1 | [PyPI](https://pypi.org/project/iaiso/) | CI job `Python (2.0 + hostile vectors, fuzz, proxy, mutation)` |
| `iaiso-hw` (C99 hardware layer) | 0.4.0 | source | CI jobs `iaiso-hw (…)` on x86_64, native Arm, QEMU, Windows |
| `iaiso-integrations` | 0.3.0 | source | CI jobs `iaiso-integrations (main)` and `(crewai)` |
| Node.js, Go, Rust, Java, C#, PHP, Ruby SDKs | 0.4.x | source | CI jobs `node`, `Go SDK`, `rust`, `java`, `csharp`, `php-ruby` (all passing on PR #65) |
| Swift SDK | 0.4.1-draft | source | CI job `swift` (non-blocking; does not build on Linux yet) |
| Fleet lab (node agent) | 1.3.1 | SmartTasks harness | signed jobs; the 0.3.x job ids still accepted |

## Layout of the hardware layer

```
iaiso-hw/src/
  core/          pressure engine, consent, policy, JSON, crypto, governor; Layer 0 core (timer, combined, simulated, replayed)
  arch/arm/      generic timer and MIDR; CCA attestation binding
  arch/x86/      CPUID identity and VM check; RAPL package energy (Linux)
  os/linux/      perf counters, resctrl (MPAM / RDT), hwmon temperature
  os/windows/    wincycles, Energy Meter Interface, DLL trust rule
  gpu/nvidia/    NVML energy
  gpu/amd/       AMD SMI energy
```
