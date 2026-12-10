"""AutoGen (autogen-agentchat / autogen-core 0.7): wrap a BaseTool so run_json goes through the ToolGate.
AG2 (the ag2 package): use ag2_tool(fn, gate) to build a governed ag2 FunctionTool from a plain function."""
from __future__ import annotations

from typing import Any, Mapping

from .gate import APPROVAL_ARG, ToolGate, with_approval_field


def govern_autogen_tool(inner: Any, gate: ToolGate):
    from autogen_core.tools import BaseTool

    gate.scope_for(inner.name)

    class GovernedAutogenTool(BaseTool):
        def __init__(self):
            super().__init__(with_approval_field(inner.args_type()), inner.return_type(), inner.name, f"[governed by IAIso] {inner.description}")

        async def run(self, args, cancellation_token):
            # AG-D05: run() is public too; without the gate here it was a way round it
            data = args.model_dump() if hasattr(args, "model_dump") else dict(args)
            clean = inner.args_type()(**{k: v for k, v in data.items() if k != APPROVAL_ARG})
            return await gate.acall(inner.name, data, lambda: inner.run(clean, cancellation_token))

        async def run_json(self, args: Mapping[str, Any], cancellation_token, call_id: str | None = None) -> Any:
            clean = {k: v for k, v in dict(args).items() if k != APPROVAL_ARG}
            return await gate.acall(inner.name, dict(args), lambda: inner.run_json(clean, cancellation_token, call_id))

        def return_value_as_string(self, value: Any) -> str:
            return value if isinstance(value, str) else inner.return_value_as_string(value)

    return GovernedAutogenTool()


def ag2_tool(fn, gate: ToolGate, **kw):
    import ag2
    return ag2.tool(gate.governed(fn, kw.get("name")), **kw)
