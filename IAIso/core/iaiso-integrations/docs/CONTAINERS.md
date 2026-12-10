# Containers, virtual machines and Kubernetes (0.2.0)

Battle 3, round 6 (decisions K8S-D01, K8S-D02). Everything here only reads. Nothing changes a cgroup, a Job Object,
a VM or a cluster.

## What a reading means where it runs

| Where | Work counter | CPU energy | NVIDIA | AMD GPU | Label to expect |
|---|---|---|---|---|---|
| Bare metal Linux | perf | RAPL (powercap) | NVML | AMD SMI | `measured` |
| Bare metal Windows | wincycles | EMI (if the platform publishes it) | nvml.dll | not built (ADLX) | `measured` |
| Docker / Podman on Linux | perf if `perf_event_paranoid` and seccomp allow it (often not) | RAPL only if `/sys/class/powercap` is mounted and readable | NVML with the NVIDIA Container Toolkit (`--gpus`) | AMD SMI with `/dev/kfd` and `/dev/dri` passed through | `measured`, but energy is the **host's** (AT15) |
| KVM / Hyper-V / VMware guest | virtualised PMU, often absent | usually absent | NVML on a passed-through GPU; vGPU reports per vGPU | AMD SMI has no energy counter in guests | `measured` from the hypervisor's view; the probe prints `hypervisor` |
| WSL2 | perf usually absent | absent | NVML through the WSL driver | not supported | as above, `wsl: true` |
| Kubernetes pod | as for containers | as for containers | use DCGM exporter (below) | AMD device plugin + AMD SMI | per-pod energy from DCGM only when a GPU has one pod |

`iaiso_hw_hypervisor` (C) appears in every probe and calibrate result. `containment.platform_facts()` (container,
VM, WSL, Kubernetes) appears in every `iaiso-gpu probe` result. Both can feed the SmartFabric fingerprint
(`fabric.platform_posture`). That
fingerprint is descriptive: virtualisation never raises or lowers attestation.

## Signals for the governor

```python
from iaiso_integrations.containment import CgroupV2, cgroup_check, DcgmMonitor, drm_clients, gpu_allocations
cg = CgroupV2(signals=signals)                      # this process's cgroup v2 (cgroup v1 is refused, not guessed)
gov.checks.append(cgroup_check(cg))                 # throttling and memory risk; a new OOM kill asks a person
dcgm = DcgmMonitor("http://10.0.0.5:9400/metrics", signals=signals)   # dcgm-exporter, LAN only
```

- **cgroup v2.** Finds the v2 hierarchy on unified hosts and under `/sys/fs/cgroup/unified` on hybrid ones. Reads `cpu.max`, `cpu.stat`, `memory.current`/`max`/`events`, `pids`. Parsing is strict: a
  malformed file raises, it is never read as "no pressure".
- **DRM fdinfo.** Per-process GPU engine time for amdgpu, i915, xe and other drivers that implement
  `drm-usage-stats`. Clients are de-duplicated by (pdev, client id). Processes of other users are skipped and
  counted. The NVIDIA proprietary driver does not publish it: use NVML.
- **Windows Job Objects.** `job_info()` reads CPU time and the CPU rate cap of the job this process runs in. Not
  executed on Windows during the battle.
- **DCGM exporter.** Reads both metric generations (`*_ENERGY_JOULES_TOTAL`, `*_BOARD_POWER_WATTS`, `*_RATIO` and
  the older `TOTAL_ENERGY_CONSUMPTION` mJ, `POWER_USAGE`, `GPU_UTIL` %). Per-pod energy comes from the exporter's
  pod labels. A GPU shared by several pods credits nothing and is listed in `shared`. A driver reload
  re-baselines.
- **Kubernetes.** `gpu_allocations(kubectl_json)` gives `nvidia.com/gpu` (and MIG slices), `amd.com/gpu` and
  `gpu.intel.com/*` per pod, using Kubernetes' rule: the larger of the biggest init container and the sum of the
  app containers. It reads the JSON you give it and never contacts the cluster.

## Hyper-V, KVM and Docker notes for the fleet

- To validate EMI or RAPL, run the fleet jobs on the host, not in a guest. A guest result is still useful, but it
  documents the guest.
- Docker on Windows (WSL2 backend) is a Linux VM: Windows providers (wincycles, EMI) are not visible inside it.
- The GPU actuator should not be used from inside containers. Power limits are host-wide, and the NVIDIA Container
  Toolkit does not grant the permission by default.

## Not proven

- No real cluster, DCGM exporter, container runtime or hypervisor was used other than this battle's own KVM guest.
  That guest is a hybrid cgroup host, and its v2 hierarchy was read live; only `usage_usec` exists there. Fixtures follow the pinned
  `cgroup-v2.rst`, `drm-usage-stats.rst` and dcgm-exporter `default-counters.csv`.
