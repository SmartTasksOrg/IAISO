"""MCP governing gateway: an MCP server that exposes the tools of upstream MCP servers as '<server>__<tool>' and runs
every call through the ToolGate (design R1 verdict agents-core-and-adapters, gate AG2). Point the agent at the
gateway only; it has no other path to the upstream servers (B2-R07). Refusals come back as tool errors the model
can read; a locked governor refuses every call."""
from __future__ import annotations

from typing import Any

from .gate import APPROVAL_ARG, ToolGate
from ..core import ActionLocked, Decision

SEP = "__"


def build_gateway(upstreams: dict[str, Any], gate: ToolGate, name: str = "iaiso-gateway"):
    """upstreams: {server_name: mcp.ClientSession (initialized)}. Returns an mcp.server.lowlevel.Server."""
    from mcp import types
    from mcp.server.lowlevel import Server

    srv = Server(name)
    index: dict[str, tuple[str, str]] = {}

    @srv.list_tools()
    async def list_tools() -> list[types.Tool]:
        found: dict[str, list] = {}
        for sname, sess in upstreams.items():
            if SEP in sname:
                raise ValueError(f"server name {sname!r} must not contain {SEP!r}")
            for t in (await sess.list_tools()).tools:
                found.setdefault(f"{sname}{SEP}{t.name}", []).append((sname, t))
        out, new_index = [], {}
        for full, entries in found.items():
            if len(entries) > 1:     # AG-D08: 'a' + '_status' and 'a_' + 'status' both compose to 'a___status'
                gate.governor.audit.append("tool.name_collision", gate.agent_id,
                                           {"name": full, "servers": [s for s, _ in entries]})
                continue
            sname, t = entries[0]
            new_index[full] = (sname, t.name)
            schema = dict(t.inputSchema or {"type": "object"})
            props = dict(schema.get("properties", {}))
            props[APPROVAL_ARG] = {"type": "string", "description": "IAIso approval id, only when a person approved this exact call"}
            schema["properties"] = props
            out.append(types.Tool(name=full, description=f"[governed by IAIso] {t.description or ''}", inputSchema=schema))
        index.clear()
        index.update(new_index)
        return out

    @srv.call_tool(validate_input=False)
    async def call_tool(tool: str, arguments: dict) -> Any:
        if tool not in index:
            await list_tools()
        if tool not in index:
            return types.CallToolResult(content=[types.TextContent(type="text", text=f"unknown tool {tool}")], isError=True)
        sname, tname = index[tool]
        args = dict(arguments or {})
        v = gate.evaluate(tool, args)
        if v.decision != Decision.ALLOW:
            text = gate.refusal_text(v)
            return types.CallToolResult(content=[types.TextContent(type="text", text=text)], isError=True)
        args.pop(APPROVAL_ARG, None)
        try:
            res = await upstreams[sname].call_tool(tname, args)
        except Exception as e:
            gate._done(v, False, f"{type(e).__name__}: {e}")
            raise
        # AG-D03: an upstream error result is a failed action, not an executed one
        gate._done(v, not getattr(res, "isError", False), " ".join(getattr(c, "text", "") for c in res.content)[:2000])
        return res

    return srv
