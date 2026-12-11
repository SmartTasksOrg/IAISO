"""Battle 4 (independent verifier, B4-VER): the C gauge (iaiso_gauge_evaluate_json / iaiso_gauge_aggregate_json) and the
Python reference (iaiso.gauge) give the same result for the same reading: seeded random hostile readings plus the
regressions the verifier found (required ids with U+0000, JSON counters above 2^53 - 1, long multibyte ids with flags,
huge integers). Readings stay inside the C limits the spec allows an implementation to have (§1.3)."""
from __future__ import annotations

import ctypes
import json
import random

import pytest

import iaiso_hw

gauge = pytest.importorskip("iaiso.gauge")   # the in-tree iaiso-python (make test-python puts it on the path)
LIB = iaiso_hw._load()
for fn in (LIB.iaiso_gauge_evaluate_json, LIB.iaiso_gauge_aggregate_json):
    fn.restype = ctypes.c_int
    fn.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p]
OUT = ctypes.create_string_buffer(1 << 20)
ERR = ctypes.create_string_buffer(160)


def c_eval(config, signals):
    raw = json.dumps({"config": config, "signals": signals}).encode()
    rc = LIB.iaiso_gauge_evaluate_json(raw, len(raw), OUT, len(OUT), ERR)
    return rc, (json.loads(OUT.value.decode("utf-8")) if rc == 0 else None)


def c_agg(readings, threshold=None):
    doc = {"readings": readings, **({"threshold": threshold} if threshold is not None else {})}
    raw = json.dumps(doc).encode()
    rc = LIB.iaiso_gauge_aggregate_json(raw, len(raw), OUT, len(OUT), ERR)
    return rc, (json.loads(OUT.value.decode("utf-8")) if rc == 0 else None)


def py_eval(config, signals):
    try:
        return 0, gauge.evaluate(config, signals)
    except gauge.GaugeConfigError:
        return 1, None


def same(a, b, tol=1e-9):
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and abs(a - b) <= tol
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(same(a[k], b[k], tol) for k in a)
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(same(x, y, tol) for x, y in zip(a, b))
    return a == b


IDS = ["q", "r", "a\u0000b", "#0", "", "x" * 129, "é" * 128, "中" * 128, "drops", "q"]
NUMS = [0, 1, 0.5, -1, 1.5, 1e308, -1e308, 2 ** 53 - 1, 2 ** 53, 2 ** 53 + 1, 2 ** 64 - 1, 1e-300, 7, "7", None, True, [], {}]
CTRS = [0, 5, 2 ** 53 - 1, 2 ** 53, "18446744073709551615", "18446744073709551616", "007", "", "-1", -1, 1.0, 1.5, True]


def rand_signal(rng):
    cls = rng.choice(["occupancy", "rate", "state", "metadata", "work", "bogus"])
    s = {"id": rng.choice(IDS), "class": cls, "provenance": rng.choice(["measured", "simulated", "replayed", "emulated", "x"]),
         "ts": rng.choice([100.0, 99.0, 80.0, 102.0, "t", 100])}
    if rng.random() < 0.3:
        s["weight"] = rng.choice(NUMS)
    if rng.random() < 0.1:
        s["max_age"] = rng.choice(NUMS)
    if cls == "occupancy":
        s.update(value=rng.choice(NUMS + [700]), capacity=rng.choice(NUMS + [1000]))
        if rng.random() < 0.3:
            s.update(low=rng.choice([0.2, 0.9, -1]), high=rng.choice([0.6, 0.5, 2]))
        if rng.random() < 0.3:
            s["read_semantics"] = rng.choice(["instantaneous", "periodic_watermark", "persistent_watermark", "sometimes"])
    elif cls == "rate":
        s.update(count=rng.choice(CTRS), prev_count=rng.choice(CTRS), prev_ts=rng.choice([90.0, 100.0, 101.0, "p"]),
                 scale=rng.choice([1.0, 0, -1, 100]))
        if rng.random() < 0.4:
            s["width"] = rng.choice([8, 32, 64, 65, 0, 3.0, True])
    elif cls == "state":
        s["value"] = rng.choice(["ok", "degraded", "failed", "capped", 3, "x"])
        if rng.random() < 0.4:
            s["states"] = rng.choice([{"ok": 0, "capped": 0.7}, {}, {"ok": 2}, {"ok": "0"}])
    if rng.random() < 0.05:
        s.pop("id", None)
    return s


