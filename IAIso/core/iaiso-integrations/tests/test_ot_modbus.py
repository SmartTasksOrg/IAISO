"""Modbus TCP adapter against a pymodbus server (SIMULATED plant)."""
import pytest

pytest.importorskip("pymodbus")

from iaiso_integrations.core import Decision
from iaiso_integrations.ot import ConduitGateway, TagPolicy
from iaiso_integrations.ot.adapters.modbus import ModbusAdapter, Register
from iaiso_integrations.ot.sim import MODBUS_REGISTERS, TankPlant, modbus_plant_server
from conftest import free_port

REGS = {t: Register(a, scale=0.1) for t, a in MODBUS_REGISTERS.items()}


async def test_modbus_write_and_scale(make_gov, keys):
    plant, port = TankPlant(), free_port()
    async with modbus_plant_server(plant, port):
        ad = await ModbusAdapter("127.0.0.1", port, REGS, label="simulated").connect()
        try:
            gw = ConduitGateway(ad, "plant7", {"PumpSetpoint": TagPolicy(0, 80, max_step=15)}, make_gov(), allow_writes=True)
            await gw.refresh()
            assert abs(gw.current["PumpSetpoint"].value - 40.0) < 0.11
            tok = keys[0].issue("agent-1", ["ot.write.plant7"], execution_id="exec-1").token
            r = await gw.propose_write("agent-1", "PumpSetpoint", 47.5, token=tok)
            assert r.written
            assert abs((await ad.read("PumpSetpoint")).value - 47.5) < 0.11
        finally:
            await ad.close()


async def test_unrepresentable_value_denied(make_gov, keys):
    plant, port = TankPlant(), free_port()
    async with modbus_plant_server(plant, port):
        ad = await ModbusAdapter("127.0.0.1", port, REGS, label="simulated").connect()
        try:
            gw = ConduitGateway(ad, "plant7", {"PumpSetpoint": TagPolicy(-10, 10000)}, make_gov(tool_coefficient=0.01), allow_writes=True)
            await gw.refresh()
            tok = keys[0].issue("agent-1", ["ot.write.plant7"], execution_id="exec-1").token
            r = await gw.propose_write("agent-1", "PumpSetpoint", 7000, token=tok)   # 70000 raw > uint16
            assert r.verdict.decision == Decision.DENY and "cannot be encoded" in r.verdict.reason
            r = await gw.propose_write("agent-1", "PumpSetpoint", -1, token=tok)      # unsigned register
            assert r.verdict.decision == Decision.DENY
        finally:
            await ad.close()
