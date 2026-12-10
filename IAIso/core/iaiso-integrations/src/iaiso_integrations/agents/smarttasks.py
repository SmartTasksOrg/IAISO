"""SmartTasks family wiring.
- SmartGate: smartgate_check(gate) is an ActionGovernor check: SmartGate 'block' -> deny, 'prompt' -> an
  intervention point (escalate, naming SmartGate's approval id), anything else -> no objection. IAIso lock ->
  smartgate_kill(...) kills the agent in SmartGate too.
- SmartFabric: fabric_samples / fabric_pressure publish each governor's pressure as fleet NodeSamples.
- SmartAgency: smartagency_check(monitor, verb_for) is a check: a contract decision other than allow denies."""
from __future__ import annotations

import itertools
from typing import Any, Callable

from ..core import Action, ActionGovernor, CheckResult

_ids = itertools.count(1)


def smartgate_check(sg_gate: Any, action_type: str = "tool_call", reversible: Callable[[Action], bool] | None = None):
    def check(a: Action) -> CheckResult:
        d = sg_gate.evaluate({"action_id": f"iaiso-{a.digest()[:16]}-{next(_ids)}", "agent_id": a.agent_id,
                              "action_type": action_type, "target": a.target,
                              "reversible": bool(reversible(a)) if reversible else True})
        dec = d.get("decision")
        if dec == "block":
            return CheckResult(True, f"SmartGate blocked: {', '.join(map(str, d.get('reasons', [])))}", 1.0)
        if dec == "prompt":
            return CheckResult(False, f"SmartGate asks a person (approval {d.get('approval_id')})", 0.5, escalate=True)
        return CheckResult()
    check.__name__ = "smartgate"
    return check


def smartgate_kill(sg_gate: Any, governor: ActionGovernor, agent_id: str, by: str = "iaiso") -> dict | None:
    if governor.lifecycle in ("locked", "released"):
        return sg_gate.kill_agent(agent_id, reason="IAIso release threshold reached", by=by)
    return None


def fabric_samples(governors: dict[str, ActionGovernor], centrality: dict[str, float] | None = None) -> list:
    from sf_smartfabric import NodeSample
    c = centrality or {}
    return [NodeSample(node, float(g.pressure), float(c.get(node, 1.0))) for node, g in governors.items()]


def fabric_pressure(governors: dict[str, ActionGovernor], escalation_threshold: float = 0.85, **kw):
    from sf_smartfabric import fleet_pressure
    return fleet_pressure(fabric_samples(governors, **kw), escalation_threshold=escalation_threshold)


def smartagency_check(monitor: Any, verb_for: Callable[[Action], str] = lambda a: "invoke"):
    def check(a: Action) -> CheckResult:
        d = monitor.check(a.agent_id, verb_for(a), a.target, tool_calls=1)
        out = str(getattr(d, "outcome", "")).lower()
        if out not in ("allow", "allowed", "ok", "permit"):
            return CheckResult(True, f"SmartAgency contract: {out} ({'; '.join(map(str, getattr(d, 'reasons', [])))})", 1.0)
        return CheckResult()
    check.__name__ = "smartagency"
    return check
