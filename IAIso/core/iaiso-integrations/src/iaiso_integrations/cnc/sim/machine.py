from __future__ import annotations

import asyncio
import contextlib
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


@dataclass
class SimMachine:
    name: str = "VMC1"
    execution: str = "READY"          # MTConnect Execution: READY | ACTIVE | INTERRUPTED | STOPPED
    program: str = "O1000"
    spindle_rpm: float = 0.0
    load_pct: float = 0.0
    feed_override: float = 100.0
    fault: bool = False
    files: dict = field(default_factory=dict)
    truncate_writes: int = 0          # test hook: the simulated control drops this many bytes per write


def streams_xml(m: SimMachine) -> bytes:
    ts = "2026-12-08T12:00:00.000000Z"
    cond = (f'<Fault dataItemId="pcond" name="path_cond" timestamp="{ts}" type="SYSTEM" nativeCode="1001">Servo alarm</Fault>'
            if m.fault else f'<Normal dataItemId="pcond" name="path_cond" timestamp="{ts}" type="SYSTEM"/>')
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<MTConnectStreams xmlns="urn:mtconnect.org:MTConnectStreams:2.0">
  <Header creationTime="{ts}" sender="iaiso-sim" instanceId="1" version="2.0" bufferSize="131072" nextSequence="100" firstSequence="1" lastSequence="99"/>
  <Streams>
    <DeviceStream name="{m.name}" uuid="sim-{m.name}">
      <ComponentStream component="Rotary" name="C" componentId="c1">
        <Samples>
          <RotaryVelocity dataItemId="c_rpm" name="Srpm" timestamp="{ts}" sequence="10">{m.spindle_rpm}</RotaryVelocity>
          <Load dataItemId="c_load" name="Sload" timestamp="{ts}" sequence="11">{m.load_pct}</Load>
        </Samples>
      </ComponentStream>
      <ComponentStream component="Path" name="path" componentId="p1">
        <Events>
          <Execution dataItemId="exec" timestamp="{ts}" sequence="20">{m.execution}</Execution>
          <ControllerMode dataItemId="mode" timestamp="{ts}" sequence="21">AUTOMATIC</ControllerMode>
          <Program dataItemId="pgm" timestamp="{ts}" sequence="22">{m.program}</Program>
          <PathFeedrateOverride dataItemId="pfo" timestamp="{ts}" sequence="23" subType="PROGRAMMED">{m.feed_override}</PathFeedrateOverride>
          <EmergencyStop dataItemId="estop" timestamp="{ts}" sequence="24">ARMED</EmergencyStop>
        </Events>
        <Condition>{cond}</Condition>
      </ComponentStream>
    </DeviceStream>
  </Streams>
</MTConnectStreams>'''.encode()


@contextlib.contextmanager
def mtconnect_agent(m: SimMachine, port: int, body: bytes | None = None):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.rstrip("/") != "/current":
                self.send_response(404)
                self.end_headers()
                return
            data = body if body is not None else streams_xml(m)
            self.send_response(200)
            self.send_header("Content-Type", "application/xml")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield srv
    finally:
        srv.shutdown()


@contextlib.asynccontextmanager
async def opcua_machine_server(m: SimMachine, port: int):
    from asyncua import Server, ua
    srv = Server()
    await srv.init()
    srv.set_endpoint(f"opc.tcp://127.0.0.1:{port}/iaiso/vmc/")
    srv.set_server_name("iaiso simulated machine tool (SIMULATED; umati browse names only, not a conformant umati server)")
    mt = await srv.register_namespace("http://opcfoundation.org/UA/MachineTool/")
    vendor = await srv.register_namespace("urn:iaiso:sim:vmc")
    machines = await srv.nodes.objects.add_folder(vendor, "Machines")
    mach = await machines.add_object(vendor, m.name)
    mon = await mach.add_object(mt, "Monitoring")
    mtool = await mon.add_object(mt, "MachineTool")
    await mtool.add_variable(mt, "OperationMode", ua.Variant(1, ua.VariantType.Int32))
    ch = await mon.add_object(vendor, "Channel1")
    state_node = await ch.add_variable(mt, "ChannelState", ua.Variant(2, ua.VariantType.Int32))
    await ch.add_variable(mt, "FeedOverride", ua.Variant(float(m.feed_override), ua.VariantType.Double))
    sp = await mon.add_object(vendor, "Spindle")
    await sp.add_variable(mt, "Override", ua.Variant(100.0, ua.VariantType.Double))
    await sp.add_variable(mt, "IsRotating", ua.Variant(False, ua.VariantType.Boolean))
    prod = await mach.add_object(mt, "Production")
    ap = await prod.add_object(mt, "ActiveProgram")
    name_node = await ap.add_variable(mt, "Name", ua.Variant(m.program, ua.VariantType.String))
    fs = await mach.add_object(mt, "FileSystem")
    handles: dict[int, str] = {}

    async def create_file(parent, name, open_req):
        fname = name.Value if hasattr(name, "Value") else name
        fobj = await fs.add_object(vendor, fname)
        size_node = await fobj.add_variable(ua.NodeId(f"{m.name}.files.{fname}.Size", vendor), ua.QualifiedName("Size", 0), ua.Variant(0, ua.VariantType.UInt64))
        h = len(handles) + 1
        handles[h] = fname
        m.files[fname] = b""

        async def write(p, handle, data):
            hv = handle.Value if hasattr(handle, "Value") else handle
            chunk = data.Value if hasattr(data, "Value") else data
            if m.truncate_writes:
                chunk = chunk[: max(0, len(chunk) - m.truncate_writes)]
            m.files[handles[hv]] += chunk
            await size_node.write_value(ua.Variant(len(m.files[handles[hv]]), ua.VariantType.UInt64))
            return []

        async def close(p, handle):
            return []
        await fobj.add_method(ua.NodeId(f"{m.name}.files.{fname}.Write", vendor), ua.QualifiedName("Write", 0), write, [ua.VariantType.UInt32, ua.VariantType.ByteString], [])
        await fobj.add_method(ua.NodeId(f"{m.name}.files.{fname}.Close", vendor), ua.QualifiedName("Close", 0), close, [ua.VariantType.UInt32], [])
        return [ua.Variant(fobj.nodeid, ua.VariantType.NodeId), ua.Variant(h, ua.VariantType.UInt32)]
    await fs.add_method(ua.NodeId(f"{m.name}.FileSystem.CreateFile", vendor), ua.QualifiedName("CreateFile", 0), create_file,
                        [ua.VariantType.String, ua.VariantType.Boolean], [ua.VariantType.NodeId, ua.VariantType.UInt32])
    stop = asyncio.Event()

    async def loop():
        while not stop.is_set():
            await state_node.write_value(ua.Variant(0 if m.execution == "ACTIVE" else 2, ua.VariantType.Int32))   # umati: 0 Active, 2 Reset
            await name_node.write_value(ua.Variant(m.program, ua.VariantType.String))
            await asyncio.sleep(0.05)

    async with srv:
        task = asyncio.create_task(loop())
        try:
            yield srv
        finally:
            stop.set()
            await task
