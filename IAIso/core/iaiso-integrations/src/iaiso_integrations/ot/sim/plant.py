"""A water tank with a pump: the AI may propose pump speed setpoints; the PLC's own interlock trips the pump at
high-high level regardless of the AI (it is outside IAIso, as in a real plant). Served over OPC UA (asyncua) and
Modbus TCP (pymodbus) on localhost for tests."""
from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass


@dataclass
class TankPlant:
    level_pct: float = 50.0
    setpoint_pct: float = 40.0       # pump speed requested (writable)
    high_high_pct: float = 95.0      # interlock trip level (read-only for AI)
    tripped: bool = False
    outflow_pct_per_tick: float = 0.4

    @property
    def pump_power_kw(self) -> float:
        speed = 0.0 if self.tripped else self.setpoint_pct
        return round(15.0 * (speed / 100.0) ** 3, 3)

    def tick(self) -> None:
        speed = 0.0 if self.tripped else self.setpoint_pct
        self.level_pct = max(0.0, min(100.0, self.level_pct + speed * 0.012 - self.outflow_pct_per_tick))
        if self.level_pct >= self.high_high_pct:
            self.tripped = True               # PLC interlock, not IAIso
        elif self.tripped and self.level_pct < self.high_high_pct - 10:
            self.tripped = False


OPCUA_NODES = {"TankLevel": "ns=2;s=Plant.TankLevel", "PumpSetpoint": "ns=2;s=Plant.PumpSetpoint",
               "PumpPower": "ns=2;s=Plant.PumpPower", "InterlockTripped": "ns=2;s=Plant.InterlockTripped",
               "HighHighLevel": "ns=2;s=Plant.HighHighLevel"}


@contextlib.asynccontextmanager
async def opcua_plant_server(plant: TankPlant, port: int, tick_s: float = 0.05):
    from asyncua import Server, ua
    srv = Server()
    await srv.init()
    srv.set_endpoint(f"opc.tcp://127.0.0.1:{port}/iaiso/sim/")
    srv.set_server_name("iaiso simulated plant (SIMULATED, not a real device)")
    idx = await srv.register_namespace("urn:iaiso:sim:plant")
    assert idx == 2, idx
    obj = await srv.nodes.objects.add_object(ua.NodeId("Plant", idx), "Plant")
    nodes = {}
    for name, val, writable in (("TankLevel", plant.level_pct, False), ("PumpSetpoint", plant.setpoint_pct, True),
                                ("PumpPower", plant.pump_power_kw, False), ("InterlockTripped", 0.0, False),
                                ("HighHighLevel", plant.high_high_pct, False)):
        n = await obj.add_variable(ua.NodeId(f"Plant.{name}", idx), name, ua.Variant(float(val), ua.VariantType.Double))
        if writable:
            await n.set_writable()
        nodes[name] = n
    stop = asyncio.Event()

    async def loop():
        while not stop.is_set():
            plant.setpoint_pct = float(await nodes["PumpSetpoint"].read_value())
            plant.tick()
            await nodes["TankLevel"].write_value(float(plant.level_pct))
            await nodes["PumpPower"].write_value(float(plant.pump_power_kw))
            await nodes["InterlockTripped"].write_value(1.0 if plant.tripped else 0.0)
            await asyncio.sleep(tick_s)

    async with srv:
        task = asyncio.create_task(loop())
        try:
            yield srv
        finally:
            stop.set()
            await task


MODBUS_REGISTERS = {"TankLevel": 0, "PumpSetpoint": 1, "PumpPower": 2, "InterlockTripped": 3}   # values x10


@contextlib.asynccontextmanager
async def modbus_plant_server(plant: TankPlant, port: int, tick_s: float = 0.05):
    """A plain holding-register server; the plant model talks to it as a Modbus client (stable client API across
    pymodbus 3.x, where the server-side datastore API changed)."""
    import logging
    from pymodbus.client import AsyncModbusTcpClient
    from pymodbus.datastore import ModbusSequentialDataBlock, ModbusServerContext
    try:
        from pymodbus.datastore import ModbusDeviceContext as _Ctx
    except ImportError:  # pragma: no cover - pymodbus < 3.10
        from pymodbus.datastore import ModbusSlaveContext as _Ctx
    from pymodbus.server import ModbusTcpServer
    logging.getLogger("pymodbus").setLevel(logging.ERROR)
    ctx = ModbusServerContext(_Ctx(hr=ModbusSequentialDataBlock(1, [0] * 16)), single=True)
    server = ModbusTcpServer(ctx, address=("127.0.0.1", port))
    serve = asyncio.create_task(server.serve_forever())
    await asyncio.sleep(0.3)
    io = AsyncModbusTcpClient("127.0.0.1", port=port)
    await io.connect()
    R = MODBUS_REGISTERS
    await io.write_register(R["PumpSetpoint"], int(plant.setpoint_pct * 10), device_id=1)
    stop = asyncio.Event()

    async def loop():
        while not stop.is_set():
            rr = await io.read_holding_registers(R["PumpSetpoint"], count=1, device_id=1)
            if not rr.isError():
                plant.setpoint_pct = rr.registers[0] / 10.0
            plant.tick()
            await io.write_register(R["TankLevel"], int(plant.level_pct * 10), device_id=1)
            await io.write_register(R["PumpPower"], int(plant.pump_power_kw * 10), device_id=1)
            await io.write_register(R["InterlockTripped"], 1 if plant.tripped else 0, device_id=1)
            await asyncio.sleep(tick_s)

    task = asyncio.create_task(loop())
    await asyncio.sleep(0.1)
    try:
        yield server
    finally:
        stop.set()
        await task
        io.close()
        await server.shutdown()
        serve.cancel()
        with contextlib.suppress(BaseException):
            await serve
