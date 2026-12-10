"""Claude Agent SDK: PreToolUse / PostToolUse hooks.

DENY and LOCKED -> 'deny' (LOCKED denies every later call too). ESCALATE -> 'ask' (the host's own permission prompt asks
the person) or 'deny' when escalate_as='deny'. ALLOW -> no decision (AG-D02): a PreToolUse 'allow' would skip the host's
permission prompt and can_use_tool, and IAIso only tightens, so the host's own permission rules still decide. Pass
allow_as='allow' only if IAIso is meant to be the sole permission authority.
The PostToolUse record carries the action digest and IAIso's decision; a call that ran after an escalation is recorded
as released by the host's permission flow (AG-D04, AG-D07): no IAIso single-use approval exists on this adapter. If the
host auto-allows (allowed_tools, bypassPermissions, a can_use_tool that says yes), use escalate_as='deny'. The
PreToolUse matcher blocks on hook failure (AG-D06). Use: ClaudeAgentOptions(hooks=iaiso_hooks(gate))."""
from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Any

from .gate import ToolGate
from ..core import Decision

_MAX_PENDING = 1024


def _pending(gate: ToolGate) -> tuple[OrderedDict, threading.Lock]:
    if not hasattr(gate, "_claude_pending"):
        gate._claude_pending = (OrderedDict(), threading.Lock())
    return gate._claude_pending


def pre_tool_use(gate: ToolGate, escalate_as: str = "ask", allow_as: str | None = None):
    if escalate_as not in ("ask", "deny") or allow_as not in (None, "allow"):
        raise ValueError("escalate_as must be 'ask' or 'deny'; allow_as must be None or 'allow'")

    async def hook(input_data: dict, tool_use_id: str | None, context: Any) -> dict:
        try:
            v = gate.evaluate(input_data.get("tool_name", "?"), dict(input_data.get("tool_input") or {}))
        except Exception as e:   # AG-D06: any failure denies; a raised exception would count as "no decision"
            gate.governor.audit.append("action.failed", gate.agent_id, {"tool": input_data.get("tool_name"),
                                       "error": f"{type(e).__name__}: {e}"[:500]})
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                           "permissionDecisionReason": f"IAIso could not evaluate this call ({type(e).__name__}); denied"}}
        if v.decision == Decision.ALLOW:
            decision = allow_as
        elif v.decision == Decision.ESCALATE:
            decision = escalate_as
        else:
            decision = "deny"
        if tool_use_id and decision != "deny":
            pend, lock = _pending(gate)
            with lock:
                pend[tool_use_id] = (v.action_digest, v.decision.value, decision)
                while len(pend) > _MAX_PENDING:
                    pend.popitem(last=False)
        if decision is None:
            return {}
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                       "permissionDecisionReason": gate.refusal_text(v) if decision != "allow" else "IAIso: allowed"}}
    return hook


def post_tool_use(gate: ToolGate):
    async def hook(input_data: dict, tool_use_id: str | None, context: Any) -> dict:
        pend, lock = _pending(gate)
        with lock:
            digest, iaiso, host = pend.pop(tool_use_id, (None, "unknown", None)) if tool_use_id else (None, "unknown", None)
        rec = {"tool": input_data.get("tool_name"), "tool_use_id": tool_use_id, "digest": digest, "iaiso_decision": iaiso,
               "result": str(input_data.get("tool_response"))[:2000]}
        if iaiso == Decision.ESCALATE.value and host == "ask":
            # AG-D07: the host decided ("ask" goes to its prompt, can_use_tool or allow rules). No IAIso approval was
            # requested or spent, so this records who released it, not that a person approved.
            rec["released_by"] = "host-permission-flow"
        gate.governor.audit.append("action.executed", gate.agent_id, rec)
        return {}
    return hook


def iaiso_hooks(gate: ToolGate, escalate_as: str = "ask", allow_as: str | None = None) -> dict:
    from claude_agent_sdk import HookMatcher
    # AG-D06: on_failure="block" so a hook that raises or times out blocks the call (unset counts as no decision)
    return {"PreToolUse": [HookMatcher(hooks=[pre_tool_use(gate, escalate_as, allow_as)], on_failure="block")],
            "PostToolUse": [HookMatcher(hooks=[post_tool_use(gate)])]}
