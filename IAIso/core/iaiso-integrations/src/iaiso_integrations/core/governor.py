"""ActionGovernor: one decision path for every governed action (tool call, setpoint write, NC upload).

Order (design R1 section 2): stale signals -> released/locked -> approval -> consent -> checks -> pressure step.
Every evaluated action that is not already locked adds pressure, including denied ones: an agent probing a
boundary (a prompt-injected loop, say) climbs towards escalation and release instead of retrying for free."""
from __future__ import annotations

import inspect
import threading
import time
from typing import Any, Awaitable, Callable, Iterable

from iaiso import Lifecycle, PressureConfig, PressureEngine, StepInput, StepOutcome

from .actions import (Action, ActionDenied, ActionEscalated, ActionLocked, CheckResult, Decision, Verdict, canonical)
from .approvals import ApprovalBroker, ApprovalError
from .audit import AuditChain

Check = Callable[[Action], CheckResult]


class SignalWatch:
    """Fail-closed freshness. touch(name) on every good reading; a watched signal never seen, or older than
    max_age_s, is stale and locks new actions until it recovers."""

    def __init__(self, max_age_s: float, clock: Callable[[], float] = time.monotonic):
        self.max_age, self.clock = max_age_s, clock
        self._seen: dict[str, float | None] = {}
        self._lock = threading.Lock()

    def watch(self, *names: str) -> "SignalWatch":
        with self._lock:
            for n in names:
                self._seen.setdefault(n, None)
        return self

    def watching(self, name: str) -> bool:
        with self._lock:
            return name in self._seen

    def touch(self, name: str) -> None:
        with self._lock:
            self._seen[name] = self.clock()

    def stale(self, prefix: str | None = None) -> str | None:
        now = self.clock()
        with self._lock:
            for n, t in self._seen.items():
                if prefix is not None and not n.startswith(prefix):
                    continue
                if t is None or now - t > self.max_age:
                    return n
        return None


class _ChainSink:
    """Bridges the reference engine's own audit events into the hash chain."""

    def __init__(self, chain: AuditChain):
        self.chain = chain

    def emit(self, event) -> None:
        self.chain.append(f"engine.{event.kind}", "iaiso-engine", {"execution_id": event.execution_id, **event.data})


