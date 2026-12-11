"""Node gauge, gauge profiles and roll-up to fleet, organisation and jurisdiction (battle 4 round 6, B4-X-D02..D04).

    profile = GaugeProfile.compose(GaugeProfile.from_json(base_section),
                                   GaugeProfile.overlay_from_json(org_section),
                                   GaugeProfile.overlay_from_json(jurisdiction_section))   # tighten-only
    node = NodeGauge("pi5-lab-1", [SocAdapter().read, psi, ...], profile,
                     groups={"fleet": "lab", "organisation": "acme", "jurisdiction": "EU"})
    reports = [node.read(), ...]
    tree = rollup(reports, profile)        # {"fleet": {"lab": {...}}, "organisation": {...}, "jurisdiction": {...}}

Composition is tighten-only, like the pressure profiles: thresholds and max_age take the minimum, fail_closed beats
exclude, required ids are united, the governing statistic takes the stricter of max > p95 > mean. No jurisdiction
profile shipped with IAIso carries gauge values: those are operator choices, not law (B4-X-D04).
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Callable, Iterable

from iaiso_integrations.gauge import AdapterReading, finite, strict_input

__all__ = ["GaugeProfile", "NodeGauge", "rollup", "LEVELS", "STATISTICS"]

LEVELS = ("fleet", "organisation", "jurisdiction")
STATISTICS = ("max", "p95", "mean")            # strictest first
EPS = 1e-9                                     # spec/gauge §4 threshold tolerance
_GROUP = re.compile(r"[A-Za-z0-9_.:-]{1,64}")


def _id_ok(s: object) -> bool:
    return isinstance(s, str) and 0 < len(s) <= 128 and "\x00" not in s and not s.startswith("#") \
        and not any("\ud800" <= ch <= "\udfff" for ch in s)


@dataclass(frozen=True)
class GaugeProfile:
    escalation_threshold: float = 0.85
    elevated_threshold: float = 0.5
    fail_policy: str = "fail_closed"
    max_age: float = 10.0
    required: frozenset = frozenset()
    statistic: dict = field(default_factory=lambda: {lvl: "max" for lvl in LEVELS})

    def __post_init__(self):
        if not (finite(self.elevated_threshold) and finite(self.escalation_threshold)
                and 0 <= self.elevated_threshold < self.escalation_threshold <= 1):
            raise ValueError("need 0 <= elevated_threshold < escalation_threshold <= 1")
        if self.fail_policy not in ("fail_closed", "exclude"):
            raise ValueError("fail_policy must be fail_closed or exclude")
        if not (finite(self.max_age) and self.max_age > 0):
            raise ValueError("max_age must be > 0")
        if not all(_id_ok(r) for r in self.required):
            raise ValueError("required holds gauge signal ids (spec/gauge §1.1: 1-128 code points, no U+0000, no leading '#')")
        if not isinstance(self.statistic, dict) or set(self.statistic) - set(LEVELS) \
                or any(not isinstance(v, str) or v not in STATISTICS for v in self.statistic.values()):
            raise ValueError(f"statistic maps {LEVELS} to one of {STATISTICS}")

    @classmethod
    @strict_input
    def from_json(cls, section: dict) -> "GaugeProfile":
        """A profile's optional "gauge" section; unknown keys are refused (a typo must not silently loosen policy)."""
        if not isinstance(section, dict):                                    # B4-VER-M6
            raise ValueError("a gauge profile section is an object")
        known = {"escalation_threshold", "elevated_threshold", "fail_policy", "max_age", "required", "statistic"}
        extra = set(section) - known
        if extra:
            raise ValueError(f"unknown gauge profile keys: {sorted(map(str, extra))}")
        if not isinstance(section.get("statistic", {}), dict):
            raise ValueError("statistic must be an object")
        base = cls()
        stat = {**base.statistic, **section.get("statistic", {})}
        req = section.get("required", [])
        if not isinstance(req, list) or not all(isinstance(r, str) for r in req):
            raise ValueError("required must be a list of ids")
        return cls(section.get("escalation_threshold", base.escalation_threshold), section.get("elevated_threshold", base.elevated_threshold),
                   section.get("fail_policy", base.fail_policy), section.get("max_age", base.max_age), frozenset(req), stat)

    @classmethod
    @strict_input
    def overlay_from_json(cls, section: dict) -> "GaugeProfile":
        """An overlay (organisation, jurisdiction): fields it does not set are neutral (the loosest legal values), so
        composing it changes only what it names. With from_json's defaults an overlay that set only `required` would
        also have tightened the base's thresholds and statistics (found by test_empty_overlay_changes_nothing)."""
        if not isinstance(section, dict) or not isinstance(section.get("statistic", {}), dict):     # B4-VER-M6
            raise ValueError("an overlay section is an object (statistic an object)")
        neutral = {"escalation_threshold": 1.0, "elevated_threshold": 1.0 - 1e-6, "fail_policy": "exclude", "max_age": 1e18,
                   "statistic": {lvl: "mean" for lvl in LEVELS}}
        merged = {**neutral, **{k: v for k, v in section.items() if k != "statistic"},
                  "statistic": {**neutral["statistic"], **section.get("statistic", {})}}
        if "escalation_threshold" in section and "elevated_threshold" not in section:
            merged["elevated_threshold"] = min(merged["elevated_threshold"], section["escalation_threshold"] - 1e-6) \
                if finite(section["escalation_threshold"]) else merged["elevated_threshold"]
        return cls.from_json(merged)

    @classmethod
    def compose(cls, base: "GaugeProfile", *overlays: "GaugeProfile") -> "GaugeProfile":
        """Tighten-only: an overlay can make the gauge stricter, never looser."""
        p = base
        for o in overlays:
            p = cls(min(p.escalation_threshold, o.escalation_threshold), min(p.elevated_threshold, o.elevated_threshold),
                    "fail_closed" if "fail_closed" in (p.fail_policy, o.fail_policy) else "exclude",
                    min(p.max_age, o.max_age), p.required | o.required,
                    {lvl: STATISTICS[min(STATISTICS.index(p.statistic[lvl]), STATISTICS.index(o.statistic[lvl]))] for lvl in LEVELS})
        return p

    def config(self, now: float) -> dict:
        return {"now": now, "max_age": self.max_age, "fail_policy": self.fail_policy, "required": sorted(self.required),
                "elevated_threshold": self.elevated_threshold, "escalation_threshold": self.escalation_threshold}

    def band(self, g: float) -> str:
        return "high" if g >= self.escalation_threshold - EPS else "elevated" if g >= self.elevated_threshold - EPS else "nominal"


