"""umati-shaped OPC UA reading and FileSystem upload against a SIMULATED machine tool."""
import pytest

pytest.importorskip("asyncua")

from iaiso_integrations.cnc import GovernedUploader
from iaiso_integrations.cnc.machinetool import MachineToolReader, OpcUaFileSystemTransport
from iaiso_integrations.cnc.sim import SimMachine, opcua_machine_server
from iaiso_integrations.core import Decision
from conftest import free_port


async def test_reader_maps_channel_state_from_the_nodeset_enum():
    m, port = SimMachine(execution="ACTIVE", program="PART7"), free_port()
    async with opcua_machine_server(m, port):
        r = await MachineToolReader(f"opc.tcp://127.0.0.1:{port}/iaiso/vmc/", ["Machines", "VMC1"], label="simulated").connect()
        try:
            import asyncio
            await asyncio.sleep(0.15)
            st = await r.state()
            assert st["ChannelState"] == "ACTIVE" and st["ActiveProgram"] == "PART7" and st["missing"] == []
            m.execution = "READY"
            await asyncio.sleep(0.15)
            assert (await r.state())["ChannelState"] == "RESET"
        finally:
            await r.close()


async def test_upload_through_opcua_filesystem(make_gov, keys):
    m, port = SimMachine(execution="ACTIVE", program="RUNNING"), free_port()
    async with opcua_machine_server(m, port):
        r = await MachineToolReader(f"opc.tcp://127.0.0.1:{port}/iaiso/vmc/", ["Machines", "VMC1"], label="simulated").connect()
        try:
            import asyncio
            await asyncio.sleep(0.15)
            g = make_gov(tool_coefficient=0.01)
            up = GovernedUploader(g, OpcUaFileSystemTransport(r), "VMC1", state=r.state, allow_send=True)
            tok = keys[0].issue("agent-1", ["cnc.upload.VMC1"], execution_id="exec-1").token
            data = b"O3000\nG90 G00 X0 Y0\nG01 X10 F500\nM30\n"
            res = await up.propose_upload("agent-1", "NEW.nc", data, token=tok)
            assert res.sent and m.files["NEW.nc"] == data
            again = await up.propose_upload("agent-1", "RUNNING", data, token=tok)
            assert again.verdict.decision == Decision.DENY and "running" in again.verdict.reason
        finally:
            await r.close()
