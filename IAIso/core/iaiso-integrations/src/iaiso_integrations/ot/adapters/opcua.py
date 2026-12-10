"""OPC UA adapter (asyncua). Node ids come from the operator's map, never guessed. Use SignAndEncrypt with
certificates in production (security= on connect); tests run against a local simulator without security."""
from __future__ import annotations

import time
from typing import Any

from .base import Reading


def _int_types():
    try:
        from asyncua import ua
    except ImportError:  # pragma: no cover
        return ()
    V = ua.VariantType
    return (V.SByte, V.Byte, V.Int16, V.Int32, V.Int64, V.UInt16, V.UInt32, V.UInt64)


_INT = _int_types()


class OpcUaAdapter:
    def __init__(self, url: str, node_map: dict[str, str], *, label: str = "measured", security: str | None = None,
                 user: str | None = None, password: str | None = None, timeout: float = 4.0):
        try:
            from asyncua import Client  # noqa: F401
        except ImportError as e:  # pragma: no cover
            raise ImportError("needs the 'opcua' extra of iaiso-integrations, installed from your clone (README 'Install')") from e
        self.url, self.node_map, self.label = url, dict(node_map), label
        self.security, self.user, self.password, self.timeout = security, user, password, timeout
        self._client: Any = None
        self._types: dict[str, Any] = {}

    async def connect(self) -> "OpcUaAdapter":
        from asyncua import Client
        c = Client(self.url, timeout=self.timeout)
        if self.user:
            c.set_user(self.user)
            c.set_password(self.password or "")
        if self.security:                         # e.g. "Basic256Sha256,SignAndEncrypt,cert.der,key.pem"
            await c.set_security_string(self.security)
        await c.connect()
        self._client = c
        return self

    def _node(self, tag: str):
        if tag not in self.node_map:
            raise KeyError(f"tag {tag!r} has no node id in the map")
        return self._client.get_node(self.node_map[tag])

    async def read(self, tag: str) -> Reading:
        dv = await self._node(tag).read_data_value()
        if dv.StatusCode is not None and not dv.StatusCode.is_good():
            raise IOError(f"{tag}: bad status {dv.StatusCode}")
        ts = dv.SourceTimestamp or dv.ServerTimestamp
        self._types.setdefault(tag, dv.Value.VariantType)
        return Reading(tag, float(dv.Value.Value), ts.timestamp() if ts else None, time.monotonic(), self.label)

    async def write(self, tag: str, value: float) -> None:
        from asyncua import ua
        node = self._node(tag)
        if tag not in self._types:
            self._types[tag] = (await node.read_data_value()).Value.VariantType
        vt = self._types[tag]
        why = self.validate(tag, value)
        if why:                                   # OT-D05: never round or coerce: the checked value is the written value
            raise ValueError(why)
        v: Any = bool(value) if vt == ua.VariantType.Boolean else int(value) if vt in _INT else float(value)
        await node.write_value(ua.DataValue(ua.Variant(v, vt)))

    def validate(self, tag: str, value: float) -> str | None:
        if tag not in self.node_map:
            return f"tag {tag!r} is not mapped to a node"
        if value != value or value in (float("inf"), float("-inf")):
            return "value is not a finite number"
        vt = self._types.get(tag)
        if vt is not None:
            from asyncua import ua
            if vt == ua.VariantType.Boolean and value not in (0, 1):
                return f"{tag} is Boolean: value must be 0 or 1"
            if vt in _INT and not float(value).is_integer():
                return f"{tag} is an integer node: value must be whole (no rounding)"
        return None

    async def close(self) -> None:
        if self._client is not None:
            await self._client.disconnect()
            self._client = None
