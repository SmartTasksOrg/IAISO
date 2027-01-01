"""Battle 4 round 6: PSI (B4-X-D01), node gauge (D02), roll-up (D03), tighten-only gauge profiles (D04), and an
end-to-end run with every adapter family on one gauge. Fake trees and replayed/simulated sources only."""
from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from iaiso_integrations.gauge import AdapterReading
from iaiso_integrations.gauge.accelerator import AcceleratorSampler, report_from_gpu_sample
from iaiso_integrations.gauge.broadcom import soc
from iaiso_integrations.gauge.broadcom.switch import SwitchSampler, from_sonic
from iaiso_integrations.gauge.fleet import LEVELS, STATISTICS, GaugeProfile, NodeGauge, rollup
from iaiso_integrations.gauge.linux import parse_psi, psi
from iaiso_integrations.gauge.vmware import vsphere_signals
from iaiso_integrations.gpu.backends import SimulatedBackend

PSI_OK = "some avg10=12.50 avg60=3.00 avg300=1.00 total=123\nfull avg10=12.50 avg60=1.00 avg300=0.50 total=45\n"


def _proc(tmp_path, cpu="some avg10=70.00 avg60=10.00 avg300=1.00 total=9\n", memory=PSI_OK, io=None):
    d = tmp_path / "pressure"
    d.mkdir(parents=True, exist_ok=True)
    for name, text in (("cpu", cpu), ("memory", memory), ("io", io)):
        if text is not None:
            (d / name).write_text(text)
    return str(tmp_path)


# ------------------------------------------------------------------ PSI

def test_parse_psi():
    assert parse_psi(PSI_OK) == {"some": 12.5, "full": 12.5}


@pytest.mark.parametrize("bad", ["some avg10=1.0 avg60=0.00 avg300=0.00 total=1", "some avg10=101.00 avg60=0.00 avg300=0.00 total=1",
                                 "some avg10=1.00 avg60=0.00 avg300=0.00 total=1\nsome avg10=1.00 avg60=0.00 avg300=0.00 total=1",
                                 "weird avg10=1.00 avg60=0.00 avg300=0.00 total=1"])
def test_parse_psi_is_strict(bad):
    with pytest.raises(ValueError):
        parse_psi(bad)


def test_psi_signals(tmp_path):
    r = psi(_proc(tmp_path), now=5.0)
    res = r.evaluate(now=5.0)
    c = res["contributions"]
    assert c["psi.cpu.some"] == 1.0 and c["psi.memory.full"] == pytest.approx((0.125 - 0.05) / 0.25)
    assert c["psi.memory.some"] == 0.0 and res["provenance"] == "simulated"
    assert set(r.unavailable) == {"psi.io.some", "psi.io.full"}                  # no io file: unavailable, not zero


def test_psi_missing_full_line_is_unavailable(tmp_path):
    r = psi(_proc(tmp_path, memory="some avg10=1.00 avg60=0.00 avg300=0.00 total=1\n"), now=1.0)
    assert r.unavailable["psi.memory.full"] == "no 'full' line"


def test_psi_on_this_host_never_raises():
    r = psi()
    assert all(s["provenance"] == "measured" for s in r.signals)


# ------------------------------------------------------------------ profiles

def test_profile_validation():
    for bad in ({"escalation_threshold": 0.4, "elevated_threshold": 0.5}, {"fail_policy": "ignore"}, {"max_age": 0},
                {"statistic": {"fleet": "median"}}, {"statistic": {"galaxy": "max"}}, {"required": "x"}, {"escalation": 0.5}):
        with pytest.raises(ValueError):
            GaugeProfile.from_json(bad)


def test_compose_is_tighten_only():
    base = GaugeProfile.from_json({"statistic": {"fleet": "mean", "organisation": "p95"}})
    ov = GaugeProfile.overlay_from_json({"escalation_threshold": 0.7, "elevated_threshold": 0.4, "fail_policy": "exclude",
                                 "required": ["soc.undervoltage"], "statistic": {"fleet": "p95", "jurisdiction": "mean"}, "max_age": 5})
    p = GaugeProfile.compose(base, ov)
    assert (p.escalation_threshold, p.elevated_threshold, p.fail_policy, p.max_age) == (0.7, 0.4, "fail_closed", 5)
    assert p.required == {"soc.undervoltage"} and p.statistic == {"fleet": "p95", "organisation": "p95", "jurisdiction": "max"}


def test_empty_overlay_changes_nothing():
    """Found while writing round 6: from_json's (strict) defaults made any overlay tighten fields it never named."""
    base = GaugeProfile.from_json({"escalation_threshold": 0.95, "elevated_threshold": 0.6, "fail_policy": "exclude",
                                   "max_age": 30, "statistic": {"fleet": "mean", "organisation": "p95", "jurisdiction": "mean"}})
    assert GaugeProfile.compose(base, GaugeProfile.overlay_from_json({})) == base
    only_req = GaugeProfile.compose(base, GaugeProfile.overlay_from_json({"required": ["x"]}))
    assert only_req.required == {"x"} and (only_req.escalation_threshold, only_req.statistic) == (0.95, base.statistic)
    naive = GaugeProfile.compose(base, GaugeProfile.from_json({"required": ["x"]}))
    assert naive.escalation_threshold == 0.85            # what the defect did: a silent tightening