@pytest.mark.parametrize("seed", range(40))
def test_c_and_python_agree_on_random_readings(seed):
    rng = random.Random(seed)
    for _ in range(50):
        cfg = {"now": 100.0}
        if rng.random() < 0.3:
            cfg["required"] = rng.sample(["q", "r", "zz", "a\u0000b", "#0", ""], rng.randrange(0, 3))
        if rng.random() < 0.2:
            cfg["fail_policy"] = rng.choice(["exclude", "fail_closed", "nope"])
        if rng.random() < 0.2:
            cfg.update(elevated_threshold=rng.choice([0.3, 0.9]), escalation_threshold=rng.choice([0.6, 0.85]))
        sigs = [rand_signal(rng) for _ in range(rng.randrange(0, 6))]
        crc, cres = c_eval(cfg, sigs)
        prc, pres = py_eval(cfg, sigs)
        assert crc == prc, (cfg, sigs, crc, prc)
        assert same(cres, pres), (cfg, sigs, cres, pres)


@pytest.mark.parametrize("seed", range(20))
def test_c_and_python_agree_on_aggregation(seed):
    rng = random.Random(1000 + seed)
    for _ in range(50):
        rd = [rng.choice([{"gauge": rng.random(), "provenance": rng.choice(["measured", "replayed", None])},
                          {"gauge": 1.5, "provenance": None}, {"gauge": 0.2, "provenance": "x"}, 0.5, {"gauge": True}])
              for _ in range(rng.randrange(0, 5))]
        th = rng.choice([None, 0.85, 0.5, 1.5, -0.1, True])
        crc, cres = c_agg(rd, th)
        try:
            pres, prc = gauge.aggregate(rd, *(() if th is None else (th,))), 0
        except ValueError:
            pres, prc = None, -1
        assert crc == prc and same(cres, pres), (rd, th, cres, pres)


@pytest.mark.parametrize("cfg,sigs", [
    ({"now": 100.0, "required": ["a\u0000b"]}, [{"id": "a", "class": "state", "provenance": "measured", "ts": 99.0, "value": "ok"}]),   # M1
    ({"now": 100.0}, [{"id": "c", "class": "rate", "provenance": "measured", "ts": 100.0, "prev_ts": 99.0,
                       "prev_count": 1, "count": 9007199254740993, "scale": 1.0}]),                                                     # M2
    ({"now": 100.0}, [{"id": "中" * 128, "class": "occupancy", "provenance": "measured", "ts": 99.0, "value": 2, "capacity": 1,
                       "read_semantics": "persistent_watermark"}]),                                                                     # M3
    ({"now": 100.0}, [{"id": "w", "class": "occupancy", "provenance": "measured", "ts": 99.0, "value": 1, "capacity": 2,
                       "weight": 10 ** 300}]),                                                                                          # M4
])
def test_verifier_regressions(cfg, sigs):
    crc, cres = c_eval(cfg, sigs)
    prc, pres = py_eval(cfg, sigs)                     # never raises (M4)
    if crc == -1:                                      # §1.3: a 301-character number token is over C's 63-character limit
        assert pres["invalid"] == [{"id": "w", "reason": "bad_weight"}]
        return
    assert crc == prc and same(cres, pres), (cres, pres)
    if cres is not None:
        assert all(f.endswith((":over_capacity", ":persistent_watermark")) for f in cres["flags"])


# ---------------------------------------------------------------- raw JSON text (battle 4 recheck F1, F3, F4, F13, F14)

def c_eval_text(raw: bytes):
    rc = LIB.iaiso_gauge_evaluate_json(raw, len(raw), OUT, len(OUT), ERR)
    return rc, (json.loads(OUT.value.decode("utf-8")) if rc == 0 else None)   # the output must be valid UTF-8 JSON


def py_eval_text(raw: bytes):
    try:
        return 0, gauge.evaluate_json(raw)
    except gauge.GaugeConfigError:
        return 1, None
    except ValueError:
        return -1, None


