"""Data-centre switch adapter for the Pressure Gauge (battle 4 round 3): Broadcom Tomahawk / Trident / Jericho through
the public SAI statistics, as SONiC (or any SAI-based NOS) stores them (B4-NET-D01..D08).

Two steps:
  1. a **snapshot**: plain data keyed by SAI stat names (pools, queues, priority groups, ports, ASIC temperature),
     built here from SONiC database dumps by `from_sonic(...)`, or by any exporter that speaks SAI;
  2. `SwitchSampler.sample(snapshot)` turns it into gauge signals: watermarks as occupancy against capacity, drops /
     discards / PFC pause frames / ECN marks as rates (from the previous snapshot), the PFC watchdog as a state, ASIC
     temperature as metadata.

Capacity (B4-NET-D02): a pool's size; a queue's or PG's from its buffer profile: dynamic threshold n -> P·α/(1+α) with
α = 2^n (SAI: the limit is 2^n of the pool's free buffer, so alone in the pool an object reaches x = α(P − x)); static
threshold -> its bytes, 0 meaning the pool size. A pool whose size is not known makes its objects unavailable.

Watermarks (B4-NET-D03): PERIODIC_WATERMARKS first (periodic_watermark); else PERSISTENT or USER (persistent_watermark,
which the gauge flags). Provenance (B4-NET-D08): dumps are "replayed" unless the caller says otherwise; there is no
live reader here yet.
"""
from __future__ import annotations

import re
from typing import Any

from iaiso_integrations.gauge import MALFORMED, AdapterReading, strict_input

__all__ = ["from_sonic", "capacity", "SwitchSampler", "WATERMARK_TABLES", "DEFAULT_SCALES"]

WATERMARK_TABLES = (("PERIODIC_WATERMARKS", "periodic_watermark"), ("PERSISTENT_WATERMARKS", "persistent_watermark"),
                    ("USER_WATERMARKS", "persistent_watermark"))
Q_WM, PG_WM, PG_XOFF, POOL_WM = ("SAI_QUEUE_STAT_SHARED_WATERMARK_BYTES", "SAI_INGRESS_PRIORITY_GROUP_STAT_SHARED_WATERMARK_BYTES",
                                 "SAI_INGRESS_PRIORITY_GROUP_STAT_XOFF_ROOM_WATERMARK_BYTES", "SAI_BUFFER_POOL_STAT_WATERMARK_BYTES")
Q_COUNTERS = ("SAI_QUEUE_STAT_DROPPED_PACKETS", "SAI_QUEUE_STAT_WRED_ECN_MARKED_PACKETS")
POOL_COUNTERS = ("SAI_BUFFER_POOL_STAT_DROPPED_PACKETS",)
_PORT_COUNTER = re.compile(r"SAI_PORT_STAT_(IF_IN_DISCARDS|PFC_[0-7]_RX_PKTS)")
_DEC = re.compile(r"[0-9]{1,20}")
_SIGNED = re.compile(r"-?[0-9]{1,3}")
_NAME_RE = re.compile(r"[A-Za-z0-9_.:/@-]{1,96}")


class _Name:
    """Object names from the dump become signal ids: printable, short, no '..' and no leading '/'."""
    @staticmethod
    def fullmatch(name: object) -> bool:
        return isinstance(name, str) and bool(_NAME_RE.fullmatch(name)) and ".." not in name and not name.startswith("/")


_NAME = _Name()
# (signal suffix, scale events/s, weight): B4-NET-D05 placeholders until calibrated on a switch trace (B4-IPG-Q01)
DEFAULT_SCALES = {"SAI_QUEUE_STAT_DROPPED_PACKETS": ("drops", 100.0, 1.0),
                  "SAI_QUEUE_STAT_WRED_ECN_MARKED_PACKETS": ("ecn_marked", 10000.0, 0.5),
                  "SAI_BUFFER_POOL_STAT_DROPPED_PACKETS": ("drops", 100.0, 1.0),
                  "SAI_PORT_STAT_IF_IN_DISCARDS": ("in_discards", 100.0, 1.0),
                  "PFC_RX": ("pfc{n}_rx", 1000.0, 1.0)}


