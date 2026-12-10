"""CrewAI: wrap a crewai BaseTool so every run goes through the ToolGate."""
from __future__ import annotations

from typing import Any

from .gate import APPROVAL_ARG, ToolGate, with_approval_field


def govern_crewai_tool(inner: Any, gate: ToolGate):
    from crewai.tools import BaseTool
    from pydantic import ConfigDict

    gate.scope_for(inner.name)

    class GovernedCrewTool(BaseTool):
        model_config = ConfigDict(arbitrary_types_allowed=True)
        name: str = inner.name
        description: str = f"[governed by IAIso] {inner.description}"
        args_schema: Any = with_approval_field(inner.args_schema)

        def _run(self, **kwargs: Any) -> Any:
            clean = {k: v for k, v in kwargs.items() if k != APPROVAL_ARG}
            return gate.call(inner.name, kwargs, lambda: inner.run(**clean))

    return GovernedCrewTool()
