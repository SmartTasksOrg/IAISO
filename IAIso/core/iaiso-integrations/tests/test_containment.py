"""Battle 3 round 6 (K8S-D01/D02): containers, VMs, Kubernetes. Fixture trees and recorded metric text, plus one live
read of this machine's own cgroup and platform when they exist."""
import json
import sys
from pathlib import Path

import pytest

from conftest import FakeClock
from iaiso_integrations.containment import (CgroupV2, DcgmMonitor, cgroup_check, drm_clients, gpu_allocations,
                                            parse_series, platform_facts)
from iaiso_integrations.containment.cgroup import CgroupError
from iaiso_integrations.containment.dcgm import gpus_from
from iaiso_integrations.containment.drm import engine_busy_share, parse_fdinfo
from iaiso_integrations.containment.winjob import CPU_RATE_ENABLE, CPU_RATE_HARD_CAP, CPU_RATE_MIN_MAX, CPU_RATE_WEIGHT, decode_rate, job_info
from iaiso_integrations.core.actions import Action, Decision
from iaiso_integrations.core.governor import SignalWatch
from iaiso_integrations.inference import MetricsError


# ---------------------------------------------------------------- cgroup v2
def _cg(tmp_path, **files):
    d = tmp_path / "sys/fs/cgroup/kubepods/pod1"
    d.mkdir(parents=True)
    (d / "cgroup.controllers").write_text("cpu memory pids\n")
    defaults = {"cpu.max": "200000 100000\n", "cpu.stat": "usage_usec 100\nuser_usec 60\nsystem_usec 40\nnr_periods 10\nnr_throttled 0\nthrottled_usec 0\n",
                "memory.current": "100\n", "memory.max": "1000\n", "memory.events": "low 0\nhigh 0\nmax 0\noom 0\noom_kill 0\n",
                "pids.current": "5\n", "pids.max": "max\n"}
    defaults.update(files)
    for k, v in defaults.items():
        if v is not None:
            (d / k).write_text(v)
    proc = tmp_path / "proc_self_cgroup"
    proc.write_text("0::/kubepods/pod1\n")
    return d, proc


def test_cgroup_reads_limits(tmp_path):
    d, proc = _cg(tmp_path)
    cg = CgroupV2(root=tmp_path / "sys/fs/cgroup", proc_self_cgroup=proc)
    r = cg.read()
    assert (r.cpu_quota_cores, r.memory_max, r.pids_max, r.oom_kill, r.nr_periods) == (2.0, 1000, None, 0, 10)


def test_cgroup_check_throttling_memory_and_oom(tmp_path, make_gov):
    d, proc = _cg(tmp_path)
    clk = FakeClock()
    sig = SignalWatch(max_age_s=5.0, clock=clk)
    cg = CgroupV2(root=tmp_path / "sys/fs/cgroup", proc_self_cgroup=proc, signals=sig)
    gov = make_gov(verifier=False)
    gov.signals = sig
    gov.checks.append(cgroup_check(cg))
    act = lambda n: Action("tool.call", "x", "tool.x", "agent-1", {"n": n}, signal_prefix="cgroup")
    assert gov.evaluate(act(0)).decision == Decision.LOCKED            # never read: fail closed
    cg.read()
    assert gov.evaluate(act(1)).decision == Decision.ALLOW
    (d / "cpu.stat").write_text("usage_usec 900\nnr_periods 20\nnr_throttled 5\nthrottled_usec 50000\n")
    (d / "memory.current").write_text("950\n")
    (d / "memory.events").write_text("low 0\nhigh 0\nmax 3\noom 1\noom_kill 1\n")
    cg.read()
    v = gov.evaluate(act(2))
    assert v.decision == Decision.ESCALATE and "OOM kill" in v.reason and "throttled in 50%" in v.reason and "memory at 95%" in v.reason


@pytest.mark.parametrize("name,bad", [("cpu.stat", "usage_usec -1\n"), ("cpu.max", "lots 100000\n"),
                                      ("memory.current", "12 MB\n"), ("memory.events", "oom_kill\n")])