def _u64(v: Any) -> int | None:
    if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 2 ** 64:
        return v
    if isinstance(v, str) and _DEC.fullmatch(v):
        n = int(v)
        return n if n < 2 ** 64 else None
    return None


def capacity(pool_size: int | None, threshold: dict | None) -> float | None:
    """Capacity in bytes of a queue or PG (B4-NET-D02); None when it cannot be known."""
    if _u64(pool_size) is None or not pool_size:
        return None
    if not threshold:
        return float(pool_size)
    if not isinstance(threshold, dict):
        return None
    if "dynamic" in threshold:
        n = threshold["dynamic"]
        if not (isinstance(n, int) and not isinstance(n, bool) and -128 <= n <= 128):   # B4-VER-M6: 2.0**big overflowed
            return None
        a = 2.0 ** n
        return pool_size * a / (1.0 + a)
    st = _u64(threshold.get("static"))
    return float(pool_size) if st == 0 else float(st) if st else None


# --------------------------------------------------------------------------------------------- SONiC dump -> snapshot

def _ref(v: object, table: str) -> str | None:
    """A SONiC reference as a bare object name: 'x', '[TABLE|x]' (older config_db) or 'TABLE|x' (B4-VER-n1).
    None for empty, NULL, a reference to another table, or a name that is not a safe signal-id part."""
    if not isinstance(v, str):
        return None
    v = v.strip().strip("[]")
    if "|" in v:
        t, _, v = v.partition("|")
        if t != table:
            return None
    return v if v not in ("", "NULL") and _NAME.fullmatch(v) else None


def _profile_name(v: str) -> str | None:
    return _ref(v, "BUFFER_PROFILE")


