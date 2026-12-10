"""Adapter conformance against the real framework packages (versions in pow/hw/00_env/venv-int.freeze.txt)."""
import asyncio
import json

import pytest

from agent_conformance import CALLS, add, delete_all, make_gate, transfer
from iaiso_integrations.agents import ToolGate, tool_scope
from iaiso_integrations.core import ActionLocked


def test_tool_scope_mapping_and_collisions(keys, tmp_path):
    g = make_gate(keys, tmp_path)
    assert tool_scope("files.read") == "tool.files-x2e-read"     # AG-D10: one-to-one, no aliasing
    assert len({tool_scope(n) for n in ("files.read", "files_read", "files-read", "files--read", "files-x2e-read")}) == 5
    g.scope_for("files.read")
    g.scope_for("files_read")


def _approval(text: str) -> str:
    return text.split("request ")[1].split(";")[0]


def _scenario_sync(call):
    """call(name, **kwargs) -> result. Shared expectations."""
    assert call("add", a=2, b=3) in (5, "5")
    out = call("delete_all", path="/")
    assert "IAIso refused" in str(out) and ("delete_all", "/") not in CALLS
    esc = call("transfer", amount=10)
    assert "escalate" in str(esc) and ("transfer", 10) not in CALLS
    return _approval(str(esc))


# ------------------------------------------------------------------ plain functions (AG2, OpenAI function_tool, etc.)
def test_governed_function(keys, tmp_path):
    gate = make_gate(keys, tmp_path)
    fns = {f.__name__: gate.governed(f) for f in (add, delete_all, transfer)}
    import inspect
    gs = inspect.signature(fns["add"])
    assert [p for p in gs.parameters if p != "iaiso_approval"] == list(inspect.signature(add).parameters)
    assert gs.return_annotation == inspect.signature(add).return_annotation
    aid = _scenario_sync(lambda n, **k: fns[n](**k))
    gate.governor.approvals.approve(aid, "cfo-anna")
    assert fns["transfer"](amount=10, iaiso_approval=aid) == "sent 10"
    assert "IAIso refused" in fns["transfer"](amount=10, iaiso_approval=aid)       # single use
    with pytest.raises(ActionLocked):
        for _ in range(20):
            fns["delete_all"](path="/")


# ------------------------------------------------------------------ MCP gateway
async def test_mcp_gateway(keys, tmp_path):
    pytest.importorskip("mcp")
    from mcp.server.fastmcp import FastMCP
    from mcp.shared.memory import create_connected_server_and_client_session as connect
    from iaiso_integrations.agents.mcp_gateway import build_gateway
    gate = make_gate(keys, tmp_path)
    up = FastMCP("math")
    for f in (add, delete_all, transfer):
        up.tool()(f)
    async with connect(up._mcp_server) as upstream:
        gw = build_gateway({"math": upstream}, gate)
        async with connect(gw) as client:
            names = [t.name for t in (await client.list_tools()).tools]
            assert set(names) == {"math__add", "math__delete_all", "math__transfer"}
            r = await client.call_tool("math__add", {"a": 2, "b": 3})
            assert not r.isError and "5" in r.content[0].text
            r = await client.call_tool("math__delete_all", {"path": "/"})
            assert r.isError and "IAIso refused" in r.content[0].text and ("delete_all", "/") not in CALLS
            r = await client.call_tool("math__transfer", {"amount": 10})
            assert r.isError and "escalate" in r.content[0].text
            aid = _approval(r.content[0].text)
            gate.governor.approvals.approve(aid, "cfo-anna")
            r = await client.call_tool("math__transfer", {"amount": 10, "iaiso_approval": aid})
            assert not r.isError and ("transfer", 10) in CALLS
            for _ in range(20):
                r = await client.call_tool("math__delete_all", {"path": "/"})
            assert r.isError and "locked" in r.content[0].text


# ------------------------------------------------------------------ LangGraph ToolNode
async def test_langgraph_toolnode(keys, tmp_path):
    pytest.importorskip("langgraph")
    from langchain_core.messages import AIMessage
    from iaiso_integrations.agents.langgraph import governed_tool_node
    gate = make_gate(keys, tmp_path)
    from langgraph.graph import END, START, MessagesState, StateGraph
    sg = StateGraph(MessagesState)
    sg.add_node("tools", governed_tool_node([add, delete_all, transfer], gate))
    sg.add_edge(START, "tools")
    sg.add_edge("tools", END)
    graph = sg.compile()

    async def call(name, **kw):
        msg = AIMessage(content="", tool_calls=[{"name": name, "args": kw, "id": "c1", "type": "tool_call"}])
        out = await graph.ainvoke({"messages": [msg]})
        return out["messages"][-1].content
    assert await call("add", a=2, b=3) == "5"
    out = await call("delete_all", path="/")
    assert "IAIso refused" in out and ("delete_all", "/") not in CALLS
    esc = await call("transfer", amount=10)
    gate.governor.approvals.approve(_approval(esc), "cfo-anna")
    assert await call("transfer", amount=10, iaiso_approval=_approval(esc)) == "sent 10"