def test_cgroup_strict(tmp_path, name, bad):
    d, proc = _cg(tmp_path, **{name: bad})
    with pytest.raises(CgroupError, match="malformed"):
        CgroupV2(root=tmp_path / "sys/fs/cgroup", proc_self_cgroup=proc).read()


def test_cgroup_v1_and_traversal_refused(tmp_path):
    p = tmp_path / "c"
    p.write_text("12:cpu,cpuacct:/docker/abc\n")
    with pytest.raises(CgroupError, match="v1"):
        CgroupV2(root=tmp_path, proc_self_cgroup=p)
    p.write_text("0::/../../etc\n")
    with pytest.raises(CgroupError, match=r"\.\."):
        CgroupV2(root=tmp_path, proc_self_cgroup=p)


def test_hybrid_hierarchy_found_under_unified(tmp_path):
    """K8S-D03: hybrid hosts (Ubuntu 20.04, this battle's sandbox) mount cgroup v2 at /sys/fs/cgroup/unified."""
    d = tmp_path / "sys/fs/cgroup/unified/user.slice"
    d.mkdir(parents=True)
    (d / "cgroup.controllers").write_text("\n")                        # no controllers delegated to v2
    (tmp_path / "sys/fs/cgroup/cpu").mkdir()                            # v1 controllers live beside it
    p = tmp_path / "c"
    p.write_text("4:memory:/user.slice\n0::/user.slice\n")
    cg = CgroupV2(root=tmp_path / "sys/fs/cgroup", proc_self_cgroup=p)
    r = cg.read()
    assert cg.dir == d and r.cpu_quota_cores is None and r.usage_usec is None and r.memory_max is None


def test_live_cgroup_if_present():
    try:
        cg = CgroupV2()
    except CgroupError as e:
        pytest.skip(f"no cgroup v2 here: {e}")
    r = cg.read()
    assert r.path and (r.usage_usec is None or r.usage_usec >= 0)


# ---------------------------------------------------------------- DRM fdinfo
FD_AMD = "pos:\t0\nflags:\t02100002\ndrm-driver:\tamdgpu\ndrm-pdev:\t0000:03:00.0\ndrm-client-id:\t42\ndrm-engine-gfx:\t{gfx} ns\ndrm-engine-compute:\t{cmp} ns\ndrm-total-vram:\t2048 MiB\n"


def _proc(tmp_path, pid, fds):
    d = tmp_path / "proc" / str(pid) / "fdinfo"
    d.mkdir(parents=True, exist_ok=True)
    for i, t in enumerate(fds):
        (d / str(i)).write_text(t)


def test_drm_clients_dedupe_and_busy_share(tmp_path):
    _proc(tmp_path, 100, [FD_AMD.format(gfx=1000, cmp=0), FD_AMD.format(gfx=1000, cmp=0), "pos: 0\nflags: 0\n"])
    _proc(tmp_path, 200, [FD_AMD.replace("42", "43").format(gfx=0, cmp=0)])
    before, skipped = drm_clients(proc=tmp_path / "proc")
    assert len(before) == 2 and skipped == 0                            # the dup of client 42 counts once
    assert before[0].memory_bytes["vram"] == 2048 << 20
    _proc(tmp_path, 100, [FD_AMD.format(gfx=500_001_000, cmp=0)])
    _proc(tmp_path, 200, [FD_AMD.replace("42", "43").format(gfx=0, cmp=250_000_000)])
    after, _ = drm_clients(proc=tmp_path / "proc")
    share = engine_busy_share(before, after, 1_000_000_000)
    assert share[100] == pytest.approx(0.5) and share[200] == pytest.approx(0.25)


@pytest.mark.parametrize("order", ["sorted", "reversed"])
def test_drm_dedupe_independent_of_fd_order(tmp_path, monkeypatch, order):
    """PR #65: GitHub's ext4 listed the stale duplicate fd first and the share came out 0.0 instead of 0.5."""
    real = Path.iterdir

    def listing(self):
        items = sorted(real(self), key=lambda x: x.name)
        return iter(items[::-1] if order == "reversed" and self.name == "fdinfo" else items)
    monkeypatch.setattr(Path, "iterdir", listing)
    _proc(tmp_path, 100, [FD_AMD.format(gfx=1000, cmp=0), FD_AMD.format(gfx=1000, cmp=0)])
    before, _ = drm_clients(proc=tmp_path / "proc")
    (tmp_path / "proc" / "100" / "fdinfo" / "0").write_text(FD_AMD.format(gfx=500_001_000, cmp=0))   # fd 1 now stale
    after, _ = drm_clients(proc=tmp_path / "proc")
    assert len(after) == 1 and after[0].engine_ns["gfx"] == 500_001_000
    assert engine_busy_share(before, after, 1_000_000_000)[100] == pytest.approx(0.5)


