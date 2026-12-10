"""Tighten-only profiles for the action governor (same rule as iaiso-arm's C profiles: composition never loosens).

A profile JSON: {"id", "pressure": {PressureConfig fields}, "governor": {"approval_ttl_seconds", "max_signal_age_s"},
"evidence": [obligation -> mechanism rows], "status": "draft" | "reviewed"}."""
from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from importlib import resources
from typing import Any

from iaiso import PressureConfig

_MIN = {"escalation_threshold", "release_threshold", "dissipation_per_step", "dissipation_per_second"}
_MAX = {"token_coefficient", "tool_coefficient", "depth_coefficient"}
_CAPS = {"max_total_tokens", "max_total_tool_calls", "max_total_steps", "budget_usd"}   # 0 = no cap


@dataclass
class Profile:
    id: str
    pressure: dict = field(default_factory=dict)
    governor: dict = field(default_factory=dict)
    evidence: list = field(default_factory=list)
    status: str = "draft"

    def pressure_config(self, base: PressureConfig | None = None) -> PressureConfig:
        b = {f.name: getattr(base or PressureConfig(), f.name) for f in fields(PressureConfig)}
        b.update({k: v for k, v in self.pressure.items() if k in b})
        return PressureConfig(**b)


def load_profile(name_or_path: str) -> Profile:
    """A bundled profile by id ('ot/iec-62443-sl2', 'cnc/eu-machinery-regulation', ...) or a JSON file path."""
    if name_or_path.endswith(".json"):
        with open(name_or_path, encoding="utf-8") as f:
            d = json.load(f)
    else:
        pkg, _, pid = name_or_path.partition("/")
        d = json.loads(resources.files(f"iaiso_integrations.{pkg}").joinpath("profiles", f"{pid}.json").read_text("utf-8"))
    return Profile(d["id"], d.get("pressure", {}), d.get("governor", {}), d.get("evidence", []), d.get("status", "draft"))


def _tight(k: str, a: Any, b: Any) -> Any:
    if k in _MIN:
        return min(a, b)
    if k in _MAX:
        return max(a, b)
    if k in _CAPS:
        nz = [x for x in (a, b) if x]
        return min(nz) if nz else 0
    if k == "post_release_lock":
        return bool(a) or bool(b)
    if k == "approval_ttl_seconds" or k == "max_signal_age_s":
        return min(a, b)
    return a if a == b else b


def compose_profiles(*profiles: Profile) -> Profile:
    """Left to right, each value only tightens. Unknown keys keep the stricter-by-definition later value."""
    if not profiles:
        raise ValueError("no profiles")
    out = Profile("+".join(p.id for p in profiles), dict(profiles[0].pressure), dict(profiles[0].governor),
                  list(profiles[0].evidence), profiles[0].status)
    for p in profiles[1:]:
        for sect, src in (("pressure", p.pressure), ("governor", p.governor)):
            cur = getattr(out, sect)
            for k, v in src.items():
                cur[k] = _tight(k, cur[k], v) if k in cur else v
        out.evidence += p.evidence
        out.status = "draft" if "draft" in (out.status, p.status) else "reviewed"
    pc = out.pressure
    if "escalation_threshold" in pc and "release_threshold" in pc and pc["escalation_threshold"] >= pc["release_threshold"]:
        raise ValueError("composed profile has escalation_threshold >= release_threshold")
    return out
