"""ToolGate: the shared tool-call policy for every agent framework adapter (design R1 verdict agents-core-and-adapters).

- Scope: tool.<encoded name>, one-to-one (AG-D10): 'a.b' -> tool.a-x2e-b, 'a-b' -> tool.a--b, 'a_b' -> tool.a_b.
- Refusals: DENY and ESCALATE come back to the model as a short text it can read (refusal='message', the default)
  or as an exception (refusal='raise'). LOCKED always raises ActionLocked: the run must stop.
- Approvals: a person approves the verdict's approval_id; the agent (or the framework's human-in-the-loop step)
  resubmits the same call with the approval, once."""
from __future__ import annotations

import functools
import hashlib
import inspect
import re
from typing import Any, Callable

from ..core import Action, ActionDenied, ActionEscalated, ActionGovernor, ActionLocked, Decision, Verdict

_BAD = re.compile(r"[^A-Za-z0-9_-]")
# AG-D01: frameworks validate tool arguments against a schema built from the signature or a pydantic model; an
# argument missing from it is dropped before the tool runs. Every adapter adds this optional field to the schema.
# (A leading underscore would make it a private pydantic attribute, so the name has none.)
APPROVAL_ARG = "iaiso_approval"
APPROVAL_DESC = "IAIso approval id; only when a person approved this exact call. Leave empty otherwise."


def with_approval_field(model):
    """A pydantic model class extended with the optional approval field (unchanged if it already has it)."""
    from typing import Optional
    from pydantic import Field, create_model
    if model is None or not hasattr(model, "model_fields") or APPROVAL_ARG in model.model_fields:
        return model
    return create_model(f"{model.__name__}Governed", __base__=model,
                        **{APPROVAL_ARG: (Optional[str], Field(default=None, description=APPROVAL_DESC))})


def tool_scope(name: str) -> str:
    """tool.<segment>, where the segment is a one-to-one encoding of the name (AG-D10): letters, digits and '_' stay,
    '-' becomes '--', any other character becomes '-x<hex>-'. Different names never share a scope, so a token for
    'read_file' cannot run 'read.file'. Names whose encoding exceeds 64 characters keep whole tokens up to 44
    characters and end in '-y' plus 16 hex digits of SHA-256 (AG-D11). Tokens written before 0.1.0 for names that
    contain '-' or other non-word characters must be reissued with tool_scope(name)."""
    out = []
    for ch in name:
        if ch.isascii() and (ch.isalnum() or ch == "_"):
            out.append(ch)
        elif ch == "-":
            out.append("--")
        else:
            out.append(f"-x{ord(ch):x}-")
    seg = "".join(out) or "-x0-"
    if len(seg) > 64:
        # AG-D11: cut only between whole tokens and mark the hash with '-y', which no plain encoding contains ('-' is
        # always followed by '-' or 'x' there), so a short name can never produce a hashed scope
        head = ""
        for tok in out:
            if len(head) + len(tok) > 44:
                break
            head += tok
        seg = head + "-y" + hashlib.sha256(name.encode("utf-8")).hexdigest()[:16]
    return f"tool.{seg}"


