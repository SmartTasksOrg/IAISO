"""Battle 4 round 3: switch adapter (B4-NET-D01..D08) on a reduced extract of sonic-utilities' public mock tables
(tests/fixtures/gauge/sonic_mock_extract.json, Apache-2.0, attributed in the file). Second snapshots are the same data
with counters moved by the tests, so everything here is labelled replayed or simulated."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from iaiso_integrations.gauge.broadcom.switch import SwitchSampler, _expand, capacity, from_sonic

FIX = json.loads((Path(__file__).parent / "fixtures" / "gauge" / "sonic_mock_extract.json").read_text())


def _snap(ts=100.0, counters_db=None, config_db=None, state_db=None):
    return from_sonic(counters_db or FIX["counters_db"], config_db or FIX["config_db"], state_db or FIX["state_db"], ts=ts)


def _queue_oid(name):
    return FIX["counters_db"]["COUNTERS_QUEUE_NAME_MAP"][name]


# ------------------------------------------------------------------ capacity (B4-NET-D02)

@pytest.mark.parametrize("n,fraction", [(0, 1 / 2), (-1, 1 / 3), (-2, 1 / 5), (3, 8 / 9), (1, 2 / 3)])
def test_dynamic_threshold_capacity(n, fraction):
    assert capacity(9_000_000, {"dynamic": n}) == pytest.approx(9_000_000 * fraction)


def test_static_threshold_capacity():
    assert capacity(1000, {"static": 300}) == 300.0
    assert capacity(1000, {"static": 0}) == 1000.0          # SAI: 0 means no limit -> the pool
    assert capacity(1000, None) == 1000.0
    assert capacity(None, {"dynamic": 0}) is None and capacity(0, {"static": 5}) is None


def test_dynamic_queue_can_reach_high_only_against_its_own_capacity():
    """REJECT pool-size capacity: a dynamic_th -1 queue can never hold more than a third of the pool."""
    pool, cap = 9_000_000, capacity(9_000_000, {"dynamic": -1})
    s = SwitchSampler(provenance="simulated")
    snap = {"ts": 1.0, "pools": {"p": {"size": pool}}, "queues": {"Ethernet0:3": {"pool": "p", "threshold": {"dynamic": -1},
            "bound": True, "watermark": int(cap * 0.95), "watermark_semantics": "periodic_watermark"}}}
    res = s.sample(snap).evaluate(now=1.0)
    assert res["band"] == "high" and res["dominant"] == "switch.queue.Ethernet0:3.watermark"
    naive = (cap * 0.95 / pool - 0.5) / 0.4
    assert naive < 0                                         # against the pool it would read zero


@pytest.mark.parametrize("key,want", [("BUFFER_QUEUE|Ethernet0|3-4", ["Ethernet0:3", "Ethernet0:4"]),
                                      ("BUFFER_PG|Ethernet0|0", ["Ethernet0:0"]),
                                      ("BUFFER_QUEUE|Ethernet0,Ethernet4|3", ["Ethernet0:3", "Ethernet4:3"]),
                                      ("BUFFER_QUEUE|Ethernet0|x-4", []), ("BUFFER_QUEUE|Ethernet0", []),
                                      ("BUFFER_QUEUE|../../etc|3", [])])
def test_expand_binding_keys(key, want):
    assert _expand(key) == want


# ------------------------------------------------------------------ SONiC dump -> snapshot

def test_from_sonic_reads_the_public_mock_tables():
    snap = _snap()
    assert set(snap["pools"]) >= {"egress_lossless_pool", "egress_lossy_pool", "ingress_lossless_pool"}
    assert snap["pools"]["egress_lossless_pool"]["size"] == 13945824
    assert snap["pools"]["egress_lossy_pool"]["size"] is None             # dynamic pool without a configured size
    q3 = snap["queues"]["Ethernet0:3"]
    assert q3["pool"] == "egress_lossless_pool" and q3["threshold"] == {"dynamic": 0} and q3["bound"]
    assert q3["pfcwd"] == "stormed" and q3["watermark_semantics"] == "persistent_watermark"
    assert {"SAI_QUEUE_STAT_DROPPED_PACKETS", "SAI_QUEUE_STAT_WRED_ECN_MARKED_PACKETS"} <= set(q3["counters"])
    assert "SAI_PORT_STAT_PFC_3_RX_PKTS" in snap["ports"]["Ethernet0"]["counters"]


def test_periodic_watermarks_win_over_persistent():
    cd = copy.deepcopy(FIX["counters_db"])
    oid = _queue_oid("Ethernet0:3")
    cd[f"PERIODIC_WATERMARKS:{oid}"] = {"SAI_QUEUE_STAT_SHARED_WATERMARK_BYTES": "5000000"}
    cd[f"PERSISTENT_WATERMARKS:{oid}"] = {"SAI_QUEUE_STAT_SHARED_WATERMARK_BYTES": "1"}
    q3 = _snap(counters_db=cd)["queues"]["Ethernet0:3"]
    assert (q3["watermark"], q3["watermark_semantics"]) == (5000000, "periodic_watermark")


def test_unsafe_names_are_skipped():
    cd = copy.deepcopy(FIX["counters_db"])
    cd["COUNTERS_QUEUE_NAME_MAP"]["../../x:1"] = "oid:0x1"
    assert "../../x:1" not in _snap(counters_db=cd)["queues"]


# ------------------------------------------------------------------ sampling

def test_first_snapshot_storm_dominates_and_rates_prime():
    r = SwitchSampler().sample(_snap())
    res = r.evaluate(now=100.0)
    assert res["gauge"] == 1.0 and res["dominant"] == "switch.queue.Ethernet0:3.pfcwd" and res["provenance"] == "replayed"
    assert res["invalid"] == [] and not any(s["class"] == "rate" for s in r.signals)
    assert any(v.startswith("priming") for v in r.unavailable.values())
    assert "switch.queue.Ethernet0:3.watermark:persistent_watermark" in res["flags"]


def test_unknown_capacity_is_unavailable_not_invalid():
    r = SwitchSampler().sample(_snap())
    assert r.unavailable["switch.pool.egress_lossy_pool.watermark"].startswith("pool size unknown")
    assert any(k.endswith(".watermark") and v.startswith("capacity unknown") for k, v in r.unavailable.items())


def _moved(delta_drops=0, delta_ecn=0, delta_pfc=0, drop_reset=False, ts=110.0):
    cd = copy.deepcopy(FIX["counters_db"])
    q = cd[f"COUNTERS:{_queue_oid('Ethernet0:3')}"]
    q["SAI_QUEUE_STAT_DROPPED_PACKETS"] = "0" if drop_reset else str(int(q["SAI_QUEUE_STAT_DROPPED_PACKETS"]) + delta_drops)
    q["SAI_QUEUE_STAT_WRED_ECN_MARKED_PACKETS"] = str(int(q["SAI_QUEUE_STAT_WRED_ECN_MARKED_PACKETS"]) + delta_ecn)
    q["PFC_WD_STATUS"] = "operational"
    p = cd[f"COUNTERS:{FIX['counters_db']['COUNTERS_PORT_NAME_MAP']['Ethernet0']}"]
    p["SAI_PORT_STAT_PFC_3_RX_PKTS"] = str(int(p["SAI_PORT_STAT_PFC_3_RX_PKTS"]) + delta_pfc)
    return _snap(ts=ts, counters_db=cd)


def test_second_snapshot_gives_rates():
    s = SwitchSampler()
    s.sample(_snap(ts=100.0))
    res = s.sample(_moved(delta_drops=1000, delta_pfc=50_000, ts=110.0)).evaluate(now=110.0)
    c = res["contributions"]
    assert c["switch.queue.Ethernet0:3.drops"] == pytest.approx(1 - 2.718281828459045 ** -1)      # 100/s at scale 100
    assert c["switch.port.Ethernet0.pfc3_rx"] == pytest.approx(1 - 2.718281828459045 ** -5)      # 5000/s at scale 1000
    assert c["switch.queue.Ethernet0:3.pfcwd"] == 0.0 and res["dominant"] == "switch.port.Ethernet0.pfc3_rx"


def test_ecn_marks_are_weighted_half():
    s = SwitchSampler()
    s.sample(_snap(ts=100.0))
    res = s.sample(_moved(delta_ecn=10 ** 9, ts=110.0)).evaluate(now=110.0)
    assert res["contributions"]["switch.queue.Ethernet0:3.ecn_marked"] == pytest.approx(0.5)


def test_counter_clear_is_a_reset_not_a_spike():
    s = SwitchSampler()
    s.sample(_snap(ts=100.0))
    res = s.sample(_moved(drop_reset=True, ts=110.0)).evaluate(now=110.0)
    assert "switch.queue.Ethernet0:3.drops" in res["resets"] and res["contributions"]["switch.queue.Ethernet0:3.drops"] == 0.0


def test_bad_counter_is_unavailable_and_reprimes():
    s = SwitchSampler()
    s.sample(_snap(ts=100.0))
    cd = copy.deepcopy(FIX["counters_db"])
    cd[f"COUNTERS:{_queue_oid('Ethernet0:3')}"]["SAI_QUEUE_STAT_DROPPED_PACKETS"] = "12abc"
    r = s.sample(_snap(ts=110.0, counters_db=cd))
    assert "switch.queue.Ethernet0:3.drops" in r.unavailable
    assert not any(x["id"] == "switch.queue.Ethernet0:3.drops" for x in s.sample(_snap(ts=120.0)).signals)


def test_unknown_pfcwd_status_fails_closed():
    cd = copy.deepcopy(FIX["counters_db"])
    cd[f"COUNTERS:{_queue_oid('Ethernet0:3')}"]["PFC_WD_STATUS"] = "confused"
    res = SwitchSampler().sample(_snap(counters_db=cd)).evaluate(now=100.0)
    assert {"id": "switch.queue.Ethernet0:3.pfcwd", "reason": "unknown_state"} in res["invalid"] and res["gauge"] == 1.0


def test_asic_temperature_is_metadata():
    r = SwitchSampler(provenance="simulated").sample(
        _snap(state_db={"ASIC_TEMPERATURE_INFO": {"maximum_temperature": "71.5", "average_temperature": "64"}}))
    meta = {s["id"]: s for s in r.signals if s["class"] == "metadata"}
    assert meta["switch.asic.maximum_temperature"]["value"] == 71.5 and meta["switch.asic.maximum_temperature"]["provenance"] == "simulated"


def test_sampler_validation():
    with pytest.raises(ValueError):
        SwitchSampler(provenance="guessed")
    with pytest.raises(ValueError):
        SwitchSampler().sample({"pools": {}})        # no timestamp


@pytest.mark.parametrize("key", ["BUFFER_QUEUE|Ethernet0|0-1000000000000", "BUFFER_QUEUE|Ethernet0|0-64",
                                 "BUFFER_QUEUE|Ethernet0|5-3", "BUFFER_QUEUE|Ethernet0|\u00b2",
                                 "BUFFER_QUEUE|" + ",".join(f"Ethernet{i}" for i in range(513)) + "|0"])
def test_expand_is_bounded(key):                                          # battle 4 recheck F2
    import time
    t0 = time.monotonic()
    assert _expand(key) == [] and time.monotonic() - t0 < 0.5


def test_dump_with_too_many_bound_objects_is_refused():                   # battle 4 recheck F2
    config = {"BUFFER_QUEUE|" + ",".join(f"Ethernet{k * 512 + i}" for i in range(512)) + "|0-63": {"profile": "p"}
              for k in range(3)}                                          # 3 x 512 x 64 = 98,304 objects
    with pytest.raises(ValueError, match="more than"):
        from_sonic({}, config, None, ts=1.0)


def test_pool_names_are_sanitised_and_bracket_references_resolve():   # B4-VER-n1
    config = {"BUFFER_POOL|egress_pool": {"size": "1000"}, "BUFFER_POOL|../evil": {"size": "1"}, "BUFFER_POOL|a b": {"size": "1"},
              "BUFFER_PROFILE|prof": {"pool": "[BUFFER_POOL|egress_pool]", "dynamic_th": "0"},
              "BUFFER_PROFILE|other": {"pool": "[BUFFER_PROFILE|egress_pool]", "dynamic_th": "0"},
              "BUFFER_QUEUE|Ethernet0|3": {"profile": "[BUFFER_PROFILE|prof]"},
              "BUFFER_QUEUE|Ethernet0|4": {"profile": "other"}}
    counters = {"COUNTERS_QUEUE_NAME_MAP": {"Ethernet0:3": "oid:1", "Ethernet0:4": "oid:2"},
                "COUNTERS_BUFFER_POOL_NAME_MAP": {"../x": "oid:9", "egress_pool": "oid:8"}}
    snap = from_sonic(counters, config, None, ts=1.0)
    assert set(snap["pools"]) == {"egress_pool"}
    assert snap["queues"]["Ethernet0:3"]["pool"] == "egress_pool"
    assert snap["queues"]["Ethernet0:4"]["pool"] is None                  # a reference to the wrong table is not a pool


@pytest.mark.parametrize("snap", [{"ts": 1.0, "pools": []}, {"ts": 1.0, "queues": {"q": "x"}},
                                  {"ts": 1.0, "queues": {"q": {"counters": {"SAI_NOT_A_STAT": "1"}}}},
                                  {"ts": 1.0, "pools": {"p": {"size": 10, "counters": {1: "1", "a": "2"}}}},
                                  {"ts": 1.0, "queues": {"q": {"bound": True, "pool": "p", "threshold": {"dynamic": 10 ** 6},
                                                               "watermark": 5}}, "pools": {"p": {"size": 100}}}])
def test_malformed_snapshot_parts_are_unavailable(snap):                # B4-VER-M6
    r = SwitchSampler().sample(snap)
    assert r.unavailable


@pytest.mark.parametrize("args", [([], {}), ({}, []), ({"COUNTERS_QUEUE_NAME_MAP": []}, {1: {}}), ("x", "y")])
def test_from_sonic_raises_only_value_error(args):                      # B4-VER-M6
    try:
        from_sonic(*args, None, ts=1.0)
    except ValueError:
        pass


def test_fixture_is_attributed():
    assert FIX["_license"].startswith("Apache-2.0") and "sonic-utilities" in FIX["_source"]