# ------------------------------------------------------------------ AutoGen
async def test_autogen_tool(keys, tmp_path):
    pytest.importorskip("autogen_core")
    from autogen_core import CancellationToken
    from autogen_core.tools import FunctionTool
    from iaiso_integrations.agents.autogen import govern_autogen_tool
    gate = make_gate(keys, tmp_path)
    tools = {f.__name__: govern_autogen_tool(FunctionTool(f, description=f.__doc__), gate) for f in (add, delete_all, transfer)}
    ct = CancellationToken()
    assert await tools["add"].run_json({"a": 2, "b": 3}, ct) == 5
    out = await tools["delete_all"].run_json({"path": "/"}, ct)
    assert "IAIso refused" in out and ("delete_all", "/") not in CALLS
    esc = await tools["transfer"].run_json({"amount": 10}, ct)
    gate.governor.approvals.approve(_approval(esc), "cfo-anna")
    assert await tools["transfer"].run_json({"amount": 10, "iaiso_approval": _approval(esc)}, ct) == "sent 10"


# ------------------------------------------------------------------ AG2
def test_ag2_tool(keys, tmp_path):
    pytest.importorskip("ag2")
    from iaiso_integrations.agents.autogen import ag2_tool
    gate = make_gate(keys, tmp_path)
    t = ag2_tool(add, gate)
    assert t.name == "add"
    gd = gate.governed(delete_all)
    assert "IAIso refused" in gd(path="/") and ("delete_all", "/") not in CALLS


# ------------------------------------------------------------------ OpenAI Agents SDK
async def test_openai_agents_function_tool(keys, tmp_path):
    pytest.importorskip("agents")
    from agents import function_tool
    from agents.tool_context import ToolContext
    from iaiso_integrations.agents.openai_agents import govern_function_tool
    gate = make_gate(keys, tmp_path)
    tools = {f.__name__: govern_function_tool(function_tool(f), gate) for f in (add, delete_all, transfer)}

    async def call(name, **kw):
        js = json.dumps(kw)
        return await tools[name].on_invoke_tool(ToolContext(context=None, tool_name=name, tool_call_id="c1", tool_arguments=js), js)
    assert str(await call("add", a=2, b=3)) == "5"
    out = await call("delete_all", path="/")
    assert "IAIso refused" in str(out) and ("delete_all", "/") not in CALLS
    esc = await call("transfer", amount=10)
    gate.governor.approvals.approve(_approval(esc), "cfo-anna")
    assert "sent 10" in str(await call("transfer", amount=10, iaiso_approval=_approval(esc)))


# ------------------------------------------------------------------ Claude Agent SDK hooks
async def test_claude_agent_sdk_hooks(keys, tmp_path):
    pytest.importorskip("claude_agent_sdk")
    from iaiso_integrations.agents.claude_agent_sdk import iaiso_hooks, pre_tool_use
    gate = make_gate(keys, tmp_path)
    hooks = iaiso_hooks(gate)
    assert set(hooks) == {"PreToolUse", "PostToolUse"}
    pre = pre_tool_use(gate)

    async def decide(tool, inp):
        out = await pre({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": inp, "session_id": "s"}, "u1", None)
        hso = out.get("hookSpecificOutput", {})
        return hso.get("permissionDecision"), hso.get("permissionDecisionReason")
    assert (await decide("add", {"a": 1, "b": 2}))[0] is None      # AG-D02: the host's own permission rules decide
    assert (await decide("delete_all", {"path": "/"}))[0] == "deny"
    assert (await decide("transfer", {"amount": 10}))[0] == "ask"
    for _ in range(20):
        d = await decide("delete_all", {"path": "/"})
    assert d[0] == "deny" and "locked" in d[1]


# ------------------------------------------------------------------ SmartTasks family
def test_smarttasks_wiring(keys, tmp_path):
    pytest.importorskip("sf_smartgate")
    from sf_smartgate import Gate
    from iaiso_integrations.agents.smarttasks import fabric_pressure, smartgate_check
    from iaiso_integrations.core import Action, ActionGovernor, Decision
    sg = Gate()
    g = ActionGovernor("exec-sg")
    g.checks.append(smartgate_check(sg))
    v = g.evaluate(Action("tool", "read_report", "tool.read_report", "agent-1", {}))
    assert v.decision in (Decision.ALLOW, Decision.ESCALATE, Decision.DENY)
    assert any(c["check"] == "smartgate" for c in v.checks)
    fp = fabric_pressure({"node-a": g, "node-b": ActionGovernor("exec-b")})
    assert fp.peak_node in ("node-a", "node-b") and 0.0 <= fp.value <= 1.0


def test_ag_d01_every_adapter_exposes_the_approval_argument(keys, tmp_path):
    """AG-D01: a model can only send an approval if the tool schema has the field."""
    import inspect
    gate = make_gate(keys, tmp_path)
    assert "iaiso_approval" in inspect.signature(gate.governed(add)).parameters
    from langchain_core.tools import tool as lc
    from iaiso_integrations.agents.langgraph import govern_tools
    assert "iaiso_approval" in govern_tools([lc(transfer)], gate)[0].args
    from agents import function_tool
    from iaiso_integrations.agents.openai_agents import govern_function_tool
    s = govern_function_tool(function_tool(transfer), gate).params_json_schema
    assert "iaiso_approval" in s["properties"] and "iaiso_approval" in s.get("required", [])
    from autogen_core.tools import FunctionTool
    from iaiso_integrations.agents.autogen import govern_autogen_tool
    assert "iaiso_approval" in govern_autogen_tool(FunctionTool(transfer, description="t"), gate).schema["parameters"]["properties"]
