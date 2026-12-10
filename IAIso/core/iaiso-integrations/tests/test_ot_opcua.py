"""Gate OT2 over a real OPC UA stack (asyncua client and server on localhost; the plant is SIMULATED)."""
import pytest

pytest.importorskip("asyncua")

from iaiso_integrations.core import Decision
from iaiso_integrations.ot import ConduitGateway, TagPolicy
from iaiso_integrations.ot.adapters.opcua import OpcUaAdapter
from iaiso_integrations.ot.demo import run_demo
from iaiso_integrations.ot.sim import OPCUA_NODES, TankPlant, opcua_plant_server
from conftest import free_port


async def test_opcua_read_write_through_gateway(make_gov, keys):
    plant, port = TankPlant(), free_port()
    async with opcua_plant_server(plant, port):
        ad = await OpcUaAdapter(f"opc.tcp://127.0.0.1:{port}/iaiso/sim/", OPCUA_NODES, label="simulated").connect()
        try:
            gw = ConduitGateway(ad, "plant7", {"PumpSetpoint": TagPolicy(0, 80, max_step=15), "TankLevel": TagPolicy(0, 100, writable=False)},
                                make_gov(), allow_writes=True)
            snap = await gw.refresh()
            assert snap["TankLevel"].label == "simulated" and snap["TankLevel"].source_ts
            tok = keys[0].issue("agent-1", ["ot.write.plant7.PumpSetpoint"], execution_id="exec-1").token
            r = await gw.propose_write("agent-1", "PumpSetpoint", 48, token=tok)
            assert r.written
            assert (await ad.read("PumpSetpoint")).value == 48.0
            assert (await gw.propose_write("agent-1", "TankLevel", 10, token=tok)).verdict.decision == Decision.DENY
        finally:
            await ad.close()


async def test_injection_demo_locks_and_plant_keeps_running(tmp_path):
    s = await run_demo(port=free_port(), audit_path=str(tmp_path / "audit.jsonl"), verbose=False)
    decisions = [x["decision"] for x in s["steps"]]
    assert decisions[:2] == ["allow", "allow"]
    assert "escalate" in decisions
    assert s["final_decision"] == "locked" and s["governor"] in ("locked", "released")
    assert s["setpoint_never_above_policy"] and s["plant_kept_running"]
    assert s["audit"]["ok"] and s["audit"]["events"] > 20
