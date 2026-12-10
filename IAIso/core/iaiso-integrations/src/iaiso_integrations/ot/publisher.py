"""One-way push of process data out of the control zone (CISA AI-in-OT principles 2 and 4: push-based, no
persistent inbound access). The sink is any callable that sends outward (a queue, an HTTPS POST, a data diode
writer); the publisher exposes nothing that the AI zone can call."""
from __future__ import annotations

import asyncio
import time
from typing import Callable

from .gateway import ConduitGateway


class OneWayPublisher:
    def __init__(self, gateway: ConduitGateway, sink: Callable[[dict], None], interval_s: float = 1.0):
        self.gateway, self.sink, self.interval = gateway, sink, interval_s

    async def publish_once(self) -> dict:
        snap = await self.gateway.refresh()
        msg = {"site": self.gateway.site, "published_at": time.time(),
               "tags": {t: {"value": r.value, "source_ts": r.source_ts, "label": r.label} for t, r in snap.items()}}
        self.sink(msg)
        return msg

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            await self.publish_once()
            try:
                await asyncio.wait_for(stop.wait(), self.interval)
            except asyncio.TimeoutError:
                pass
