"""CNC kit (read-only: it can read machine state and check programs; it cannot send a program). Usage:

  python -m iaiso_integrations.kits.cnc_kit browse    --url opc.tcp://<control>:<port> [--security ...] [--depth 6]
  python -m iaiso_integrations.kits.cnc_kit state     --url opc.tcp://... --mapping mapping.json
  python -m iaiso_integrations.kits.cnc_kit mtconnect --url http://<agent>:5000
  python -m iaiso_integrations.kits.cnc_kit check     --file program.h [--rules rules.json] [--dialect auto|iso|heidenhain]
  python -m iaiso_integrations.kits.cnc_kit dryrun    --file program.h --machine VMC1 [--rules rules.json]

dryrun runs the full governed-upload decision (checks, pressure, approval need) with no transport: nothing is sent.
Results go to --out (default ./iaiso-cnc-kit-results)."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import time

from ..cnc.machinetool import MachineToolReader
from ..cnc.mtconnect import MTConnectReader
from ..cnc.program import ProgramRules, check_program
from ..cnc.upload import GovernedUploader
from ..core import ActionGovernor, AuditChain, verify_chain
from .ot_kit import browse as opcua_browse


def _rules(path):
    if not path:
        return ProgramRules()
    d = json.load(open(path, encoding="utf-8"))
    if "envelope" in d:
        d["envelope"] = {k: tuple(v) for k, v in d["envelope"].items()}
    for k in ("forbidden_iso", "forbidden_m", "forbidden_klartext"):
        if k in d:
            d[k] = tuple(d[k])
    return ProgramRules(**d)


async def _state(url, security, mapping):
    m = json.load(open(mapping, encoding="utf-8"))
    r = MachineToolReader(url, m["machine_path"], m.get("paths"), security=security)
    await r.connect()
    try:
        return await r.state()
    finally:
        await r.close()


async def _dryrun(file, machine, rules, out):
    gov = ActionGovernor("cnc-kit", audit=AuditChain(os.path.join(out, "audit.jsonl")))
    up = GovernedUploader(gov, None, machine, rules)          # no transport: cannot send
    data = open(file, "rb").read()
    r = await up.propose_upload("kit-agent", os.path.basename(file), data)
    return {"sha256": r.sha256, **r.verdict.to_dict(), "sent": r.sent, "dry_run": r.dry_run,
            "report": {"dialect": r.report.dialect, "denials": r.report.denials, "escalations": r.report.escalations, "stats": r.report.stats}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="iaiso CNC kit (read-only)")
    ap.add_argument("cmd", choices=["browse", "state", "mtconnect", "check", "dryrun"])
    ap.add_argument("--url")
    ap.add_argument("--security")
    ap.add_argument("--depth", type=int, default=6)
    ap.add_argument("--mapping")
    ap.add_argument("--file")
    ap.add_argument("--rules")
    ap.add_argument("--dialect", default="auto")
    ap.add_argument("--machine", default="machine")
    ap.add_argument("--out", default="iaiso-cnc-kit-results")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    if a.cmd == "browse":
        data = asyncio.run(opcua_browse(a.url, a.security, a.depth))
    elif a.cmd == "state":
        data = asyncio.run(_state(a.url, a.security, a.mapping))
    elif a.cmd == "mtconnect":
        data = MTConnectReader(a.url).state()
    elif a.cmd == "check":
        rep = check_program(open(a.file, "rb").read(), _rules(a.rules), a.dialect)
        data = {"dialect": rep.dialect, "ok": rep.ok, "denials": rep.denials, "escalations": rep.escalations, "risk": rep.risk, "stats": rep.stats}
    else:
        data = asyncio.run(_dryrun(a.file, a.machine, _rules(a.rules), a.out))
    result = {"kit": "cnc", "cmd": a.cmd, "read_only": True, "when": time.time(), "data": data}
    if a.cmd == "dryrun":
        ok, n, head = verify_chain(os.path.join(a.out, "audit.jsonl"))
        result["audit"] = {"ok": ok, "events": n, "head": head}
    with open(os.path.join(a.out, f"{a.cmd}.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, default=str)
    print(json.dumps(result, default=str)[:2000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
