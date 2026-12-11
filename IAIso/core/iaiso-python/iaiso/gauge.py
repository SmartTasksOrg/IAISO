"""IAIso Pressure Gauge (IPG) 1.0 — reference implementation of spec/gauge/README.md.

    from iaiso.gauge import evaluate, aggregate
    result = evaluate({"now": 100.0}, [
        {"id": "q3", "class": "occupancy", "provenance": "replayed", "ts": 99.5, "value": 700, "capacity": 1000},
    ])
    result["gauge"], result["band"], result["dominant"]

The gauge is a read-only governance channel: it never changes the pressure engine. Every rule below cites the
section of the spec it implements. No third-party dependencies.
"""
from __future__ import annotations

import json
import math
import sys
from typing import Any, Iterable

__all__ = ["evaluate", "aggregate", "loads", "evaluate_json", "aggregate_json", "GaugeConfigError", "PROVENANCE_ORDER",
           "CONTRIBUTING", "SPEC_VERSION"]

SPEC_VERSION = "1.0"
PROVENANCE_ORDER = ("measured", "simulated", "replayed", "emulated")   # §4, iaiso_hw_kind order
CONTRIBUTING = ("occupancy", "rate", "state")                          # §2
CLASSES = CONTRIBUTING + ("work", "metadata")
READ_SEMANTICS = ("instantaneous", "periodic_watermark", "persistent_watermark")
DEFAULT_STATES = {"ok": 0.0, "degraded": 0.5, "failed": 1.0}
EPS = 1e-9   # §4/§5 threshold tolerance (B4-IPG-D12)


class GaugeConfigError(ValueError):
    """The GaugeConfig breaks a rule of §1.1; nothing was evaluated."""


