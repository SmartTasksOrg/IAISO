"""IAIso Pressure Gauge 1.0 (spec/gauge): properties beyond the conformance vectors, and the reading schema.

The vectors (tests/test_conformance.py::test_gauge_vector) pin exact results; these tests check properties that must
hold for every reading: G stays in [0, 1], signal order does not matter, fail_closed is never below exclude, a higher
occupancy never lowers the gauge, and the schema accepts the well-formed vector readings.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from iaiso import gauge
from iaiso.gauge import GaugeConfigError, aggregate, evaluate

SPEC = Path(__file__).resolve().parent.parent.parent / "spec" / "gauge"
VECTORS = json.loads((SPEC / "vectors.json").read_text(encoding="utf-8"))["vectors"]
EVAL = [v for v in VECTORS if v["kind"] == "evaluate"]


def _random_signal(rng: random.Random, i: int, now: float) -> dict:
    cls = rng.choice(["occupancy", "rate", "state", "metadata", "occupancy"])
    s = {"id": f"s{i}", "class": cls, "provenance": rng.choice(["measured", "simulated", "replayed", "emulated"]),
         "ts": now - rng.uniform(0, 15), "weight": rng.choice([1.0, 0.5, rng.random()])}
    if cls == "occupancy":
        s.update(value=rng.uniform(0, 1500), capacity=rng.choice([1000, 1.0, 7e9]))
    elif cls == "rate":
        prev = rng.randrange(0, 2 ** 40)
        s.update(prev_count=prev, count=prev + rng.randrange(0, 10 ** 6), prev_ts=s["ts"] - rng.uniform(0.1, 30),
                 scale=rng.choice([1.0, 100.0, 1e6]))
    elif cls == "state":
        s.update(value=rng.choice(["ok", "degraded", "failed", "rebuilding"]))
    if rng.random() < 0.05:
        s["capacity"] = 0                                                   # an invalid one now and then
    return s


@pytest.mark.parametrize("seed", range(200))
def test_gauge_properties_on_random_readings(seed: int) -> None:
    rng = random.Random(seed)
    now = 1000.0
    signals = [_random_signal(rng, i, now) for i in range(rng.randrange(0, 12))]
    closed = evaluate({"now": now}, signals)
    excluded = evaluate({"now": now, "fail_policy": "exclude"}, signals)
    assert 0.0 <= closed["gauge"] <= 1.0
    assert closed["gauge"] >= excluded["gauge"] - 1e-12                       # failing closed never lowers it
    shuffled = signals[:]
    rng.shuffle(shuffled)
    assert evaluate({"now": now}, shuffled) == closed                       # order does not matter
    assert (closed["dominant"] is None) == (closed["gauge"] == 0.0)
    if closed["dominant"] is not None:
        assert closed["contributions"][closed["dominant"]] == closed["gauge"]


@pytest.mark.parametrize("seed", range(50))
def test_occupancy_is_monotone(seed: int) -> None:
    rng = random.Random(seed)
    low = rng.uniform(0, 0.8)
    high = rng.uniform(low + 0.01, 1.0)
    cap = rng.choice([1.0, 1000.0, 3.2e10])
    values = sorted(rng.uniform(0, 1.3 * cap) for _ in range(20))
    gs = [evaluate({"now": 1.0}, [{"id": "q", "class": "occupancy", "provenance": "measured", "ts": 1.0,
                                   "value": v, "capacity": cap, "low": low, "high": high}])["gauge"] for v in values]
    assert gs == sorted(gs)


def test_rate_uses_full_64_bit_range() -> None:
    top = str(2 ** 64 - 1)
    r = evaluate({"now": 10.0}, [{"id": "c", "class": "rate", "provenance": "measured", "ts": 10.0, "prev_ts": 9.0,
                                  "prev_count": str(2 ** 64 - 101), "count": top, "scale": 100.0}])
    assert r["invalid"] == [] and r["resets"] == []
    assert r["gauge"] == pytest.approx(1 - 2.718281828459045 ** -1, abs=1e-12)


def test_counter_above_2_53_as_json_number_is_rejected() -> None:
    r = evaluate({"now": 10.0}, [{"id": "c", "class": "rate", "provenance": "measured", "ts": 10.0, "prev_ts": 9.0,
                                  "prev_count": 2 ** 53 + 2, "count": 2 ** 53 + 4, "scale": 1.0}])
    assert r["invalid"] == [{"id": "c", "reason": "bad_count"}]


def test_bad_config_is_rejected_not_evaluated() -> None:
    with pytest.raises(GaugeConfigError):
        evaluate({"now": float("nan")}, [])


def test_counter_boundary_is_2_53_minus_1() -> None:          # B4-VER M2: 2^53 itself is not exact-safe
    base = {"id": "c", "class": "rate", "provenance": "measured", "ts": 10.0, "prev_ts": 9.0, "scale": 1.0}
    ok = evaluate({"now": 10.0}, [dict(base, prev_count=2 ** 53 - 2, count=2 ** 53 - 1)])
    assert ok["invalid"] == []
    bad = evaluate({"now": 10.0}, [dict(base, prev_count=2 ** 53 - 2, count=2 ** 53)])
    assert bad["invalid"] == [{"id": "c", "reason": "bad_count"}]


@pytest.mark.parametrize("field", ["value", "capacity", "weight", "max_age", "ts"])
def test_huge_integers_never_raise(field: str) -> None:        # B4-VER M4: was OverflowError
    s = {"id": "o", "class": "occupancy", "provenance": "measured", "ts": 9.0, "value": 1, "capacity": 2}
    s[field] = 10 ** 400
    r = evaluate({"now": 10.0}, [s])
    assert r["invalid"] and r["invalid"][0]["id"] == "o"


@pytest.mark.parametrize("bad", [["a\u0000b"], [""], ["#0"], ["x" * 129], [3], "q"])
def test_required_must_hold_valid_ids(bad) -> None:            # B4-VER M1: fail closed on a malformed required list
    with pytest.raises(GaugeConfigError):
        evaluate({"now": 10.0, "required": bad}, [])


@pytest.mark.parametrize("threshold", [1.5, -0.1, True, "0.5", float("nan")])
def test_aggregate_rejects_bad_threshold(threshold) -> None:    # B4-VER m2
    with pytest.raises(ValueError):
        aggregate([{"gauge": 0.2, "provenance": "measured"}], threshold)


def test_aggregate_rejects_non_dict_readings() -> None:        # B4-VER m2
    with pytest.raises(ValueError):
        aggregate([0.5])


@pytest.mark.parametrize("text", [
    '{"config":{"now":1},"signals":[{"id":"o","class":"occupancy","provenance":"measured","ts":1,"value":1e309,"capacity":2}]}',
    '{"config":{"now":1},"signals":[{"id":"o","class":"occupancy","provenance":"measured","ts":1,"value":NaN,"capacity":2}]}',
    '{"config":{"now":1},"signals":[{"id":"o","class":"occupancy","provenance":"measured","ts":1,"value":-Infinity,"capacity":2}]}',
    '{"config":{"now":1},"signals":[{"id":"o","class":"occupancy","provenance":"measured","ts":1,"value":1' + "0" * 400 + ',"capacity":2}]}',
    '{"config":{"now":1},"signals":[{"id":"\\ud800","class":"metadata","provenance":"measured","ts":1}]}',
    '{"config":{"now":1},"signals":[{"id":"s","class":"state","provenance":"measured","ts":1,"value":"a","states":{"a\\u0000":1}}]}',
    '{"config":{"now":1},"signals":"abc"}', '{"config":{"now":1},"signals":null}', '[]',
])
def test_evaluate_json_rejects_invalid_documents(text: str) -> None:      # battle 4 recheck F3, F13, F14
    with pytest.raises(ValueError):
        gauge.evaluate_json(text)


def test_evaluate_json_rejects_invalid_utf8() -> None:
    with pytest.raises(ValueError):
        gauge.evaluate_json(b'{"config":{"now":1},"signals":[{"id":"\xff","class":"metadata","provenance":"measured","ts":1}]}')


def test_evaluate_json_matches_evaluate() -> None:
    text = '{"config":{"now":10},"signals":[{"id":"o","class":"occupancy","provenance":"measured","ts":9,"value":7,"capacity":10}]}'
    assert gauge.evaluate_json(text) == evaluate({"now": 10}, [{"id": "o", "class": "occupancy", "provenance": "measured",
                                                                "ts": 9, "value": 7, "capacity": 10}])


@pytest.mark.parametrize("config", [[["now", 1]], "now", 5])
def test_config_must_be_an_object(config) -> None:                        # battle 4 recheck F13
    with pytest.raises(GaugeConfigError):
        evaluate(config, [])


@pytest.mark.parametrize("signals", [None, "abc", {"id": "x"}, (s for s in [])])
def test_signals_must_be_a_list(signals) -> None:                         # battle 4 recheck F13
    with pytest.raises(ValueError):
        evaluate({"now": 1.0}, signals)


def test_lone_surrogate_id_is_not_a_valid_id() -> None:                   # battle 4 recheck F14
    r = evaluate({"now": 1.0}, [{"id": "\ud800", "class": "metadata", "provenance": "measured", "ts": 1.0}])
    assert r["invalid"] == [{"id": "#0", "reason": "missing_id"}]


def test_aggregate_json() -> None:
    assert gauge.aggregate_json('{"readings":[{"gauge":0.5,"provenance":"measured"}],"threshold":0.4}')["count_at_or_above"] == 1
    with pytest.raises(ValueError):
        gauge.aggregate_json('{"readings":{"gauge":0.5}}')


def test_aggregate_rejects_unknown_provenance() -> None:
    with pytest.raises(ValueError):
        aggregate([{"gauge": 0.2, "provenance": "guessed"}])


def test_schema_accepts_well_formed_vector_readings() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((SPEC / "reading.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    validator = jsonschema.Draft202012Validator(schema)
    checked = 0
    for v in EVAL:
        if v["expect"]["invalid"] or "bad_fields" in v["name"]:
            continue                                                       # malformed on purpose
        errors = list(validator.iter_errors({"config": v["config"], "signals": v["signals"]}))
        assert not errors, f"{v['name']}: {errors[0].message}"
        checked += 1
    assert checked >= 30