class ToolGate:
    def __init__(self, governor: ActionGovernor, agent_id: str, token: str | Callable[[], str | None] | None = None,
                 *, refusal: str = "message", tokens_per_call: int = 0):
        if refusal not in ("message", "raise"):
            raise ValueError("refusal must be 'message' or 'raise'")
        self.governor, self.agent_id, self._token = governor, agent_id, token
        self.refusal, self.tokens_per_call = refusal, tokens_per_call
        self._names: dict[str, str] = {}

    def token(self) -> str | None:
        return self._token() if callable(self._token) else self._token

    def scope_for(self, name: str) -> str:
        sc = tool_scope(name)
        prev = self._names.setdefault(sc, name)
        if prev != name:
            raise ValueError(f"tool names {prev!r} and {name!r} map to the same scope {sc}; rename one")
        return sc

    def action(self, name: str, args: dict) -> Action:
        clean = {k: v for k, v in dict(args).items() if k != APPROVAL_ARG}
        return Action("tool", name, self.scope_for(name), self.agent_id, clean, self.tokens_per_call)

    def evaluate(self, name: str, args: dict, approval: str | None = None) -> Verdict:
        approval = approval or (args or {}).get(APPROVAL_ARG)
        if approval is not None and not isinstance(approval, str):
            approval = repr(approval)[:80]   # AG-D06: refused as an unknown approval, never an exception
        return self.governor.evaluate(self.action(name, args or {}), token=self.token(), approval=approval)

    @staticmethod
    def refusal_text(v: Verdict) -> str:
        msg = f"IAIso refused this tool call ({v.decision.value}): {v.reason}"
        if v.decision == Decision.ESCALATE and v.approval_id:
            msg += f". A person must approve request {v.approval_id}; then call the tool again with the same arguments and {APPROVAL_ARG}='{v.approval_id}'."
        return msg

    def refuse(self, v: Verdict) -> str:
        if v.decision == Decision.LOCKED:
            raise ActionLocked(v)
        if self.refusal == "raise":
            raise (ActionEscalated if v.decision == Decision.ESCALATE else ActionDenied)(v)
        return self.refusal_text(v)

    def _done(self, v: Verdict, ok: bool, detail: Any) -> None:
        self.governor.audit.append("action.executed" if ok else "action.failed", self.agent_id,
                                   {"digest": v.action_digest, "result": str(detail)[:2000]})

    def call(self, name: str, args: dict, fn: Callable[[], Any], approval: str | None = None) -> Any:
        v = self.evaluate(name, args, approval)
        if v.decision != Decision.ALLOW:
            return self.refuse(v)
        try:
            res = fn()
        except Exception as e:
            self._done(v, False, f"{type(e).__name__}: {e}")
            raise
        self._done(v, True, res)
        return res

    async def acall(self, name: str, args: dict, fn: Callable[[], Any], approval: str | None = None) -> Any:
        v = self.evaluate(name, args, approval)
        if v.decision != Decision.ALLOW:
            return self.refuse(v)
        try:
            res = fn()
            if inspect.isawaitable(res):
                res = await res
        except Exception as e:
            self._done(v, False, f"{type(e).__name__}: {e}")
            raise
        self._done(v, True, res)
        return res

    def governed(self, fn: Callable, name: str | None = None) -> Callable:
        """Wrap a plain function (sync or async) keeping its signature, so frameworks that build a tool schema from
        the signature (AG2, AutoGen FunctionTool, OpenAI function_tool, CrewAI @tool, LangChain) see the same tool.
        The public signature gains an optional keyword iaiso_approval (stripped before the function runs)."""
        tname = name or fn.__name__
        sig = inspect.signature(fn)
        self.scope_for(tname)
        params = list(sig.parameters.values())
        has_var_kw = any(p.kind == p.VAR_KEYWORD for p in params)
        if APPROVAL_ARG not in sig.parameters:
            extra = inspect.Parameter(APPROVAL_ARG, inspect.Parameter.KEYWORD_ONLY, default=None, annotation="str | None")
            if has_var_kw:
                params.insert(len(params) - 1, extra)
            else:
                params.append(extra)
        public_sig = sig.replace(parameters=params)

        def bound(args, kwargs):
            kwargs = dict(kwargs)
            appr = kwargs.pop(APPROVAL_ARG, None)
            b = sig.bind(*args, **kwargs)
            b.apply_defaults()
            return dict(b.arguments), appr, kwargs

        if inspect.iscoroutinefunction(fn):
            @functools.wraps(fn)
            async def aw(*args, **kwargs):
                a, appr, kw = bound(args, kwargs)
                return await self.acall(tname, a, lambda: fn(*args, **kw), appr)
            aw.__signature__ = public_sig
            return aw

        @functools.wraps(fn)
        def w(*args, **kwargs):
            a, appr, kw = bound(args, kwargs)
            return self.call(tname, a, lambda: fn(*args, **kw), appr)
        w.__signature__ = public_sig
        return w
