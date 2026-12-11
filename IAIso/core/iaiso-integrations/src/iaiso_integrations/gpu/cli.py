"""iaiso-gpu: probe and watch NVIDIA GPUs read-only, with labels (battle 3 round 3). The fleet lab's gpu-probe job runs
`iaiso-gpu probe --json`. It never changes a GPU.

  iaiso-gpu probe [--seconds 1.0] [--lib /abs/path] [--simulated NAME ...]
  iaiso-gpu watch [--seconds 10] [--interval 1.0] [--lib ...] [--simulated NAME ...]"""
from __future__ import annotations

import argparse
import json
import platform
import sys
import time

from .nvidia import nvml as _nvml
from .amd import AmdSmiBackend
from .backends import NvmlBackend, SimulatedBackend
from .monitor import GpuMonitor


def _backend(a):
    if a.simulated:
        b = SimulatedBackend(a.simulated)
        for i in range(len(a.simulated)):
            b.set_load(i, 0.6, {4242: 1.0})
        return b
    return NvmlBackend(a.lib)


def probe_amd(a) -> dict:
    """GPU-D02: AMD GPUs through AMD SMI (Linux). Energy counter only; not validated on Radeon hardware."""
    try:
        b = AmdSmiBackend(getattr(a, "amd_lib", None))
    except Exception as e:
        return {"available": False, "why": str(e)}
    try:
        m = GpuMonitor(b)
        m.poll()
        time.sleep(max(0.05, a.seconds))
        rs = {r.index: r for r in m.poll()}
        return {"available": True, "ok": True, "label": b.label, "library": b.source, "validated_on_hardware": False,
                "devices": [{"index": d.index, "energy_counter": d.energy_counter, "energy_quality": rs[d.index].energy_quality,
                             "energy_j": round(rs[d.index].delta_j, 3), "window_s": round(rs[d.index].window_s, 3)}
                            for d in m.devices.values()]}
    except Exception as e:
        return {"available": True, "ok": False, "why": f"{type(e).__name__}: {e}"}
    finally:
        b.close()


def probe(a) -> dict:
    from ..containment.platform import platform_facts
    out = {"schema": "iaiso-fleet-result/1", "suite": "iaiso-gpu-probe", "host": platform.node(),
           "os": f"{platform.system()} {platform.release()}", "platform": platform_facts()}   # B3 verifier F13
    if not a.simulated:
        out["amd"] = probe_amd(a)
    try:
        b = _backend(a)
    except _nvml.NvmlError as e:
        out.update(ok=False, available=False, why=str(e))
        return out
    try:
        out["label"] = b.label
        if isinstance(b, NvmlBackend):
            out["library"] = b.nv.source
            try:
                out["driver"] = b.nv.driver_version()
            except _nvml.NvmlError as e:
                out["driver"] = None
                out["driver_why"] = str(e)
        m = GpuMonitor(b)
        m.poll()
        time.sleep(max(0.05, a.seconds))
        rs = {r.index: r for r in m.poll()}
        out["devices"] = [{
            "index": d.index, "uuid": d.uuid, "name": d.name, "energy_counter": d.energy_counter,
            "energy_quality": rs[d.index].energy_quality, "window_s": round(rs[d.index].window_s, 3),
            "energy_j": round(rs[d.index].delta_j, 3), "power_w": rs[d.index].power_w, "temp_c": rs[d.index].temp_c,
            "util_gpu": rs[d.index].util_gpu, "power_limit_range_mw": d.power_limit_range_mw,
            "default_power_limit_mw": d.default_power_limit_mw, "mig_enabled": d.mig_enabled,
            "processes_attributed": len(rs[d.index].attributed_j)} for d in m.devices.values()]
        out.update(ok=True, available=True)
    except Exception as e:   # report, never hide
        out.update(ok=False, available=True, why=f"{type(e).__name__}: {e}")
    finally:
        b.close()
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="iaiso-gpu", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("probe", "watch"):
        s = sub.add_parser(name)
        s.add_argument("--lib", help="absolute path to the NVML library (default: the driver's)")
        s.add_argument("--amd-lib", help="absolute path to libamd_smi.so (default: the loader's; probe only)")
        s.add_argument("--simulated", nargs="+", choices=sorted(SimulatedBackend.PRESETS), help="simulated GPUs (labelled)")
        s.add_argument("--seconds", type=float, default=1.0 if name == "probe" else 10.0)
        if name == "watch":
            s.add_argument("--interval", type=float, default=1.0)
    a = p.parse_args(argv)
    if a.cmd == "probe":
        r = probe(a)
        print(json.dumps(r, indent=1))
        return 0 if r.get("ok") or not r.get("available") else 1
    b = _backend(a)
    try:
        m = GpuMonitor(b)
        end = time.monotonic() + a.seconds
        while time.monotonic() < end:
            for r in m.poll():
                print(json.dumps({"gpu": r.index, "label": r.label, "quality": r.energy_quality, "j": round(r.delta_j, 3),
                                  "total_j": round(r.total_j, 3), "w": r.power_w, "c": r.temp_c, "util": r.util_gpu}))
            sys.stdout.flush()
            time.sleep(max(0.05, a.interval))
    finally:
        b.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
