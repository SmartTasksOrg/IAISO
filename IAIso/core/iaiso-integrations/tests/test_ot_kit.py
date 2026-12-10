"""The OT kit against the simulated plant: browse finds the nodes, dryrun evaluates and never writes."""
import json

import pytest

pytest.importorskip("asyncua")

from iaiso_integrations.kits import ot_kit
from iaiso_integrations.ot.sim import OPCUA_NODES, TankPlant, opcua_plant_server
from conftest import free_port


async def test_kit_browse_sample_and_dryrun_never_writes(tmp_path):
    plant, port = TankPlant(), free_port()
    url = f"opc.tcp://127.0.0.1:{port}/iaiso/sim/"
    async with opcua_plant_server(plant, port):
        found = await ot_kit.browse(url, None, 3)
        assert {f["node_id"] for f in found} >= set(OPCUA_NODES.values())
        rows = await ot_kit.sample(url, None, OPCUA_NODES, 1)
        assert all("value" in r for r in rows)
        before = plant.setpoint_pct
        res = await ot_kit.dryrun(url, None, OPCUA_NODES,
                                  {"site": "plant7", "tags": {"PumpSetpoint": {"min": 0, "max": 80, "max_step": 15}}},
                                  [{"tag": "PumpSetpoint", "value": 45}, {"tag": "PumpSetpoint", "value": 99}], str(tmp_path))
        assert res[0]["decision"] == "allow" and res[0]["dry_run"] and not res[0]["written"]
        assert res[1]["decision"] in ("deny", "locked")
        assert plant.setpoint_pct == before                     # nothing was written
    assert "def write" not in open(ot_kit.__file__).read()      # no write path in the kit at all