def test_overlay_with_only_escalation_stays_valid():
    p = GaugeProfile.overlay_from_json({"escalation_threshold": 0.6})
    assert p.escalation_threshold == 0.6 and p.elevated_threshold < 0.6


@pytest.mark.parametrize("seed", range(100))
def test_an_overlay_never_loosens(seed):
    rng = random.Random(seed)

    def rand():
        e = rng.uniform(0.1, 0.9)
        return GaugeProfile(rng.uniform(e + 0.01, 1.0), e, rng.choice(["fail_closed", "exclude"]), rng.uniform(1, 60),
                            frozenset(rng.sample(["a", "b", "c", "d"], rng.randrange(0, 3))), {l: rng.choice(STATISTICS) for l in LEVELS})
    base, ov = rand(), rand()
    p = GaugeProfile.compose(base, ov)
    for q in (base, ov):
        assert p.escalation_threshold <= q.escalation_threshold and p.elevated_threshold <= q.elevated_threshold
        assert p.max_age <= q.max_age and q.required <= p.required
        assert all(STATISTICS.index(p.statistic[l]) <= STATISTICS.index(q.statistic[l]) for l in LEVELS)
        assert not (q.fail_policy == "fail_closed" and p.fail_policy != "fail_closed")


# ------------------------------------------------------------------ node gauge and roll-up

def _fixed(signals, unavailable=None):
    return lambda now: AdapterReading(signals=[dict(s, ts=now) for s in signals], unavailable=dict(unavailable or {}))


def _occ(i, v, prov="simulated"):
    return {"id": i, "class": "occupancy", "provenance": prov, "value": v, "capacity": 1.0}


def test_node_gauge_reports_a_broken_adapter_instead_of_failing():
    def broken(now):
        raise RuntimeError("driver gone")
    r = NodeGauge("n1", [_fixed([_occ("q", 0.7)]), broken]).read(now=10.0)
    assert any(k.startswith("adapter.") and "driver gone" in v for k, v in r["unavailable"].items())
    # B4-VER-m4: the broken adapter is a missing required signal, so the default fail_closed policy drives the node to 1
    assert r["adapter_failures"] == ["adapter.1.test_node_gauge_reports_a_broken_adapter_instead_of_failing.<locals>.broken"]
    assert r["result"]["gauge"] == 1.0 and r["result"]["missing"] == r["adapter_failures"]
    loose = NodeGauge("n1", [_fixed([_occ("q", 0.7)]), broken], GaugeProfile(fail_policy="exclude")).read(now=10.0)
    assert loose["result"]["gauge"] == pytest.approx(0.5) and loose["result"]["missing"] == loose["adapter_failures"]


def test_a_signal_cannot_stand_in_for_a_failed_adapter():               # battle 4 recheck F11
    def broken(now):
        raise RuntimeError("x")
    fid = "adapter.1.test_a_signal_cannot_stand_in_for_a_failed_adapter.<locals>.broken"
    r = NodeGauge("n1", [_fixed([_occ(fid, 0.1)]), broken]).read(now=10.0)
    assert r["result"]["gauge"] == 1.0 and r["result"]["missing"] == [fid] and "adapter.shadowed" in r["unavailable"]


def test_overlong_ids_are_named_in_unavailable():                       # battle 4 recheck F9
    long_id = "devlink." + "x" * 200
    r = NodeGauge("n1", [_fixed([_occ(long_id, 0.1)])]).read(now=10.0)
    assert r["result"]["gauge"] == 1.0 and any(long_id[:100] in v for v in r["unavailable"].values())


def test_node_gauge_adapter_returning_the_wrong_type_is_a_failure():   # B4-VER-m4
    r = NodeGauge("n1", [lambda now: {"signals": []}]).read(now=1.0)
    assert r["result"]["gauge"] == 1.0 and len(r["adapter_failures"]) == 1


def test_rollup_counts_unavailable_and_adapter_failures():             # B4-VER-m4
    def broken(now):
        raise OSError("gone")
    ok = NodeGauge("a", [_fixed([_occ("q", 0.1)])], groups={"fleet": "f"}).read(now=1.0)
    bad = NodeGauge("b", [_fixed([_occ("q", 0.1)]), broken], groups={"fleet": "f"}).read(now=1.0)
    f = rollup([ok, bad])["fleet"]["f"]
    assert f["adapter_failures"] == 1 and f["unavailable"] == 1 and f["value"] == 1.0 and f["worst_node"] == "b"


