"""OPC UA for Machine Tools (umati, OPC 40501) reader and program transport.

Reading: browse names come from the pinned MachineTool nodeset (Monitoring/MachineTool/OperationMode,
ChannelMonitoringType ChannelState/FeedOverride, SpindleMonitoringType Override/IsRotating,
Production/ActiveProgram/Name). Instance names (a channel called 'Channel1', a spindle called 'Spindle') differ
per machine, so paths are configured, matched by browse name, never by guessed node ids.

Transport: MachineToolType has a FileSystem (OPC UA FileDirectoryType: CreateFile, then FileType Write/Close).
OpcUaFileSystemTransport uploads through it. Whether a given control exposes it (HEIDENHAIN, SINUMERIK, FANUC) must
be checked by browsing (kits/cnc_kit.py); see mappings/heidenhain_opcua_nc_server.template.json."""
from __future__ import annotations

import time
from typing import Any

DEFAULT_PATHS = {
    "OperationMode": ["Monitoring", "MachineTool", "OperationMode"],
    "ChannelState": ["Monitoring", "Channel1", "ChannelState"],
    "FeedOverride": ["Monitoring", "Channel1", "FeedOverride"],
    "SpindleOverride": ["Monitoring", "Spindle", "Override"],
    "SpindleIsRotating": ["Monitoring", "Spindle", "IsRotating"],
    "ActiveProgram": ["Production", "ActiveProgram", "Name"],
}


# ChannelState enumeration from the pinned nodeset (Opc.Ua.MachineTool.NodeSet2.xml, ns=1;i=64)
CHANNEL_STATE = {0: "ACTIVE", 1: "INTERRUPTED", 2: "RESET"}


async def _child(node, name: str):
    for ch in await node.get_children():
        if (await ch.read_browse_name()).Name == name:
            return ch
    raise KeyError(name)


async def resolve(machine_node, path: list[str]):
    n = machine_node
    for seg in path:
        n = await _child(n, seg)
    return n


class MachineToolReader:
    def __init__(self, url: str, machine_path: list[str], paths: dict[str, list[str]] | None = None,
                 security: str | None = None, label: str = "measured", timeout: float = 4.0):
        self.url, self.machine_path, self.paths = url, machine_path, dict(paths or DEFAULT_PATHS)
        self.security, self.label, self.timeout = security, label, timeout
        self.client: Any = None
        self.machine: Any = None

    async def connect(self) -> "MachineToolReader":
        from asyncua import Client
        c = Client(self.url, timeout=self.timeout)
        if self.security:
            await c.set_security_string(self.security)
        await c.connect()
        self.client = c
        self.machine = await resolve(c.nodes.objects, self.machine_path)
        return self

    async def state(self) -> dict:
        out: dict = {"label": self.label, "read_at": time.monotonic(), "missing": []}
        for k, p in self.paths.items():
            try:
                v = await (await resolve(self.machine, p)).read_value()
                out[k] = v.Text if hasattr(v, "Text") else v
                if k == "ChannelState" and isinstance(out[k], int):
                    out[k] = CHANNEL_STATE.get(out[k], f"UNKNOWN({out[k]})")
            except Exception:
                out["missing"].append(k)
        return out

    async def close(self) -> None:
        if self.client:
            await self.client.disconnect()
            self.client = None


class OpcUaFileSystemTransport:
    """Writes a program into the machine tool's FileSystem (optionally a sub-directory path) through CreateFile, Write
    and Close. Never selects or starts the program."""

    def __init__(self, reader: MachineToolReader, directory: list[str] | None = None):
        self.reader, self.directory = reader, directory or []

    async def send(self, name: str, data: bytes) -> str:
        from asyncua import ua
        d = await resolve(self.reader.machine, ["FileSystem", *self.directory])
        create = await _child(d, "CreateFile")
        file_id, handle = await d.call_method(create, ua.Variant(name, ua.VariantType.String), ua.Variant(True, ua.VariantType.Boolean))
        f = self.reader.client.get_node(file_id)
        await f.call_method(await _child(f, "Write"), ua.Variant(handle, ua.VariantType.UInt32), ua.Variant(data, ua.VariantType.ByteString))
        await f.call_method(await _child(f, "Close"), ua.Variant(handle, ua.VariantType.UInt32))
        try:                      # CNC-D04: confirm the machine holds every byte (FileType Size), when it exposes Size
            size_node = await _child(f, "Size")
        except KeyError:
            return file_id.to_string()
        size = int(await size_node.read_value())
        if size != len(data):
            raise IOError(f"transfer size mismatch: the machine reports {size} bytes, {len(data)} were sent")
        return file_id.to_string()
