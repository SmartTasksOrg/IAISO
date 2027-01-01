"""Read-only plant adapters for DNP3, IEC 61850, BACnet/IP and EtherNet/IP - CIP (in-session composer build, not a
governed battle).

**Not device-proven.** These adapters implement the read path, point addressing, value scaling and validation, and are
tested against an in-process simulator - but nothing here has been run against a real DNP3 outstation, IEC 61850 IED,
BACnet controller or Logix/CIP device. Per the OT guidance, they are **read-only until reviewed**: `write()` refuses
with a clear error. To put one into service, supply a `PointReader` that talks to your device over its protocol stack
(a reviewed C/Rust or vendor library - no maintained pure-Python stack for these is pinned in the corpus), run the
read path against the device, review the write path, and only then enable writes. A device-test checklist is in
docs/OT.md.

The device stack is injected as a `PointReader` so the adapters are testable offline; this module imports no protocol
library. `SimPointReader` is the labelled simulator used by the tests.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Hashable, Protocol

from .base import Reading


class ReadOnlyError(RuntimeError):
    """Raised by write(): these adapters are read-only until their write path has been reviewed against a device."""


class PointReader(Protocol):
    """The minimal device interface an adapter needs: read one point by its protocol address, returning the engineering
    value and the device/source timestamp (None when the protocol or point carries none)."""

    async def read_point(self, addr: Hashable) -> tuple[float, float | None]: ...

    async def close(self) -> None: ...


class SimPointReader:
    """A labelled in-process device: returns recorded values by address. Use it to exercise an adapter offline; the
    adapter's `label` should be "simulated" so no reading pretends to be measured."""

    def __init__(self, values: dict[Hashable, float], *, source_ts: float | None = None):
        self._values = dict(values)
        self._ts = source_ts

    async def read_point(self, addr: Hashable) -> tuple[float, float | None]:
        if addr not in self._values:
            raise KeyError(f"simulated device has no point at {addr!r}")
        return self._values[addr], self._ts

    def set(self, addr: Hashable, value: float) -> None:
        self._values[addr] = value

    async def close(self) -> None:
        pass


def _finite(value: float) -> str | None:
    if not isinstance(value, (int, float)) or math.isnan(value) or value in (float("inf"), float("-inf")):
        return "value is not a finite number"
    return None


def _float32(value: float) -> str | None:
    if abs(value) > 3.4028235e38:
        return "value is out of the IEEE-754 single-precision range used on the wire"
    return None


@dataclass(frozen=True)
class Dnp3Point:
    group: int                    # DNP3 object group (30 = analog input, 32 = analog input event, ...)
    index: int
    scale: float = 1.0

    @property
    def addr(self) -> Hashable:
        return ("dnp3", self.group, self.index)

    def representable(self, value: float) -> str | None:
        return _finite(value)


@dataclass(frozen=True)
class Iec61850Point:
    reference: str                # e.g. "IED1/MMXU1.TotW.mag.f"
    fc: str = "MX"                # functional constraint (MX measured, ST status, SP setpoint, ...)
    scale: float = 1.0

    @property
    def addr(self) -> Hashable:
        return ("iec61850", self.reference, self.fc)

    def representable(self, value: float) -> str | None:
        return _finite(value) or _float32(value)


@dataclass(frozen=True)
class BacnetPoint:
    object_type: str              # e.g. "analogInput"
    instance: int
    prop: str = "presentValue"
    scale: float = 1.0

    @property
    def addr(self) -> Hashable:
        return ("bacnet", self.object_type, self.instance, self.prop)

    def representable(self, value: float) -> str | None:
        return _finite(value) or _float32(value)   # BACnet present-value is REAL (float32)


@dataclass(frozen=True)
class EipTag:
    name: str                     # Logix tag name, e.g. "Program:Main.FlowRate", or "class:instance:attr" path
    scale: float = 1.0

    @property
    def addr(self) -> Hashable:
        return ("eip", self.name)

    def representable(self, value: float) -> str | None:
        return _finite(value)


class _ReadOnlyAdapter:
    protocol = "?"
    has_source_ts = False

    def __init__(self, client: PointReader, points: dict, *, label: str = "measured"):
        self.client, self.points, self.label = client, dict(points), label

    async def read(self, tag: str) -> Reading:
        if tag not in self.points:
            raise KeyError(f"tag {tag!r} is not mapped to a {self.protocol} point")
        p = self.points[tag]
        value, ts = await self.client.read_point(p.addr)
        return Reading(tag, value * p.scale, ts if self.has_source_ts else None, time.monotonic(), self.label)

    async def write(self, tag: str, value: float) -> None:
        raise ReadOnlyError(
            f"{self.protocol} writes are not enabled in iaiso-integrations (read-only until reviewed; see docs/OT.md)")

    def validate(self, tag: str, value: float) -> str | None:
        if tag not in self.points:
            return f"tag {tag!r} is not mapped to a {self.protocol} point"
        return self.points[tag].representable(value)

    async def close(self) -> None:
        await self.client.close()


class Dnp3Adapter(_ReadOnlyAdapter):
    protocol = "DNP3"
    has_source_ts = True          # DNP3 analog/binary input events carry a device timestamp


class Iec61850Adapter(_ReadOnlyAdapter):
    protocol = "IEC 61850"
    has_source_ts = True          # IEC 61850 data attributes carry a quality timestamp (t)


class BacnetAdapter(_ReadOnlyAdapter):
    protocol = "BACnet/IP"
    has_source_ts = False         # BACnet present-value has no inherent timestamp


class EtherNetIpAdapter(_ReadOnlyAdapter):
    protocol = "EtherNet/IP"
    has_source_ts = False         # CIP tag reads have no inherent timestamp


__all__ = ["ReadOnlyError", "PointReader", "SimPointReader", "Dnp3Point", "Iec61850Point", "BacnetPoint", "EipTag",
           "Dnp3Adapter", "Iec61850Adapter", "BacnetAdapter", "EtherNetIpAdapter"]