def _maps(db: dict, key: str) -> dict:
    m = db.get(key)
    return {k: v for k, v in m.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(m, dict) else {}


def _row(db: dict, key: str) -> dict:
    r = db.get(key)
    return r if isinstance(r, dict) else {}


MAX_INDEX = 63            # queue / PG index bound per key (SONiC uses 0-15); battle 4 recheck F2
MAX_PORTS_PER_KEY = 512
MAX_BOUND_OBJECTS = 65536  # per table, over all keys of a dump
_INDEX = re.compile(r"[0-9]{1,2}")


def _expand(key: str) -> list[str]:
    """'BUFFER_QUEUE|Ethernet0,Ethernet4|3-4' -> ['Ethernet0:3', 'Ethernet0:4', 'Ethernet4:3', 'Ethernet4:4'].
    Bounded (battle 4 recheck F2: '0-1000000000000' never finished): indices 0..63, at most 512 ports per key;
    a key outside the bounds expands to nothing."""
    parts = key.split("|")
    if len(parts) != 3:
        return []
    lo, _, hi = parts[2].partition("-")
    if not _INDEX.fullmatch(lo) or (hi and not _INDEX.fullmatch(hi)):
        return []
    a, b = int(lo), int(hi or lo)
    ports = parts[1].split(",")
    if a > b or b > MAX_INDEX or len(ports) > MAX_PORTS_PER_KEY:
        return []
    return [f"{port}:{i}" for port in ports if _NAME.fullmatch(port) for i in range(a, b + 1)]


def _threshold(profile: dict) -> dict | None:
    if isinstance(profile.get("dynamic_th"), (str, int)) and _SIGNED.fullmatch(str(profile.get("dynamic_th"))):
        return {"dynamic": int(profile["dynamic_th"])}
    st = _u64(profile.get("static_th"))
    return {"static": st} if st is not None else None


def _watermark(counters_db: dict, oid: str, stat: str) -> tuple[int | None, str | None]:
    for table, semantics in WATERMARK_TABLES:
        row = counters_db.get(f"{table}:{oid}")
        if isinstance(row, dict) and stat in row:
            return _u64(row[stat]), semantics
    return None, None


@strict_input
def from_sonic(counters_db: dict, config_db: dict, state_db: dict | None = None, ts: float | None = None) -> dict:
    """A snapshot from SONiC database dumps (each a {key: {field: value}} map, as HGETALL gives per key).
    ValueError, and only ValueError, on a dump of the wrong shape (B4-VER-M6). Object names that are not safe
    signal-id parts are dropped here, pools included (B4-VER-n1)."""
    if not isinstance(counters_db, dict) or not isinstance(config_db, dict) or not isinstance(state_db, (dict, type(None))):
        raise ValueError("counters_db and config_db must be objects (state_db an object or None)")
    config_db = {k: v for k, v in config_db.items() if isinstance(k, str) and isinstance(v, dict)}
    pools_cfg = {k.split("|", 1)[1]: v for k, v in config_db.items() if k.startswith("BUFFER_POOL|") and _NAME.fullmatch(k.split("|", 1)[1])}
    profiles = {k.split("|", 1)[1]: v for k, v in config_db.items() if k.startswith("BUFFER_PROFILE|")}

    def binding(prefix: str) -> dict[str, dict]:
        out = {}
        for k, v in config_db.items():
            if k.startswith(prefix):
                name = _profile_name(v.get("profile", ""))
                for obj in _expand(k):
                    out[obj] = profiles.get(name, {}) if name else {}
                if len(out) > MAX_BOUND_OBJECTS:
                    raise ValueError(f"more than {MAX_BOUND_OBJECTS} {prefix.rstrip('|')} objects in the dump")
        return out

    snap: dict = {"ts": ts, "pools": {}, "queues": {}, "pgs": {}, "ports": {}, "asic": {}}
    for name, cfg in pools_cfg.items():
        snap["pools"][name] = {"size": _u64(cfg.get("size")), "watermark": None, "watermark_semantics": None, "counters": {}}
    for name, oid in _maps(counters_db, "COUNTERS_BUFFER_POOL_NAME_MAP").items():
        if not _NAME.fullmatch(name):                                       # B4-VER-n1
            continue
        p = snap["pools"].setdefault(name, {"size": None, "watermark": None, "watermark_semantics": None, "counters": {}})
        p["watermark"], p["watermark_semantics"] = _watermark(counters_db, oid, POOL_WM)
        row = _row(counters_db, f"COUNTERS:{oid}")
        p["counters"] = {c: row[c] for c in POOL_COUNTERS if c in row}
    for kind, nmap, prefix, stat in (("queues", "COUNTERS_QUEUE_NAME_MAP", "BUFFER_QUEUE|", Q_WM),
                                     ("pgs", "COUNTERS_PG_NAME_MAP", "BUFFER_PG|", PG_WM)):
        bound = binding(prefix)
        for name, oid in _maps(counters_db, nmap).items():
            if not _NAME.fullmatch(name):
                continue
            prof = bound.get(name)
            entry = {"pool": _ref((prof or {}).get("pool"), "BUFFER_POOL"), "threshold": _threshold(prof) if prof else None,
                     "bound": prof is not None and bool(prof)}
            entry["watermark"], entry["watermark_semantics"] = _watermark(counters_db, oid, stat)
            row = _row(counters_db, f"COUNTERS:{oid}")
            if kind == "queues":
                entry["counters"] = {c: row[c] for c in Q_COUNTERS if c in row}
                entry["pfcwd"] = row.get("PFC_WD_STATUS")
            else:
                entry["headroom_watermark"], _ = _watermark(counters_db, oid, PG_XOFF)
                entry["xoff"] = _u64((prof or {}).get("xoff"))
                entry["counters"] = {}
            snap[kind][name] = entry
    for name, oid in _maps(counters_db, "COUNTERS_PORT_NAME_MAP").items():
        if _NAME.fullmatch(name):
            row = _row(counters_db, f"COUNTERS:{oid}")
            snap["ports"][name] = {"counters": {k: v for k, v in row.items() if isinstance(k, str) and _PORT_COUNTER.fullmatch(k)}}
    temp = _row(state_db or {}, "ASIC_TEMPERATURE_INFO")
    for f in ("maximum_temperature", "average_temperature"):
        try:
            t = float(temp[f])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if -273.15 <= t <= 1000.0:
            snap["asic"][f] = t
    return snap


# --------------------------------------------------------------------------------------------- snapshot -> signals

class SwitchSampler:
    """Gauge signals from switch snapshots. Occupancy, states and metadata come from each snapshot; rates need the
    previous one (the first snapshot primes them). provenance: 'replayed' for dumps (default), 'simulated' for labs."""

    def __init__(self, provenance: str = "replayed", scales: dict | None = None, low: float = 0.5, high: float = 0.9):
        if provenance not in ("measured", "simulated", "replayed", "emulated"):
            raise ValueError("unknown provenance")
        self.provenance, self.scales, self.low, self.high = provenance, {**DEFAULT_SCALES, **(scales or {})}, low, high
        self._prev: dict[str, tuple[int, float]] = {}

    def _occ(self, sid, value, cap, semantics, ts, layer, source):
        return {"id": sid, "class": "occupancy", "provenance": self.provenance, "ts": ts, "value": value, "capacity": cap,
                "low": self.low, "high": self.high, "read_semantics": semantics or "instantaneous", "unit": "bytes",
                "layer": layer, "source": source}

    def _rate(self, out: AdapterReading, sid: str, raw: Any, ts: float, scale: float, weight: float, layer: str):
        v = _u64(raw)
        if v is None:
            out.unavailable[sid] = f"counter not a 64-bit decimal: {str(raw)[:24]!r}"
            self._prev.pop(sid, None)
            return
        prev = self._prev.get(sid)
        self._prev[sid] = (v, ts)
        if prev is None:
            out.unavailable[sid] = "priming: first snapshot"
            return
        out.signals.append({"id": sid, "class": "rate", "provenance": self.provenance, "ts": ts, "prev_ts": prev[1],
                            "prev_count": str(prev[0]), "count": str(v), "width": 64, "scale": scale, "weight": weight,
                            "unit": "events/s", "layer": layer})

    def sample(self, snap: dict, now: float | None = None) -> AdapterReading:
        out = AdapterReading()
        if not isinstance(snap, dict):
            raise ValueError("snapshot must be an object")
        ts = snap.get("ts") if now is None else now
        if not isinstance(ts, (int, float)) or isinstance(ts, bool):
            raise ValueError("snapshot needs a timestamp (snap['ts'] or now)")
        # B4-VER-M6: a malformed section or object is listed in `unavailable`; it never raises past here
        sect: dict[str, dict] = {}
        for section in ("pools", "queues", "pgs", "ports", "asic"):
            got = snap.get(section)
            if got is not None and not isinstance(got, dict):
                out.unavailable[f"switch.{section}"] = "section is not an object"
                got = None
            got = got or {}
            sect[section] = {k: v for k, v in got.items() if isinstance(k, str) and _NAME.fullmatch(k)}
            if len(sect[section]) != len(got):
                out.unavailable[f"switch.{section}.names"] = f"{len(got) - len(sect[section])} entries without a safe name"
        pools = sect["pools"]
        for name, p in sorted(pools.items()):
            try:
                self._pool(out, name, p, ts)
            except MALFORMED as e:
                out.unavailable[f"switch.pool.{name}"] = f"malformed pool entry: {type(e).__name__}"
        for kind, label in (("queues", "queue"), ("pgs", "pg")):
            for name, q in sorted(sect[kind].items()):
                try:
                    self._object(out, kind, label, name, q, pools, ts)
                except MALFORMED as e:
                    out.unavailable[f"switch.{label}.{name}"] = f"malformed entry: {type(e).__name__}"
        for port, pdata in sorted(sect["ports"].items()):
            try:
                self._port(out, port, pdata, ts)
            except MALFORMED as e:
                out.unavailable[f"switch.port.{port}"] = f"malformed entry: {type(e).__name__}"
        for f, v in sorted(sect["asic"].items()):
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out.signals.append({"id": f"switch.asic.{f}", "class": "metadata", "provenance": self.provenance, "ts": ts,
                                    "value": v, "unit": "C", "layer": "switch"})
        return out

    def _counter_spec(self, c: object) -> tuple[str, float, float] | None:
        spec = self.scales.get(c) if isinstance(c, str) else None
        return spec if isinstance(spec, tuple) and len(spec) == 3 else None

    def _pool(self, out: AdapterReading, name: str, p: dict, ts: float) -> None:
        sid = f"switch.pool.{name}.watermark"
        if not p.get("size"):
            out.unavailable[sid] = "pool size unknown (computed at run time or not configured)"
        elif p.get("watermark") is None:
            out.unavailable[sid] = "no watermark table entry"
        else:
            out.signals.append(self._occ(sid, p["watermark"], p["size"], p.get("watermark_semantics"), ts, "switch", "buffer_pool"))
        for c, raw in sorted((p.get("counters") or {}).items()):
            spec = self._counter_spec(c)
            if spec is None:
                out.unavailable[f"switch.pool.{name}.counters"] = f"unknown counter {str(c)[:40]!r}"
                continue
            suffix, scale, w = spec
            self._rate(out, f"switch.pool.{name}.{suffix}", raw, ts, scale, w, "switch")

    def _object(self, out: AdapterReading, kind: str, label: str, name: str, q: dict, pools: dict, ts: float) -> None:
        base = f"switch.{label}.{name}"
        pool = pools.get(q.get("pool") if isinstance(q.get("pool"), str) else "", {})
        cap = capacity(pool.get("size"), q.get("threshold")) if q.get("bound") else None
        if q.get("watermark") is not None:
            if cap:
                out.signals.append(self._occ(f"{base}.watermark", q["watermark"], cap, q.get("watermark_semantics"), ts, "switch", label))
            else:
                out.unavailable[f"{base}.watermark"] = "capacity unknown: no buffer profile, or its pool has no size"
        if kind == "pgs" and q.get("headroom_watermark") is not None:
            if q.get("xoff"):
                out.signals.append(self._occ(f"{base}.headroom", q["headroom_watermark"], q["xoff"], q.get("watermark_semantics"), ts, "switch", label))
            else:
                out.unavailable[f"{base}.headroom"] = "no xoff size in the buffer profile"
        for c, raw in sorted((q.get("counters") or {}).items()):
            spec = self._counter_spec(c)
            if spec is None:
                out.unavailable[f"{base}.counters"] = f"unknown counter {str(c)[:40]!r}"
                continue
            suffix, scale, w = spec
            self._rate(out, f"{base}.{suffix}", raw, ts, scale, w, "switch")
        wd = q.get("pfcwd")
        if wd is not None:
            out.signals.append({"id": f"{base}.pfcwd", "class": "state", "provenance": self.provenance, "ts": ts,
                                "value": str(wd)[:64], "states": {"operational": 0.0, "stormed": 1.0}, "layer": "switch",
                                "source": "PFC_WD_STATUS"})

    def _port(self, out: AdapterReading, port: str, pdata: dict, ts: float) -> None:
        for c, raw in sorted((pdata.get("counters") or {}).items()):
            m = _PORT_COUNTER.fullmatch(c) if isinstance(c, str) else None
            if not m:
                continue
            if m.group(1) == "IF_IN_DISCARDS":
                suffix, scale, w = self.scales[c]
            else:
                tmpl, scale, w = self.scales["PFC_RX"]
                suffix = tmpl.format(n=m.group(1)[4])
            self._rate(out, f"switch.port.{port}.{suffix}", raw, ts, scale, w, "switch")
