"""Containers, VMs and Kubernetes as governor signals (battle 3 round 6, decision K8S-D01). Read-only.

  cgroup      Linux cgroup v2 of this process (or a given cgroup directory): CPU throttling, memory pressure, OOM
              kills, pids. A container's limits become risk; a new OOM kill is an intervention point.
  drm         Linux DRM fdinfo (Documentation/gpu/drm-usage-stats.rst): per-process GPU engine time for drivers that
              implement it (amdgpu, i915, xe, msm, panfrost, ...). The NVIDIA proprietary driver does not; use NVML.
  winjob      Windows Job Objects: CPU accounting and the CPU rate cap of the job this process runs in.
  platform    Is this a container, a VM, WSL? Reported, never hidden: "measured" readings in a VM are the
              hypervisor's virtualised counters.
  dcgm        NVIDIA dcgm-exporter metrics with Kubernetes pod labels: per-pod GPU energy, power, temperature.
  k8s         GPU allocation per pod from `kubectl get pods -A -o json` (nvidia.com/gpu, amd.com/gpu, gpu.intel.com/*).
Nothing here changes a cgroup, a job object or a cluster."""
from .cgroup import CgroupReading, CgroupV2, cgroup_check
from .dcgm import DcgmMonitor, parse_series
from .drm import DrmClient, drm_clients
from .k8s import gpu_allocations
from .platform import platform_facts
from .winjob import JobInfo, job_info

__all__ = ["CgroupReading", "CgroupV2", "cgroup_check", "DcgmMonitor", "parse_series", "DrmClient", "drm_clients",
           "gpu_allocations", "platform_facts", "JobInfo", "job_info"]
