import asyncio

from iaiso_integrations.ot import ConduitGateway, OneWayPublisher, TagPolicy
from iaiso_integrations.ot.adapters.readonly import (BacnetAdapter, Dnp3Adapter, EtherNetIpAdapter, Iec61850Adapter,
                                                     ReadOnlyError, SimPointReader)
from test_ot_gateway import MemPlant

import pytest


async def test_publisher_is_outbound_only(make_gov):
    out = []
    gw = ConduitGateway(MemPlant(), "site1", {"Pump": TagPolicy(0, 80)}, make_gov())
    pub = OneWayPublisher(gw, out.append, interval_s=0.01)
    msg = await pub.publish_once()
    assert out == [msg] and msg["tags"]["Pump"]["value"] == 40.0 and msg["tags"]["Pump"]["label"] == "simulated"
    public = {n for n in dir(pub) if not n.startswith("_")}
    assert public == {"gateway", "sink", "interval", "publish_once", "run"}     # nothing the AI zone can call into
    stop = asyncio.Event()
    task = asyncio.create_task(pub.run(stop))
    await asyncio.sleep(0.05)
    stop.set()
    await task
    assert len(out) >= 2


async def test_readonly_protocols_refuse_writes():
    # DNP3, IEC 61850, BACnet and EtherNet/IP are read-only until reviewed: reads work (here against a simulator),
    # writes refuse. They are not device-proven - see docs/OT.md.
    for cls in (Dnp3Adapter, Iec61850Adapter, BacnetAdapter, EtherNetIpAdapter):
        a = cls(SimPointReader({}), {}, label="simulated")
        with pytest.raises(ReadOnlyError, match="read-only until reviewed"):
            await a.write("Pump", 10.0)
