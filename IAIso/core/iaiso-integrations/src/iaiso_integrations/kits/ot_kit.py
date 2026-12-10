"""PLC / OPC UA kit (read-only). Usage:

  python -m iaiso_integrations.kits.ot_kit browse  --url opc.tcp://plc:4840 [--security ...] [--depth 3]
  python -m iaiso_integrations.kits.ot_kit sample  --url ... --map nodes.json [--seconds 30]
  python -m iaiso_integrations.kits.ot_kit dryrun  --url ... --map nodes.json --policy policy.json --propose proposals.json

browse   lists variables under Objects so you can write the tag -> node id map yourself (nothing is guessed).
sample   reads every mapped tag once per second and reports values, source timestamps and gaps (freshness).
dryrun   runs proposed writes through the full gateway (scope, bounds, step, rate, pressure) with allow_writes=False:
         it evaluates and audits, and never writes. There is no write mode in this kit.
Output goes to --out (default ./iaiso-ot-kit-results): results.json and audit.jsonl to send back as evidence."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import time

from iaiso import ConsentIssuer, ConsentVerifier, PressureConfig, generate_hs256_secret

from ..core import ActionGovernor, AuditChain, verify_chain
from ..ot import ConduitGateway, TagPolicy
from ..ot.adapters.opcua import OpcUaAdapter


async def browse(url: str, security: str | None, depth: int) -> list[dict]:
    from asyncua import Client, ua
    out = []
    async with Client(url) as c:
        if security:
            await c.set_security_string(security)

        async def walk(node, d, path):
            if d > depth:
                return
            for ch in await node.get_children():
                try:
                    nc = await ch.read_node_class()
                    name = (await ch.read_browse_name()).Name
                except Exception:
                    continue
                p = f"{path}/{name}"
                if nc == ua.NodeClass.Variable:
                    try:
                        dv = await ch.read_data_value()
                        out.append({"path": p, "node_id": ch.nodeid.to_string(), "type": str(dv.Value.VariantType), "value": repr(dv.Value.Value)[:60]})
                    except Exception as e:
                        out.append({"path": p, "node_id": ch.nodeid.to_string(), "error": type(e).__name__})
                else:
                    await walk(ch, d + 1, p)
        await walk(c.nodes.objects, 0, "Objects")
    return out


async def sample(url, security, node_map, seconds):
    ad = OpcUaAdapter(url, node_map, security=security)
    await ad.connect()
    rows = []
    try:
        for _ in range(int(seconds)):
            for t in node_map:
                try:
                    r = await ad.read(t)
                    rows.append({"tag": t, "value": r.value, "source_ts": r.source_ts, "read_at": time.time()})
                except Exception as e:
                    rows.append({"tag": t, "error": f"{type(e).__name__}: {e}", "read_at": time.time()})
            await asyncio.sleep(1)
    finally:
        await ad.close()
    return rows


async def dryrun(url, security, node_map, policy, proposals, out):
    key = generate_hs256_secret()
    issuer = ConsentIssuer(key, algorithm="HS256", audience="kit")
    gov = ActionGovernor("ot-kit", config=PressureConfig(**policy.get("pressure", {})),
                         verifier=ConsentVerifier(key, algorithm="HS256", audience="kit"),
                         audit=AuditChain(os.path.join(out, "audit.jsonl")))
    ad = OpcUaAdapter(url, node_map, security=security)
    await ad.connect()
    try:
        gw = ConduitGateway(ad, policy["site"], {t: TagPolicy(**p) for t, p in policy["tags"].items()}, gov, allow_writes=False)
        tok = issuer.issue("kit-agent", policy.get("scopes", [f"ot.write.{policy['site']}"]), execution_id="ot-kit").token
        res = []
        for p in proposals:
            r = await gw.propose_write("kit-agent", p["tag"], p["value"], token=tok)
            res.append({"proposal": p, **r.verdict.to_dict(), "written": r.written, "dry_run": r.dry_run})
        return res
    finally:
        await ad.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="iaiso OT kit (read-only)")
    ap.add_argument("cmd", choices=["browse", "sample", "dryrun"])
    ap.add_argument("--url", required=True)
    ap.add_argument("--security", default=None, help="asyncua security string, e.g. Basic256Sha256,SignAndEncrypt,cert.der,key.pem")
    ap.add_argument("--map")
    ap.add_argument("--policy")
    ap.add_argument("--propose")
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--depth", type=int, default=3)
    ap.add_argument("--out", default="iaiso-ot-kit-results")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    load = lambda p: json.load(open(p, encoding="utf-8"))
    if a.cmd == "browse":
        data = asyncio.run(browse(a.url, a.security, a.depth))
    elif a.cmd == "sample":
        data = asyncio.run(sample(a.url, a.security, load(a.map), a.seconds))
    else:
        data = asyncio.run(dryrun(a.url, a.security, load(a.map), load(a.policy), load(a.propose), a.out))
    result = {"kit": "ot", "cmd": a.cmd, "url": a.url, "read_only": True, "when": time.time(), "data": data}
    if a.cmd == "dryrun":
        ok, n, head = verify_chain(os.path.join(a.out, "audit.jsonl"))
        result["audit"] = {"ok": ok, "events": n, "head": head}
    with open(os.path.join(a.out, f"{a.cmd}.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, default=str)
    print(json.dumps({k: v for k, v in result.items() if k != "data"} | {"items": len(data)}, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
