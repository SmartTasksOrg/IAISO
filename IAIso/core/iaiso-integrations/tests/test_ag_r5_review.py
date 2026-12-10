"""Round 5 judge review (devil's advocate on the adapters): each test failed on 6c79512 (STAPP-IAISO-INT-AGENTS)."""
import pytest

from agent_conformance import CALLS, add, delete_all, make_gate, transfer


def _kinds(gate):
    return [(e["kind"], e["data"]) for e in gate.governor.audit.events]


async def test_ag_d02_claude_hook_allow_does_not_override_host_permissions(keys, tmp_path):
    """A PreToolUse 'allow' skips the host's permission prompt and can_use_tool (claude_agent_sdk types.py, can_use_tool
    docstring). IAIso only tightens: on ALLOW the hook must leave the decision to the host's own rules."""
    pytest.importorskip("claude_agent_sdk")
    from iaiso_integrations.agents.claude_agent_sdk import pre_tool_use
    gate = make_gate(keys, tmp_path)
    pre = pre_tool_use(gate)
    out = await pre({"hook_event_name": "PreToolUse", "tool_name": "add", "tool_input": {"a": 1, "b": 2}, "session_id": "s"}, "u1", None)
    assert "permissionDecision" not in out.get("hookSpecificOutput", {})
    out = await pre({"hook_event_name": "PreToolUse", "tool_name": "delete_all", "tool_input": {"path": "/"}, "session_id": "s"}, "u2", None)
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


async def test_ag_d03_mcp_upstream_error_is_audited_as_failed(keys, tmp_path):
    pytest.importorskip("mcp")
    from mcp.server.fastmcp import FastMCP
    from mcp.shared.memory import create_connected_server_and_client_session as connect
    from iaiso_integrations.agents.mcp_gateway import build_gateway
    gate = make_gate(keys, tmp_path)
    up = FastMCP("math")

    def add(a: int, b: int) -> int:
        """Add two integers (this upstream is broken)."""
        raise RuntimeError("upstream exploded")
    up.tool()(add)
    async with connect(up._mcp_server) as upstream:
        async with connect(build_gateway({"math": upstream}, gate)) as client:
            r = await client.call_tool("math__add", {"a": 1, "b": 2})
    assert r.isError
    kinds = [k for k, _ in _kinds(gate)]
    assert "action.failed" in kinds and "action.executed" not in kinds


async def test_ag_d04_claude_post_hook_links_the_pre_decision(keys, tmp_path):
    """An action that ran after IAIso escalated (host asked the person) must say so in the audit, bound to the digest."""
    pytest.importorskip("claude_agent_sdk")
    from iaiso_integrations.agents.claude_agent_sdk import post_tool_use, pre_tool_use
    gate = make_gate(keys, tmp_path)
    pre, post = pre_tool_use(gate), post_tool_use(gate)
    inp = {"hook_event_name": "PreToolUse", "tool_name": "transfer", "tool_input": {"amount": 10}, "session_id": "s"}
    assert (await pre(inp, "u9", None))["hookSpecificOutput"]["permissionDecision"] == "ask"
    await post({**inp, "hook_event_name": "PostToolUse", "tool_response": "sent 10"}, "u9", None)
    rec = [d for k, d in _kinds(gate) if k == "action.executed"][-1]
    assert rec.get("iaiso_decision") == "escalate" and rec.get("released_by") == "host-permission-flow"   # AG-D07 wording
    assert len(rec.get("digest", "")) == 64


async def test_ag_d05_autogen_run_cannot_bypass_the_gate(keys, tmp_path):
    """BaseTool.run is public; calling it on the governed tool must be governed too (bypass by calling the inner path)."""
    pytest.importorskip("autogen_core")
    from autogen_core import CancellationToken
    from autogen_core.tools import FunctionTool
    from iaiso_integrations.agents.autogen import govern_autogen_tool
    gate = make_gate(keys, tmp_path)
    t = govern_autogen_tool(FunctionTool(delete_all, description="d"), gate)
    out = await t.run(t.args_type()(path="/"), CancellationToken())
    assert ("delete_all", "/") not in CALLS and "IAIso refused" in str(out)
    ok = govern_autogen_tool(FunctionTool(add, description="a"), gate)
    assert await ok.run(ok.args_type()(a=2, b=3), CancellationToken()) == 5
