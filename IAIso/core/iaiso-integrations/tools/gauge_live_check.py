#!/usr/bin/env python3
"""IAIso Pressure Gauge live check (battle 4, B4-REL-D02): run every gauge adapter that applies to this Linux host and
write one JSON report. Read-only: it reads /sys, /proc and the firmware mailbox, runs devlink/storcli only from trusted
absolute paths, and changes nothing.

    python3 gauge_live_check.py --out gauge-$(hostname).json            # a Raspberry Pi, a server, a gateway
    python3 gauge_live_check.py --out g.json --gpu                       # also NVIDIA GPUs through the trusted NVML loader

Needs the iaiso and iaiso-integrations packages from this repository (PYTHONPATH or pip install). --sys-root and
--proc-root point at a copy of /sys and /proc for tests; any such override labels readings "simulated".
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import socket
import sys
import time
from pathlib import Path


def host_facts(sys_root: str, proc_root: str) -> dict:
    facts = {"hostname": socket.gethostname(), "kernel": platform.release(), "machine": platform.machine(),
             "python": platform.python_version(), "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    for name, path in (("model", "/proc/device-tree/model"), ("compatible", "/proc/device-tree/compatible")):
        p = Path(proc_root) / path.removeprefix("/proc/")
        try:
            facts[name] = p.read_bytes().replace(b"\x00", b" ").decode("ascii", "replace").strip()[:200]
        except OSError:
            pass
    return facts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, help="where to write the JSON report")
    ap.add_argument("--interval", type=float, default=2.0, help="seconds between the two samples for rates")
    ap.add_argument("--gpu", action="store_true", help="also read NVIDIA GPUs through the trusted NVML backend")
    ap.add_argument("--sys-root", default="/sys")
    ap.add_argument("--proc-root", default="/proc")
    a = ap.parse_args(argv)
    if a.interval <= 0 or a.interval > 60:
        ap.error("--interval must be in (0, 60]")

    from iaiso_integrations.gauge import AdapterReading
    from iaiso_integrations.gauge.broadcom import io as bio
    from iaiso_integrations.gauge.broadcom import soc
    from iaiso_integrations.gauge.fleet import GaugeProfile, NodeGauge
    from iaiso_integrations.gauge.linux import NetdevSampler, psi

    facts = host_facts(a.sys_root, a.proc_root)
    is_pi = "Raspberry Pi" in facts.get("model", "")
    default = a.sys_root == "/sys" and a.proc_root == "/proc"
    net = NetdevSampler(root=a.sys_root)
    aer = bio.PcieAerSampler(root=a.sys_root)
    devlink = bio.DevlinkHealthSampler()

    def guarded(name, fn):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - a broken adapter is reported, never fatal
            return AdapterReading(unavailable={name: f"{type(e).__name__}: {str(e)[:200]}"})

    # B4-VER-M6: the priming samples are guarded too (an exception here used to end the run with a traceback)
    first = {"net": guarded("net", net.sample), "aer": guarded("pcie_aer", aer.sample), "devlink": guarded("devlink", devlink.sample)}
    time.sleep(a.interval)

    sections: dict[str, AdapterReading] = {}

    def run(name, fn):
        sections[name] = guarded(name, fn)

    now = time.time()
    run("soc", lambda: soc.SocAdapter(sys_root=a.sys_root).read(now=now) if default or not is_pi
        else soc.SocAdapter(devices=(), sys_root=a.sys_root).read(now=now))
    run("psi", lambda: psi(a.proc_root, now=now))
    # thermal zones come with the SoC adapter; reading them again here gave every signal twice, and a duplicate id is
    # invalid and fails closed (found by test_fake_pi_report: every Pi read gauge 1.0)
    run("net", lambda: net.sample(now=now))
    run("pcie_aer", lambda: aer.sample(now=now))
    run("pcie_temperature", lambda: bio.pci_temperatures(a.sys_root, now=now))
    run("devlink", lambda: devlink.sample(now=now))
    run("lpfc", lambda: bio.lpfc_links(a.sys_root, now=now))
    run("megaraid", lambda: bio.read_storcli(now=now) if os.path.exists(bio.STORCLI_DEFAULT)
        else AdapterReading(unavailable={"megaraid": f"{bio.STORCLI_DEFAULT} not present"}))
    if a.gpu:
        def gpu():
            from iaiso_integrations.gauge.accelerator import AcceleratorSampler, report_from_gpu_sample
            from iaiso_integrations.gpu.nvidia.backend import NvmlBackend
            be = NvmlBackend()
            out = AdapterReading()
            s = AcceleratorSampler()
            for d in be.devices():
                out.extend(s.sample(report_from_gpu_sample(be.sample(d.index), be.label, be.signal_prefix, now)))
            be.close()
            return out
        run("gpu", gpu)

    required = ["soc.undervoltage"] if is_pi else []
    node = NodeGauge(re.sub(r"[^A-Za-z0-9_.:-]", "_", facts.get("hostname") or "")[:64] or "node",
                     [lambda now, r=r: r for r in sections.values()], GaugeProfile.from_json({"required": required}))
    report = node.read(now=now)
    doc = {"tool": "iaiso gauge_live_check 1", "host": facts, "interval_s": a.interval, "default_sources": default,
           "required": required, "node_gauge": report["result"], "unavailable": report["unavailable"],
           "adapter_failures": report["adapter_failures"],
           "adapters": {k: {"signals": v.signals, "unavailable": v.unavailable} for k, v in sections.items()},
           "first_sample_unavailable": {k: v.unavailable for k, v in first.items()}}
    Path(a.out).write_text(json.dumps(doc, indent=1, default=str) + "\n", encoding="utf-8")
    r = report["result"]
    print(f"gauge {r['gauge']:.3f} {r['band']} dominant={r['dominant']} provenance={r['provenance']} "
          f"signals={len(r['contributions'])} observed={len(r['observed'])} invalid={len(r['invalid'])} -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