@pytest.mark.parametrize("section", [[], "x", {"required": ["#0"]}, {"required": ["a\u0000b"]}, {"required": [""]},
                                     {"statistic": []}, {"escalation_threshold": 10 ** 400}, {"max_age": "1"}])
def test_profile_json_rejects_malformed_sections(section):              # B4-VER-M6: ValueError, never another error
    with pytest.raises(ValueError):
        GaugeProfile.from_json(section)
    with pytest.raises(ValueError):
        GaugeProfile.overlay_from_json(section)


def test_node_gauge_required_signal_missing_fails_closed():
    p = GaugeProfile.from_json({"required": ["soc.undervoltage"]})
    r = NodeGauge("n1", [_fixed([_occ("q", 0.1)])], p).read(now=1.0)
    assert r["result"]["gauge"] == 1.0 and r["result"]["missing"] == ["soc.undervoltage"]


def test_node_gauge_rejects_bad_names():
    with pytest.raises(ValueError):
        NodeGauge("../x", [])
    with pytest.raises(ValueError):
        NodeGauge("n", [], groups={"planet": "earth"})


def test_rollup_statistics_and_worst_node():
    reports = [NodeGauge(f"n{i}", [_fixed([_occ("q", v, prov)])], groups={"fleet": "lab", "organisation": "acme", "jurisdiction": "EU"}).read(now=1.0)
               for i, (v, prov) in enumerate([(0.95, "measured"), (0.6, "replayed"), (0.3, "measured")])]
    reports.append(NodeGauge("n9", [_fixed([_occ("q", 0.1)])], groups={"fleet": "edge", "jurisdiction": "US"}).read(now=1.0))
    tree = rollup(reports, GaugeProfile.from_json({"statistic": {"organisation": "mean"}}))
    lab = tree["fleet"]["lab"]
    assert lab["value"] == 1.0 and lab["band"] == "high" and lab["worst_node"] == "n0" and lab["worst_dominant"] == "q"
    assert lab["summary"]["provenance"] == "replayed" and lab["nodes"] == ["n0", "n1", "n2"]
    acme = tree["organisation"]["acme"]
    assert acme["statistic"] == "mean" and acme["value"] == pytest.approx((1.0 + 0.25 + 0.0) / 3)
    assert set(tree["jurisdiction"]) == {"EU", "US"} and tree["fleet"]["edge"]["band"] == "nominal"


# ------------------------------------------------------------------ every family on one gauge

def test_every_adapter_family_on_one_gauge(tmp_path):
    fix = json.loads((Path(__file__).parent / "fixtures" / "gauge" / "sonic_mock_extract.json").read_text())
    switch = SwitchSampler()
    t = [0.0]
    be = SimulatedBackend(["GeForce RTX 3090"], clock=lambda: t[0])
    be.set_load(0, 0.4)
    t[0] = 5.0
    gpu = AcceleratorSampler(ceiling="simulated")
    em = {"entity": {"Type": "HostSystem", "Value": "host-7"}, "sampleInfo": [{"interval": 20}],
          "value": [{"name": "cpu.usage.average", "unit": "percent", "instance": "", "value": [8000]}]}
    profile = GaugeProfile.from_json({"statistic": {"jurisdiction": "p95"}})
    groups = {"organisation": "acme", "jurisdiction": "EU"}
    nodes = [
        NodeGauge("pi5", [lambda now: soc.replay("throttled=0x2\n", now), lambda now: psi(_proc(tmp_path), now=now)], profile, {**groups, "fleet": "edge"}),
        NodeGauge("tor1", [lambda now: switch.sample(from_sonic(fix["counters_db"], fix["config_db"], {}, ts=now))], profile, {**groups, "fleet": "dc"}),
        NodeGauge("gpu-box", [lambda now: gpu.sample(report_from_gpu_sample(be.sample(0), be.label, be.signal_prefix, now))], profile, {**groups, "fleet": "dc"}),
        NodeGauge("esx7", [lambda now: vsphere_signals([em], ts=now)], profile, {**groups, "fleet": "dc"}),
    ]
    reports = [n.read(now=100.0) for n in nodes]
    by = {r["node"]: r["result"] for r in reports}
    assert by["pi5"]["dominant"] == "psi.cpu.some" and by["tor1"]["dominant"] == "switch.queue.Ethernet0:3.pfcwd"
    assert by["gpu-box"]["provenance"] == "simulated" and by["esx7"]["contributions"]["vsphere.HostSystem.host-7.cpu_usage"] == pytest.approx(0.75)
    assert all(r["invalid"] == [] for r in by.values())
    tree = rollup(reports, profile)
    eu = tree["jurisdiction"]["EU"]
    assert eu["summary"]["n"] == 4 and eu["statistic"] == "p95" and eu["band"] == "high"
    assert eu["summary"]["provenance"] == "replayed" and tree["fleet"]["dc"]["worst_node"] == "tor1"
