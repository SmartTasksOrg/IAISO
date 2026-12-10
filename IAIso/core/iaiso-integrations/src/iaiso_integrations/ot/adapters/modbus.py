"""Modbus TCP adapter (pymodbus). Modbus has no authentication and no timestamps: the gateway must be the only
host allowed to reach the PLC's port (network isolation, B2-R05), and freshness means 'the last read succeeded'."""
from __future__ import annotations

import math

import time
from dataclasses import dataclass

from .base import Reading


@dataclass(frozen=True)
class Register:
    address: int
    scale: float = 1.0           # engineering value = raw * scale
    signed: bool = False
    unit_id: int = 1


class ModbusAdapter:
    def __init__(self, host: str, port: int, registers: dict[str, Register], *, label: str = "measured", timeout: float = 3.0):
        try:
            from pymodbus.client import AsyncModbusTcpClient  # noqa: F401
        except ImportError as e:  # pragma: no cover
            raise ImportError("needs the 'modbus' extra of iaiso-integrations, installed from your clone (README 'Install')") from e
        self.host, self.port, self.registers, self.label, self.timeout = host, port, dict(registers), label, timeout
        self._client = None

    async def connect(self) -> "ModbusAdapter":
        from pymodbus.client import AsyncModbusTcpClient
        self._client = AsyncModbusTcpClient(self.host, port=self.port, timeout=self.timeout)
        if not await self._client.connect():
            raise ConnectionError(f"modbus {self.host}:{self.port} unreachable")
        return self

    def _raw(self, tag: str, value: float) -> int:
        r = self.registers[tag]
        x = value / r.scale
        if not math.isfinite(x) or abs(x) > 1e6:      # OT-D09: huge values overflowed int() instead of being refused
            raise ValueError("out of register range")
        raw = int(round(x))
        if r.signed:
            if not -32768 <= raw <= 32767:
                raise ValueError("out of int16 range")
            return raw & 0xFFFF
        if not 0 <= raw <= 65535:
            raise ValueError("out of uint16 range")
        return raw

    def validate(self, tag: str, value: float) -> str | None:
        if tag not in self.registers:
            return f"tag {tag!r} is not mapped to a register"
        if value != value or value in (float("inf"), float("-inf")):
            return "value is not a finite number"
        try:
            raw = self._raw(tag, value)
        except ValueError as e:
            return f"value {value} cannot be encoded for {tag}: {e}"
        back = (raw - 65536 if self.registers[tag].signed and raw > 32767 else raw) * self.registers[tag].scale
        if abs(back - value) > 1e-9 * max(1.0, abs(value)):
            # OT-D10: the register holds `back`, not `value`; the gateway checked `value`, so anything not exactly
            # representable is refused (it could pass max or max_step after rounding)
            return f"value {value} is not representable at scale {self.registers[tag].scale} (nearest {back:g})"
        return None

    async def read(self, tag: str) -> Reading:
        r = self.registers[tag]
        rr = await self._client.read_holding_registers(r.address, count=1, device_id=r.unit_id)
        if rr.isError():
            raise IOError(f"{tag}: modbus error {rr}")
        raw = rr.registers[0]
        if r.signed and raw > 32767:
            raw -= 65536
        return Reading(tag, raw * r.scale, None, time.monotonic(), self.label)

    async def write(self, tag: str, value: float) -> None:
        r = self.registers[tag]
        wr = await self._client.write_register(r.address, self._raw(tag, value), device_id=r.unit_id)
        if wr.isError():
            raise IOError(f"{tag}: modbus write error {wr}")

    async def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