def test_fdinfo_ignores_non_drm_and_bad_lines():
    assert parse_fdinfo("pos: 0\nflags: 0\n") is None
    d = parse_fdinfo("drm-driver: i915\ndrm-client-id: 7\ndrm-engine-render: -5 ns\ndrm-engine-video: 9 ns\n")
    assert d["engine_ns"] == {"video": 9}                               # a negative value is not read as a number


# ---------------------------------------------------------------- DCGM exporter
NEW = '''# HELP DCGM_FI_DEV_GPU_ENERGY_JOULES_TOTAL energy
DCGM_FI_DEV_GPU_ENERGY_JOULES_TOTAL{gpu="0",UUID="GPU-a",modelName="NVIDIA RTX A4500",Hostname="node1",container="vllm",namespace="ai",pod="vllm-0"} 1000.5
DCGM_FI_DEV_GPU_ENERGY_JOULES_TOTAL{gpu="1",UUID="GPU-b",modelName="NVIDIA GeForce RTX 3090",Hostname="node1",container="a",namespace="ai",pod="p1"} 50
DCGM_FI_DEV_GPU_ENERGY_JOULES_TOTAL{gpu="1",UUID="GPU-b",modelName="NVIDIA GeForce RTX 3090",Hostname="node1",container="b",namespace="ai",pod="p2"} 50
DCGM_FI_DEV_BOARD_POWER_WATTS{gpu="0",UUID="GPU-a",modelName="NVIDIA RTX A4500",Hostname="node1",container="vllm",namespace="ai",pod="vllm-0"} 150
DCGM_FI_DEV_GPU_TEMP_CELSIUS{gpu="0",UUID="GPU-a",modelName="NVIDIA RTX A4500",Hostname="node1",container="vllm",namespace="ai",pod="vllm-0"} 61
DCGM_FI_DEV_GPU_UTIL_RATIO{gpu="0",UUID="GPU-a",modelName="NVIDIA RTX A4500",Hostname="node1",container="vllm",namespace="ai",pod="vllm-0"} 0.9
'''
OLD = '''DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION{gpu="0",UUID="GPU-c",modelName="Quadro RTX 8000",Hostname="ws",container="",namespace="",pod=""} 500000
DCGM_FI_DEV_POWER_USAGE{gpu="0",UUID="GPU-c",modelName="Quadro RTX 8000",Hostname="ws",container="",namespace="",pod=""} 210.0
DCGM_FI_DEV_GPU_UTIL{gpu="0",UUID="GPU-c",modelName="Quadro RTX 8000",Hostname="ws",container="",namespace="",pod=""} 75
'''


def test_dcgm_both_generations_and_units():
    g = {x.uuid: x for x in gpus_from(parse_series(NEW))}
    assert g["GPU-a"].energy_j == 1000.5 and g["GPU-a"].power_w == 150 and g["GPU-a"].util == 0.9 and g["GPU-a"].pods == ["ai/vllm-0"]
    assert g["GPU-b"].shared
    o = gpus_from(parse_series(OLD))[0]
    assert o.energy_j == pytest.approx(500.0) and o.util == pytest.approx(0.75) and o.pods == []   # mJ and % converted


def test_dcgm_pod_energy_and_shared_gpus():
    texts = iter([NEW, NEW.replace("1000.5", "1100.5").replace("} 50\n", "} 80\n")])
    m = DcgmMonitor("http://10.0.0.5:9400/metrics", fetch=lambda u: next(texts))
    m.poll(); m.poll()
    assert m.pod_j == {"ai/vllm-0": pytest.approx(100.0)} and m.shared == {"GPU-b"}


