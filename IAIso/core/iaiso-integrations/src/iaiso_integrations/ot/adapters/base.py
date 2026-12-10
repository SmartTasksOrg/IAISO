from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Reading:
    tag: str
    value: float
    source_ts: float | None      # timestamp from the device or server when the protocol has one
    read_at: float               # local monotonic time of the successful read
    label: str = "measured"      # measured | simulated: a simulator says so


class PlantAdapter(Protocol):
    label: str

    async def read(self, tag: str) -> Reading: ...

    async def write(self, tag: str, value: float) -> None: ...

    def validate(self, tag: str, value: float) -> str | None:
        """None if the value is representable for this tag on the wire, else a reason (unit/encoding confusion)."""
        ...

    async def close(self) -> None: ...
