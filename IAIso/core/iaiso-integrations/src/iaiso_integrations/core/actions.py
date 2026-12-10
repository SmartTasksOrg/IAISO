"""Actions, decisions and verdicts."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping

_SEGMENT = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def scope_segment(s: str) -> str:
    """A site, tag, machine or tool name used inside a dotted consent scope. Dots, slashes and spaces are refused:
    they would let one name alias another scope (B2 security: tag aliasing)."""
    if not isinstance(s, str) or not _SEGMENT.match(s):
        raise ValueError(f"name {s!r} must match [A-Za-z0-9_-]{{1,64}} to be used in a consent scope")
    return s


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


class Decision(str, Enum):
    ALLOW = "allow"
    ESCALATE = "escalate"   # needs a human approval bound to this action's digest
    DENY = "deny"           # scope, identity or a domain check refused it
    LOCKED = "locked"       # the governor is released/locked or its signals are stale


@dataclass(frozen=True)
class Action:
    """One governed action. `scope` is the consent scope it needs; `args` are recorded and bound into the digest."""
    kind: str
    target: str
    scope: str
    agent_id: str
    args: Mapping[str, Any] = field(default_factory=dict)
    tokens: int = 0
    signal_prefix: str | None = None   # freshness scope: only watched signals with this prefix can lock it (None = all)

    def digest(self) -> str:
        body = {"kind": self.kind, "target": self.target, "scope": self.scope, "agent_id": self.agent_id,
                "args": dict(self.args)}
        return hashlib.sha256(canonical(body).encode()).hexdigest()


@dataclass(frozen=True)
class CheckResult:
    deny: bool = False
    reason: str = ""
    risk: float = 0.0          # 0..1, turned into extra pressure (as extra tool calls)
    escalate: bool = False     # an intervention point: a person must approve this action whatever the pressure


@dataclass
class Verdict:
    decision: Decision
    reason: str
    action_digest: str
    pressure: float
    lifecycle: str
    approval_id: str | None = None
    risk: float = 0.0
    checks: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"decision": self.decision.value, "reason": self.reason, "action_digest": self.action_digest,
                "pressure": round(self.pressure, 6), "lifecycle": self.lifecycle, "approval_id": self.approval_id,
                "risk": round(self.risk, 6), "checks": self.checks}


class ActionRefused(Exception):
    def __init__(self, verdict: Verdict):
        super().__init__(f"{verdict.decision.value}: {verdict.reason}")
        self.verdict = verdict


class ActionDenied(ActionRefused):
    pass


class ActionEscalated(ActionRefused):
    """Raised when a human must approve. verdict.approval_id names the pending request."""


class ActionLocked(ActionRefused):
    pass