def test_dcgm_driver_reload_rebaselines_and_bad_text():
    texts = iter([NEW, NEW.replace("1000.5", "3.0"), NEW.replace("1000.5", "13.0")])
    m = DcgmMonitor("http://10.0.0.5:9400/metrics", fetch=lambda u: next(texts))
    m.poll(); m.poll(); m.poll()
    assert m.pod_j["ai/vllm-0"] == pytest.approx(10.0)                  # no negative joules across the reload
    with pytest.raises(MetricsError):
        parse_series('DCGM_FI_DEV_GPU_TEMP{gpu="0",UUID=GPU-a} 5')
    with pytest.raises(MetricsError, match="no DCGM"):
        DcgmMonitor("http://10.0.0.5:9400/metrics", fetch=lambda u: "other_metric 1\n").poll()


# ---------------------------------------------------------------- Kubernetes allocations
def test_gpu_allocations():
    pods = {"items": [
        {"metadata": {"namespace": "ai", "name": "vllm-0"}, "spec": {"nodeName": "node1", "containers": [
            {"resources": {"limits": {"nvidia.com/gpu": "2", "cpu": "8"}}}, {"resources": {"limits": {"nvidia.com/gpu": 1}}}],
            "initContainers": [{"resources": {"limits": {"nvidia.com/gpu": "4"}}}]}, "status": {"phase": "Running"}},
        {"metadata": {"namespace": "ai", "name": "rocm"}, "spec": {"nodeName": "node2", "containers": [
            {"resources": {"limits": {"amd.com/gpu": "1"}}}]}, "status": {"phase": "Pending"}},
        {"metadata": {"namespace": "x", "name": "done"}, "spec": {"containers": [{"resources": {"limits": {"nvidia.com/gpu": "1"}}}]},
         "status": {"phase": "Succeeded"}},
        {"metadata": {"namespace": "x", "name": "cpu"}, "spec": {"containers": [{"resources": {"limits": {"cpu": "1"}}}]}, "status": {}}]}
    a = gpu_allocations(json.dumps(pods))
    assert [(x["pod"], x["gpus"]) for x in a] == [("vllm-0", {"nvidia.com/gpu": 4}), ("rocm", {"amd.com/gpu": 1})]
    with pytest.raises(ValueError, match="kubectl"):
        gpu_allocations("[]")
    pods["items"][0]["spec"]["containers"][0]["resources"]["limits"]["nvidia.com/gpu"] = "two"
    with pytest.raises(ValueError, match="not an integer"):
        gpu_allocations(pods)


# ---------------------------------------------------------------- platform and Windows jobs
def test_platform_facts_from_fixture_root(tmp_path):
    (tmp_path / "proc/1").mkdir(parents=True)
    (tmp_path / "proc/1/cgroup").write_text("0::/kubepods/besteffort/pod123/abc\n")
    (tmp_path / "proc/sys/kernel").mkdir(parents=True)
    (tmp_path / "proc/sys/kernel/osrelease").write_text("5.15.153.1-microsoft-standard-WSL2\n")
    (tmp_path / "sys/class/dmi/id").mkdir(parents=True)
    (tmp_path / "sys/class/dmi/id/sys_vendor").write_text("Microsoft Corporation\n")
    (tmp_path / "sys/class/dmi/id/product_name").write_text("Virtual Machine\n")
    f = platform_facts(tmp_path)
    assert f["container"] == "kubepods" and f["wsl"] and f["virtual_machine"] == "hyper-v"


def test_platform_facts_live():
    f = platform_facts()
    assert set(f) >= {"container", "virtual_machine", "kubernetes", "wsl"}


def test_job_rate_decoding_and_windows_only():
    assert decode_rate(0, 5000) == ("none", None)
    assert decode_rate(CPU_RATE_ENABLE | CPU_RATE_HARD_CAP, 2500) == ("hard-cap", 25.0)
    assert decode_rate(CPU_RATE_ENABLE | CPU_RATE_WEIGHT, 5) == ("weight", None)
    assert decode_rate(CPU_RATE_ENABLE | CPU_RATE_MIN_MAX, (8000 << 16) | 1000) == ("min-max", 80.0)
    if not sys.platform.startswith("win"):
        with pytest.raises(OSError, match="Windows only"):
            job_info()
