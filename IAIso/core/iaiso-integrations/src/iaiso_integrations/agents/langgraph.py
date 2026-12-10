"""LangGraph / LangChain: wrap tools so a ToolNode (or any LangChain tool caller) goes through the ToolGate."""
from __future__ import annotations

import json
from typing import Any, Sequence

from .gate import APPROVAL_ARG, APPROVAL_DESC, ToolGate, with_approval_field


def govern_tools(tools: Sequence[Any], gate: ToolGate) -> list:
    from langchain_core.tools import BaseTool, StructuredTool, tool as lc_tool

    def bind(inner):              # AG-D09: a closure, not a default argument the model could override (_inner=...)
        def run(**kwargs):
            return gate.call(inner.name, kwargs, lambda: inner.invoke({k: v for k, v in kwargs.items() if k != APPROVAL_ARG}))

        async def arun(**kwargs):
            return await gate.acall(inner.name, kwargs, lambda: inner.ainvoke({k: v for k, v in kwargs.items() if k != APPROVAL_ARG}))
        return run, arun

    out = []
    for t in tools:
        if not isinstance(t, BaseTool):
            t = lc_tool(t)
        inner = t
        schema = inner.args_schema
        if isinstance(schema, dict):  # AG-D09: JSON-schema dicts get the approval property too
            schema = json.loads(json.dumps(schema))
            schema.setdefault("properties", {})[APPROVAL_ARG] = {"type": ["string", "null"], "description": APPROVAL_DESC}
        else:
            schema = with_approval_field(schema)
        run, arun = bind(inner)
        gate.scope_for(inner.name)
        out.append(StructuredTool.from_function(func=run, coroutine=arun, name=inner.name,
                                                description=f"[governed by IAIso] {inner.description}",
                                                args_schema=schema))
    return out


def governed_tool_node(tools: Sequence[Any], gate: ToolGate, **kw):
    from langgraph.prebuilt import ToolNode
    return ToolNode(govern_tools(tools, gate), **kw)
