"""In-session composer build (not a governed battle): read-only DNP3 / IEC 61850 / BACnet / EtherNet-IP adapters against
the in-process SimPointReader. These prove the read path, scaling, timestamp handling, validation and the read-only
write refusal. They are NOT device-proven - no real outstation/IED/controller is contacted (see docs/OT.md)."""
import pytest

from iaiso_integrations.ot.adapters.readonly import (BacnetAdapter, BacnetPoint, Dnp3Adapter, Dnp3Point, EipTag,
                                                     EtherNetIpAdapter, Iec61850Adapter, Iec61850Point, ReadOnlyError,
                                                     SimPointReader)


async def test_dnp3_read_scales_and_keeps_source_ts():
    pts = {"Flow": Dnp3Point(group=30, index=4, scale=0.1)}
    sim = SimPointReader({pts["Flow"].addr: 1234.0}, source_ts=1700000000.0)
    a = Dnp3Adapter(sim, pts, label="simulated")
    r = await a.read("Flow")
    assert r.value == 123.4 and r.label == "simulated" and r.source_ts == 1700000000.0
    await a.close()


async def test_iec61850_keeps_timestamp_bacnet_and_eip_drop_it():
    iec = Iec61850Adapter(SimPointReader({Iec61850Point("IED1/MMXU1.TotW.mag.f").addr: 500.0}, source_ts=42.0),
                          {"P": Iec61850Point("IED1/MMXU1.TotW.mag.f")}, label="simulated")
    assert (await iec.read("P")).source_ts == 42.0                       # IEC 61850 carries a timestamp
    bac = BacnetAdapter(SimPointReader({BacnetPoint("analogInput", 1).addr: 21.5}, source_ts=42.0),
                        {"T": BacnetPoint("analogInput", 1)}, label="simulated")
    assert (await bac.read("T")).source_ts is None                       # BACnet present-value has none
    eip = EtherNetIpAdapter(SimPointReader({EipTag("Main.Flow").addr: 7.0}, source_ts=42.0),
                            {"F": EipTag("Main.Flow")}, label="simulated")
    assert (await eip.read("F")).source_ts is None


async def test_writes_are_refused_read_only():
    a = Dnp3Adapter(SimPointReader({}), {"X": Dnp3Point(30, 0)}, label="simulated")
    with pytest.raises(ReadOnlyError, match="read-only until reviewed"):
        await a.write("X", 1.0)


def test_validate_catches_unmapped_and_nonfinite():
    a = BacnetAdapter(SimPointReader({}), {"T": BacnetPoint("analogInput", 1)}, label="simulated")
    assert a.validate("T", 21.0) is None
    assert "not mapped" in a.validate("Nope", 1.0)
    assert "finite" in a.validate("T", float("inf"))
    assert "single-precision" in a.validate("T", 1e40)


async def test_unmapped_read_raises():
    a = EtherNetIpAdapter(SimPointReader({}), {"F": EipTag("Main.Flow")}, label="simulated")
    with pytest.raises(KeyError, match="not mapped"):
        await a.read("Other")