class ActionGovernor:
    def __init__(self, execution_id: str, *, config: PressureConfig | None = None, verifier: Any = None,
                 checks: Iterable[Check] = (), audit: AuditChain | None = None,
                 approvals: ApprovalBroker | None = None, risk_tool_calls: int = 3,
                 signals: SignalWatch | None = None, record_args: bool = True, clock: Callable[[], float] = time.monotonic):
        self.execution_id = execution_id
        self.config = config or PressureConfig(max_total_steps=10_000)
        self.verifier, self.checks = verifier, list(checks)
        self.audit = audit or AuditChain()
        self.approvals = approvals or ApprovalBroker()
        self.risk_tool_calls, self.signals, self.record_args = risk_tool_calls, signals, record_args
        self.engine = PressureEngine(self.config, execution_id=execution_id, audit_sink=_ChainSink(self.audit),
                                     clock=clock, enforcement_mode="permissive")
        self._lock = threading.RLock()

    # -------------------------------------------------------------- state
    @property
    def pressure(self) -> float:
        return self.engine.pressure

    @property
    def lifecycle(self) -> str:
        return self.engine.lifecycle.value

    def reset(self, operator: str) -> None:
        """Operator action: clears pressure and a lock. Recorded with the operator's identity."""
        if not operator:
            raise ValueError("reset needs the operator's identity")
        with self._lock:
            self.engine.reset(by=operator)
            self.audit.append("governor.reset", operator, {"execution_id": self.execution_id})

    # -------------------------------------------------------------- decisions
    def _verdict(self, action: Action, digest: str, decision: Decision, reason: str, risk: float = 0.0,
                 checks: list | None = None, approval_id: str | None = None) -> Verdict:
        v = Verdict(decision, reason, digest, self.engine.pressure, self.engine.lifecycle.value, approval_id, risk,
                    checks or [])
        self.audit.append("action.decided", action.agent_id, {"digest": digest, **v.to_dict()})
        return v

    def evaluate(self, action: Action, *, token: str | None = None, approval: str | None = None) -> Verdict:
        with self._lock:
            digest = action.digest()
            req = {"kind": action.kind, "target": action.target, "scope": action.scope, "digest": digest,
                   "tokens": action.tokens}
            if self.record_args:
                req["args"] = dict(action.args)
            self.audit.append("action.requested", action.agent_id, req)

            stale = self.signals.stale(action.signal_prefix) if self.signals else None
            if stale:
                return self._verdict(action, digest, Decision.LOCKED, f"signal '{stale}' is stale or missing (fail closed)")
            if self.engine.lifecycle in (Lifecycle.RELEASED, Lifecycle.LOCKED):
                return self._verdict(action, digest, Decision.LOCKED,
                                     "governor released or locked; an operator must reset it")

            denied: str | None = None
            approved_by: str | None = None
            if approval is not None:
                # OT-D03: an approval only lifts the escalation. Consent and every check still run, and the approval
                # is spent only if the action passes them (a stale approval cannot carry an action the plant has
                # since made unsafe, and a refused retry does not burn it).
                try:
                    approved_by = self.approvals.peek(approval, digest).approved_by
                except ApprovalError as e:
                    denied = f"approval rejected: {e}"

            if denied is None and self.verifier is not None:
                denied = self._consent(action, token)

            risk, results, intervene = 0.0, [], []
            if denied is not None:
                risk = 1.0      # an out-of-scope or bad-approval attempt is itself a high-risk signal (OT-D02)
            if denied is None:
                for chk in self.checks:
                    try:
                        cr = chk(action)
                    except Exception as e:  # a broken check fails closed
                        cr = CheckResult(True, f"check {getattr(chk, '__name__', chk)!r} raised {type(e).__name__}: {e}")
                    results.append({"check": getattr(chk, "__name__", type(chk).__name__), "deny": cr.deny,
                                    "reason": cr.reason, "risk": cr.risk, "escalate": cr.escalate})
                    if cr.escalate:
                        intervene.append(cr.reason or "intervention point")
                    risk += max(0.0, min(1.0, cr.risk))
                    if cr.deny:
                        denied = cr.reason or "denied by check"
                        break

            # risk is charged as extra tool calls: the reference engine scales tokens per thousand, so a risk weight
            # expressed in tokens would vanish next to LLM token counts (OT-D01, found by the injection demo)
            out = self.engine.step(StepInput(tokens=int(action.tokens), tool_calls=1 + int(round(risk * self.risk_tool_calls)),
                                             tag=action.kind[:64]))
            if out in (StepOutcome.RELEASED, StepOutcome.LOCKED):
                return self._verdict(action, digest, Decision.LOCKED,
                                     "pressure reached the release threshold; the agent's authority is removed until an operator resets",
                                     risk, results)
            if denied is not None:
                return self._verdict(action, digest, Decision.DENY, denied, risk, results)
            if approved_by is not None:
                try:
                    r = self.approvals.consume(approval, digest)
                except ApprovalError as e:
                    return self._verdict(action, digest, Decision.DENY, f"approval rejected: {e}", risk, results)
                self.audit.append("approval.used", r.approved_by or "", {"approval_id": r.id, "digest": digest})
                return self._verdict(action, digest, Decision.ALLOW, f"approved by {r.approved_by}", risk, results)
            if out == StepOutcome.ESCALATED or intervene:
                r = self.approvals.request(digest, action.agent_id, {"kind": action.kind, "target": action.target,
                                                                     "args": dict(action.args)})
                self.audit.append("approval.requested", action.agent_id, {"approval_id": r.id, "digest": digest,
                                                                          "expires": r.expires})
                why = ("; ".join(intervene) + ": a person must approve this exact action") if intervene else \
                    "pressure above the escalation threshold: a person must approve this exact action"
                return self._verdict(action, digest, Decision.ESCALATE, why, risk, results, r.id)
            return self._verdict(action, digest, Decision.ALLOW, "within scope, checks and pressure", risk, results)

    def _consent(self, action: Action, token: str | None) -> str | None:
        if not token:
            return f"consent token required for scope {action.scope}"
        try:
            scope = self.verifier.verify(token, execution_id=self.execution_id)
        except Exception as e:
            return f"consent token rejected: {type(e).__name__}"
        if scope.subject != action.agent_id:
            return "consent token was issued to a different subject"
        if not scope.grants(action.scope):
            return f"consent token does not grant {action.scope}"
        return None

    # -------------------------------------------------------------- execution
    def _raise(self, v: Verdict):
        raise {Decision.DENY: ActionDenied, Decision.ESCALATE: ActionEscalated, Decision.LOCKED: ActionLocked}[v.decision](v)

    def _done(self, action: Action, v: Verdict, ok: bool, detail: Any) -> None:
        self.audit.append("action.executed" if ok else "action.failed", action.agent_id,
                          {"digest": v.action_digest, "result": detail if isinstance(detail, (str, int, float, bool, type(None))) else canonical(detail)})

    def run(self, action: Action, fn: Callable[[], Any], *, token: str | None = None, approval: str | None = None) -> Any:
        v = self.evaluate(action, token=token, approval=approval)
        if v.decision != Decision.ALLOW:
            self._raise(v)
        try:
            res = fn()
        except Exception as e:
            self._done(action, v, False, f"{type(e).__name__}: {e}")
            raise
        self._done(action, v, True, res if isinstance(res, (str, int, float, bool, type(None))) else repr(res)[:2000])
        return res

    async def arun(self, action: Action, fn: Callable[[], Awaitable[Any] | Any], *, token: str | None = None,
                   approval: str | None = None) -> Any:
        v = self.evaluate(action, token=token, approval=approval)
        if v.decision != Decision.ALLOW:
            self._raise(v)
        try:
            res = fn()
            if inspect.isawaitable(res):
                res = await res
        except Exception as e:
            self._done(action, v, False, f"{type(e).__name__}: {e}")
            raise
        self._done(action, v, True, res if isinstance(res, (str, int, float, bool, type(None))) else repr(res)[:2000])
        return res
