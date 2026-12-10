"""Where is this process running? (K8S-D02) Container, VM, WSL, Kubernetes: reported plainly so readings are not
mistaken for bare-metal measurements. Every fact names how it was found; nothing is inferred beyond that."""
from __future__ import annotations

import os
import platform as _pf
from pathlib import Path


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def platform_facts(root: str | Path = "/") -> dict:
    root = Path(root)
    facts: dict = {"os": _pf.system(), "release": _pf.release(), "container": None, "container_how": None,
                   "kubernetes": False, "wsl": False, "virtual_machine": None, "vm_how": None}
    if (root / ".dockerenv").exists():
        facts.update(container="docker", container_how="/.dockerenv")
    elif (root / "run/.containerenv").exists():
        facts.update(container="podman", container_how="/run/.containerenv")
    else:
        cg = _read(root / "proc/1/cgroup")
        for name in ("kubepods", "docker", "containerd", "crio", "libpod"):
            if name in cg:
                facts.update(container=name, container_how="/proc/1/cgroup")
                break
    if os.environ.get("KUBERNETES_SERVICE_HOST") or (root / "var/run/secrets/kubernetes.io").exists():
        facts["kubernetes"] = True
    osrel = _read(root / "proc/sys/kernel/osrelease").lower()
    if "microsoft" in osrel or "wsl" in osrel:
        facts["wsl"] = True
    vendor = _read(root / "sys/class/dmi/id/sys_vendor").strip()
    product = _read(root / "sys/class/dmi/id/product_name").strip()
    for needle, name in (("QEMU", "qemu/kvm"), ("KVM", "kvm"), ("VMware", "vmware"), ("VirtualBox", "virtualbox"),
                         ("Microsoft Corporation|Virtual Machine", "hyper-v"), ("Xen", "xen"), ("Amazon EC2", "aws"),
                         ("Google Compute Engine", "gce")):
        parts = needle.split("|")
        if parts[0] in vendor and (len(parts) == 1 or parts[1] in product):
            facts.update(virtual_machine=name, vm_how="/sys/class/dmi/id")
            break
    if facts["virtual_machine"] is None and "hypervisor" in _read(root / "proc/cpuinfo").split("flags", 1)[-1][:4000]:
        facts.update(virtual_machine="unknown hypervisor", vm_how="cpuinfo flag 'hypervisor'")
    return facts