OCC = '"class":"occupancy","provenance":"measured","ts":99,"value":%s,"capacity":2'
CFG = '{"now":100}'


def doc(sig: str, cfg: str = CFG) -> bytes:
    return ('{"config":%s,"signals":[%s]}' % (cfg, sig)).encode("utf-8", "surrogatepass")


REJECTED_BY_BOTH = {
    "invalid_utf8_long_id": b'{"config":{"now":100},"signals":[{"id":"a' + b"\x80" * 1000 + b'","class":"metadata","provenance":"measured","ts":99}]}',
    "invalid_utf8_short_id": b'{"config":{"now":100},"signals":[{"id":"\xff\xfe","class":"metadata","provenance":"measured","ts":99}]}',
    "overlong_utf8": b'{"config":{"now":100},"signals":[{"id":"\xc0\xaf","class":"metadata","provenance":"measured","ts":99}]}',
    "encoded_surrogate": b'{"config":{"now":100},"signals":[{"id":"\xed\xa0\x80","class":"metadata","provenance":"measured","ts":99}]}',
    "invalid_utf8_required": b'{"config":{"now":100,"required":["\x80\x80"]},"signals":[]}',
    "lone_surrogate_escape": doc('{"id":"\\ud800",%s}' % (OCC % "1")),
    "value_1e309": doc('{"id":"o",%s}' % (OCC % "1e309")),
    "value_neg_1e309": doc('{"id":"o",%s}' % (OCC % "-1e309")),
    "NaN_literal": doc('{"id":"o",%s}' % (OCC % "NaN")),
    "Infinity_literal": doc('{"id":"o",%s}' % (OCC % "Infinity")),
    "state_key_nul": doc('{"id":"s","class":"state","provenance":"measured","ts":100,"value":"a","states":{"a\\u0000":0.7}}'),
    "signals_string": b'{"config":{"now":100},"signals":"abc"}',
    "signals_object": b'{"config":{"now":100},"signals":{"a":1}}',
    "signals_null": b'{"config":{"now":100},"signals":null}',
    "not_an_object": b'[1,2]',
}
CONFIG_ERROR_BY_BOTH = {"config_list": b'{"config":[["now",100]],"signals":[]}'}
C_LIMIT_ONLY = {   # valid documents beyond the C reference's declared limits (§1.3): C errors, Python evaluates
    "number_token_70_digits": doc('{"id":"o",%s}' % (OCC % ("1" + "0" * 69))),
    "nesting_65": doc('{"id":"m","class":"metadata","provenance":"measured","ts":99,"value":%s}' % ("[" * 65 + "]" * 65)),
}


@pytest.mark.parametrize("name", sorted(REJECTED_BY_BOTH))
def test_invalid_documents_are_rejected_by_both(name):
    assert c_eval_text(REJECTED_BY_BOTH[name])[0] == -1
    assert py_eval_text(REJECTED_BY_BOTH[name])[0] == -1


@pytest.mark.parametrize("name", sorted(CONFIG_ERROR_BY_BOTH))
def test_config_errors_agree(name):
    assert c_eval_text(CONFIG_ERROR_BY_BOTH[name])[0] == 1 and py_eval_text(CONFIG_ERROR_BY_BOTH[name])[0] == 1


@pytest.mark.parametrize("name", sorted(C_LIMIT_ONLY))
def test_c_limits_are_the_declared_ones(name):
    assert c_eval_text(C_LIMIT_ONLY[name])[0] == -1
    assert py_eval_text(C_LIMIT_ONLY[name])[0] == 0


def test_four_byte_ids_at_the_limit_keep_whole_flags():
    sid = "\U0001F600" * 128
    for raw in (doc('{"id":"%s",%s}' % (sid, OCC % "3")),
                doc('{"id":"%s",%s}' % ("\\ud83d\\ude00" * 128, OCC % "3"))):
        crc, cres = c_eval_text(raw)
        prc, pres = py_eval_text(raw)
        assert crc == prc == 0 and same(cres, pres) and cres["flags"] == [sid + ":over_capacity"]