class NodeGauge:
    """One node: any set of adapters (callables returning AdapterReading, taking `now`), evaluated with a profile."""

    def __init__(self, node_id: str, adapters: Iterable[Callable[..., AdapterReading]], profile: GaugeProfile | None = None,
                 groups: dict[str, str] | None = None):
        if not _GROUP.fullmatch(node_id):
            raise ValueError("node_id must be a short safe name")
        groups = groups or {}
        if set(groups) - set(LEVELS) or not all(isinstance(v, str) and _GROUP.fullmatch(v) for v in groups.values()):
            raise ValueError(f"groups map {LEVELS} to short safe names")
        self.node_id, self.adapters, self.profile, self.groups = node_id, list(adapters), profile or GaugeProfile(), dict(groups)

    def read(self, now: float | None = None) -> dict:
        from iaiso.gauge import evaluate
        ts = time.time() if now is None else now
        merged = AdapterReading()
        failed: list[str] = []
        for k, a in enumerate(self.adapters):
            sid = f"adapter.{k}.{getattr(a, '__qualname__', 'unknown')}"[:128]
            try:
                got = a(now=ts)
                if not isinstance(got, AdapterReading):
                    raise TypeError(f"returned {type(got).__name__}, not AdapterReading")
                merged.extend(got)
            except Exception as e:  # noqa: BLE001 - an adapter that breaks its contract is reported, never fatal
                merged.unavailable[sid] = f"{type(e).__name__}: {str(e)[:200]}"
                failed.append(sid)
        # B4-VER-m4: a broken adapter is a required signal that is missing, so fail_closed drives the node to 1
        # (exclude leaves it listed in `missing`). Its signals cannot silently drop out of the node's gauge.
        if failed:   # battle 4 recheck F11: a signal can never stand in for a failed adapter's id
            shadow = [s for s in merged.signals if isinstance(s, dict) and s.get("id") in failed]
            if shadow:
                merged.signals = [s for s in merged.signals if not (isinstance(s, dict) and s.get("id") in failed)]
                merged.unavailable["adapter.shadowed"] = f"{len(shadow)} signal(s) used a failed adapter's id; dropped"
        for k, s in enumerate(merged.signals):   # battle 4 recheck F9: an id the gauge will refuse keeps its name here
            sid = s.get("id") if isinstance(s, dict) else None
            if isinstance(sid, str) and not _id_ok(sid):
                merged.unavailable[f"invalid_id.{k}"] = f"id refused by the gauge (fails closed): {sid[:200]!r}"
        cfg = self.profile.config(ts)
        cfg["required"] = sorted(set(cfg["required"]) | set(failed))
        result = evaluate(cfg, merged.signals)
        return {"node": self.node_id, "ts": ts, "groups": self.groups, "result": result, "unavailable": merged.unavailable,
                "adapter_failures": failed}


def rollup(reports: Iterable[dict], profile: GaugeProfile | None = None) -> dict:
    """Group node reports by level and summarise each group with spec §5; the profile names the governing statistic."""
    from iaiso.gauge import aggregate
    profile = profile or GaugeProfile()
    out: dict = {lvl: {} for lvl in LEVELS}
    buckets: dict = {lvl: {} for lvl in LEVELS}
    unavail: dict = {}
    failures: dict = {}
    for r in reports:
        res = r["result"]
        unavail[r["node"]] = len(r.get("unavailable") or {})
        failures[r["node"]] = len(r.get("adapter_failures") or [])
        for lvl in LEVELS:
            g = r.get("groups", {}).get(lvl)
            if g is not None:
                buckets[lvl].setdefault(g, []).append((r["node"], res))
    for lvl in LEVELS:
        stat = profile.statistic[lvl]
        for g, members in sorted(buckets[lvl].items()):
            summary = aggregate([{"gauge": res["gauge"], "provenance": res["provenance"]} for _, res in members],
                                profile.escalation_threshold)
            value = summary[stat]
            worst = sorted(members, key=lambda m: (-m[1]["gauge"], m[0]))[0]
            out[lvl][g] = {"statistic": stat, "value": value, "band": profile.band(value), "summary": summary,
                           "worst_node": worst[0], "worst_dominant": worst[1]["dominant"],
                           "nodes": sorted(n for n, _ in members),
                           # B4-VER-m4: what the nodes could not read is visible at every level
                           "unavailable": sum(unavail[n] for n, _ in members),
                           "adapter_failures": sum(failures[n] for n, _ in members)}
    return out