class _Invalid(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _num(x: Any) -> bool:
    """A finite number that fits IEEE-754 binary64 (verifier M4: math.isfinite raised OverflowError on huge ints)."""
    if isinstance(x, bool):
        return False
    if isinstance(x, int):
        return -sys.float_info.max <= x <= sys.float_info.max
    return isinstance(x, float) and math.isfinite(x)


def _good_id(i: Any) -> bool:
    """§1.2: non-empty, at most 128 code points, no U+0000, not starting with '#'; Unicode scalar values only
    (a lone surrogate is not text: battle 4 recheck F14)."""
    return isinstance(i, str) and 0 < len(i) <= 128 and "\x00" not in i and not i.startswith("#") \
        and not any("\ud800" <= ch <= "\udfff" for ch in i)


def _no_constants(name: str) -> Any:
    raise ValueError(f"{name} is not a JSON number (§1.3)")


def _float(text: str) -> float:
    v = float(text)
    if not math.isfinite(v):
        raise ValueError(f"number {text[:24]}... is outside binary64 (§1.3)")
    return v


def _int(text: str) -> int:
    v = int(text)
    if not -sys.float_info.max <= v <= sys.float_info.max:
        raise ValueError(f"number {text[:24]}... is outside binary64 (§1.3)")
    return v


def _check_text(x: Any, depth: int = 0) -> None:
    if depth > 1000:
        raise ValueError("nesting too deep")
    if isinstance(x, str):
        if any("\ud800" <= ch <= "\udfff" for ch in x):
            raise ValueError("lone surrogate in a string (§1.3)")
    elif isinstance(x, list):
        for v in x:
            _check_text(v, depth + 1)
    elif isinstance(x, dict):
        for k, v in x.items():
            if "\x00" in k:
                raise ValueError("U+0000 in an object key (§1.3)")
            _check_text(k, depth + 1)
            _check_text(v, depth + 1)


def loads(text: str | bytes) -> Any:
    """Parse a reading document strictly (§1.3; battle 4 recheck F3): UTF-8 only, no NaN/Infinity literals, no number
    outside binary64, no lone surrogate in a string, no U+0000 in an object key. ValueError otherwise, so no gauge is
    ever returned for a document that another implementation must reject."""
    if isinstance(text, (bytes, bytearray)):
        text = bytes(text).decode("utf-8")           # UnicodeDecodeError is a ValueError
    try:
        doc = json.loads(text, parse_constant=_no_constants, parse_float=_float, parse_int=_int)
    except RecursionError as e:
        raise ValueError("nesting too deep") from e
    _check_text(doc)
    return doc


def evaluate_json(text: str | bytes) -> dict:
    """{"config": ..., "signals": [...]} as JSON text, as iaiso_gauge_evaluate_json takes it in C. ValueError for a
    document that is not a reading; GaugeConfigError (a ValueError) for a bad config."""
    doc = loads(text)
    if not isinstance(doc, dict):
        raise ValueError("reading is not a JSON object")
    return evaluate(doc.get("config"), doc.get("signals"))


def aggregate_json(text: str | bytes) -> dict:
    """{"readings": [...], "threshold": t?} as JSON text, as iaiso_gauge_aggregate_json takes it in C."""
    doc = loads(text)
    if not isinstance(doc, dict):
        raise ValueError("aggregation input is not a JSON object")
    return aggregate(doc.get("readings"), *(() if "threshold" not in doc else (doc["threshold"],)))


def _config(cfg: dict) -> dict:
    """§1.1: defaults and rules. Raises GaugeConfigError."""
    if cfg is not None and not isinstance(cfg, dict):              # recheck F13
        raise GaugeConfigError("config must be an object")
    c = {"max_age": 10.0, "future_skew": 1.0, "fail_policy": "fail_closed", "required": [],
         "elevated_threshold": 0.5, "escalation_threshold": 0.85}
    c.update(cfg or {})
    if not _num(c.get("now")):
        raise GaugeConfigError("now must be a finite number")
    if not _num(c["max_age"]) or c["max_age"] <= 0:
        raise GaugeConfigError("max_age must be > 0")
    if not _num(c["future_skew"]) or c["future_skew"] < 0:
        raise GaugeConfigError("future_skew must be >= 0")
    if c["fail_policy"] not in ("fail_closed", "exclude"):
        raise GaugeConfigError("fail_policy must be 'fail_closed' or 'exclude'")
    if not isinstance(c["required"], list) or not all(_good_id(r) for r in c["required"]):
        raise GaugeConfigError("required must be a list of valid ids (§1.2 rules)")
    e, x = c["elevated_threshold"], c["escalation_threshold"]
    if not (_num(e) and _num(x) and 0 <= float(e) < float(x) <= 1):
        raise GaugeConfigError("need 0 <= elevated_threshold < escalation_threshold <= 1")
    for k in ("now", "max_age", "future_skew", "elevated_threshold", "escalation_threshold"):
        c[k] = float(c[k])            # §1.3: every number is a binary64, as in every other implementation
    return c


def _counter(v: Any) -> int:
    """§2.2: a JSON number with an integral value up to 2^53 - 1, or a string of decimal digits (full 64-bit range)."""
    if isinstance(v, bool):
        raise _Invalid("bad_count")
    if isinstance(v, int):
        if v < 0 or v > 2 ** 53 - 1:
            raise _Invalid("bad_count")
        return v
    if isinstance(v, float) and v.is_integer() and 0 <= v <= 2 ** 53 - 1:
        return int(v)
    if isinstance(v, str) and v.isascii() and v.isdigit() and len(v) <= 20:
        n = int(v)
        if n < 2 ** 64:
            return n
    raise _Invalid("bad_count")


def _g_occupancy(s: dict, flags: list) -> float:
    """§2.1"""
    value, cap = s.get("value"), s.get("capacity")
    if not _num(value) or value < 0:
        raise _Invalid("bad_value")
    if not _num(cap) or cap <= 0:
        raise _Invalid("bad_capacity")
    low, high = s.get("low", 0.5), s.get("high", 0.9)
    if not (_num(low) and _num(high) and 0 <= float(low) < float(high) <= 1):
        raise _Invalid("bad_thresholds")
    value, cap, low, high = float(value), float(cap), float(low), float(high)   # §1.3 binary64
    rs = s.get("read_semantics", "instantaneous")
    if rs not in READ_SEMANTICS:
        raise _Invalid("bad_read_semantics")
    if value > cap:
        flags.append(f"{s['id']}:over_capacity")
    if rs == "persistent_watermark":
        flags.append(f"{s['id']}:persistent_watermark")
    u = min(value / cap, 1.0)
    return min(max((u - low) / (high - low), 0.0), 1.0)


def _g_rate(s: dict, resets: list) -> float:
    """§2.2"""
    count, prev = _counter(s.get("count")), _counter(s.get("prev_count"))
    width = s.get("width", 64)
    if isinstance(width, bool) or not isinstance(width, int) or not 1 <= width <= 64:
        if not (isinstance(width, float) and width.is_integer() and 1 <= width <= 64):
            raise _Invalid("bad_width")
        width = int(width)
    if count >= 2 ** width or prev >= 2 ** width:
        raise _Invalid("bad_count")
    scale = s.get("scale")
    if not _num(scale) or scale <= 0:
        raise _Invalid("bad_scale")
    scale = float(scale)
    prev_ts = s.get("prev_ts")
    if not _num(prev_ts) or float(s["ts"]) - float(prev_ts) <= 0:
        raise _Invalid("bad_interval")
    dt = float(s["ts"]) - float(prev_ts)
    if count >= prev:
        d = count - prev
    elif width < 64:
        d = count + 2 ** width - prev
    else:
        resets.append(s["id"])
        return 0.0
    return 1.0 - math.exp(-(d / dt) / scale)


def _g_state(s: dict) -> float:
    """§2.3"""
    states = s.get("states", DEFAULT_STATES)
    if not isinstance(states, dict) or not states or not all(
            isinstance(k, str) and _num(v) and 0 <= v <= 1 for k, v in states.items()):
        raise _Invalid("bad_states")
    value = s.get("value")
    if not isinstance(value, str) or value not in states:
        raise _Invalid("unknown_state")
    return float(states[value])


def evaluate(config: dict, signals: Iterable[dict]) -> dict:
    """Evaluate one reading (§1-§4, §6). Raises GaugeConfigError for a bad config (§1.1) and ValueError when
    signals is not a list (recheck F13: a string or an object used to be iterated)."""
    c = _config(config)
    if not isinstance(signals, (list, tuple)):
        raise ValueError("signals must be a list")
    signals = list(signals)
    fail_closed = c["fail_policy"] == "fail_closed"
    contributions: dict[str, float] = {}
    stale: list[str] = []
    invalid: list[dict] = []
    resets: list[str] = []
    flags: list[str] = []
    observed: list[str] = []
    kinds: list[int] = []
    seen_ids: set[str] = set()

    ids = [s.get("id") if isinstance(s, dict) else None for s in signals]
    good_id = [_good_id(i) for i in ids]
    counts: dict[str, int] = {}
    for i, ok in zip(ids, good_id):
        if ok:
            counts[i] = counts.get(i, 0) + 1
    dup_listed: set[str] = set()

    def fail(name: str, reason: str, weight: Any) -> None:
        invalid.append({"id": name, "reason": reason})
        if fail_closed:
            w = float(weight) if _num(weight) and 0 <= weight <= 1 else 1.0
            contributions[name] = max(contributions.get(name, 0.0), w * 1.0)

    for idx, s in enumerate(signals):
        if not isinstance(s, dict) or not good_id[idx]:
            fail(f"#{idx}", "missing_id", s.get("weight") if isinstance(s, dict) else None)
            continue
        sid = s["id"]
        seen_ids.add(sid)
        if counts[sid] > 1:                                                     # §3 step 1
            if sid not in dup_listed:
                dup_listed.add(sid)
                fail(sid, "duplicate_id", None)
            continue
        cls = s.get("class")
        if cls not in CLASSES:
            fail(sid, "bad_class", s.get("weight"))
            continue
        if cls not in CONTRIBUTING:                                             # §2.4
            observed.append(sid)
            continue
        weight = s.get("weight", 1.0)
        try:
            if s.get("provenance") not in PROVENANCE_ORDER:
                raise _Invalid("bad_provenance")
            if not _num(s.get("ts")):
                raise _Invalid("bad_ts")
            if not _num(weight) or not 0 <= weight <= 1:
                raise _Invalid("bad_weight")
            max_age = s.get("max_age", c["max_age"])
            if not _num(max_age) or max_age <= 0:
                raise _Invalid("bad_max_age")
            local_flags: list[str] = []
            local_resets: list[str] = []
            if cls == "occupancy":
                g = _g_occupancy(s, local_flags)
            elif cls == "rate":
                g = _g_rate(s, local_resets)
            else:
                g = _g_state(s)
            if float(s["ts"]) > c["now"] + c["future_skew"]:                     # §3 step 4
                raise _Invalid("future_timestamp")
        except _Invalid as e:
            fail(sid, e.reason, weight)
            continue
        flags.extend(local_flags)
        resets.extend(local_resets)
        kinds.append(PROVENANCE_ORDER.index(s["provenance"]))
        weight, max_age = float(weight), float(max_age)
        if c["now"] - float(s["ts"]) > max_age:                                 # §3 stale
            stale.append(sid)
            if fail_closed:
                contributions[sid] = weight * 1.0
            continue
        contributions[sid] = weight * g

    missing = sorted(r for r in set(c["required"]) if r not in seen_ids)
    if fail_closed:
        for r in missing:
            contributions[r] = max(contributions.get(r, 0.0), 1.0)

    gauge = max(contributions.values(), default=0.0)
    dominant = None
    if gauge > 0:
        dominant = min(k for k, v in contributions.items() if v == gauge)
    band = ("high" if gauge >= c["escalation_threshold"] - EPS
            else "elevated" if gauge >= c["elevated_threshold"] - EPS else "nominal")
    return {
        "gauge": gauge,
        "band": band,
        "dominant": dominant,
        "provenance": PROVENANCE_ORDER[max(kinds)] if kinds else None,
        "contributions": dict(sorted(contributions.items())),
        "stale": sorted(stale),
        "invalid": sorted(invalid, key=lambda d: (d["id"], d["reason"])),
        "missing": missing,
        "resets": sorted(resets),
        "flags": sorted(flags),
        "observed": sorted(observed),
    }


def aggregate(readings: Iterable[dict], threshold: float = 0.85) -> dict:
    """Summary above node level (§5). Raises ValueError for an empty list or a gauge outside [0, 1]."""
    if not isinstance(readings, (list, tuple)):
        raise ValueError("readings must be a list")
    readings = list(readings)
    if not readings:
        raise ValueError("aggregate needs at least one reading")
    if not _num(threshold) or not 0 <= threshold <= 1:
        raise ValueError("threshold must be a number in [0, 1]")
    gs = []
    kinds = []
    for r in readings:
        if not isinstance(r, dict):
            raise ValueError("every reading must be an object")
        g = r.get("gauge")
        if not _num(g) or not 0 <= g <= 1:
            raise ValueError("every gauge must be a number in [0, 1]")
        gs.append(float(g))
        p = r.get("provenance")
        if p is not None:
            if p not in PROVENANCE_ORDER:
                raise ValueError(f"unknown provenance {p!r}")
            kinds.append(PROVENANCE_ORDER.index(p))
    n = len(gs)
    ordered = sorted(gs)
    k = math.ceil(0.95 * n)
    return {"n": n, "max": ordered[-1], "mean": sum(gs) / n, "p95": ordered[k - 1],
            "count_at_or_above": sum(1 for g in gs if g >= float(threshold) - EPS),
            "provenance": PROVENANCE_ORDER[max(kinds)] if kinds else None}
