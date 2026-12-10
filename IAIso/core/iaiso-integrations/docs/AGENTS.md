# AI agent frameworks

One `ToolGate` decides every tool call; each adapter only translates the decision into the framework's idiom.

| Decision | What the model or framework sees |
|---|---|
| allow | the tool runs; result and digest go to the audit |
| deny | a short refusal text (`refusal="message"`, default) or `ActionDenied` (`refusal="raise"`); the tool never runs; pressure still rises |
| escalate | refusal text naming an approval request; after a person approves, the model calls the same tool with the same arguments plus `iaiso_approval=<id>` (single use) |
| locked | `ActionLocked` is raised (the run stops); MCP returns an error; the Claude hook denies |

A governed tool object has no ungoverned entry point: AutoGen's public `run()` is gated as well as `run_json()` (AG-D05).
An upstream MCP error result is audited as `action.failed` (AG-D03).

Every adapter except the Claude hooks adds an optional `iaiso_approval` field to the tool's schema or signature
(AG-D01; dict schemas included, AG-D09): frameworks drop arguments their schema does not declare. A non-string
approval value is refused, never an error (AG-D06). The MCP gateway refuses to expose two upstream tools whose
composed names collide (AG-D08).

## Setup shared by all adapters

```python
from iaiso import ConsentIssuer, ConsentVerifier, PressureConfig
from iaiso_integrations.core import ActionGovernor, AuditChain, ApprovalBroker
from iaiso_integrations.agents import ToolGate

gov = ActionGovernor("support-bot-prod", config=PressureConfig(escalation_threshold=0.7, release_threshold=0.9),
                     verifier=ConsentVerifier(key, algorithm="HS256", audience="tools"), audit=AuditChain("audit.jsonl"))
token = issuer.issue("support-bot", ["tool.search", "tool.create_ticket"], execution_id="support-bot-prod").token
gate = ToolGate(gov, "support-bot", token)          # token may also be a callable that returns a fresh token
```

Scopes are `tool.<name>` with a one-to-one encoding (AG-D10): letters, digits and `_` stay, `-` becomes `--`, any other
character becomes `-x<hex>-` (`files.read` -> `tool.files-x2e-read`; MCP tools are `tool.<server>__<tool>`). Use
`tool_scope(name)` to write the scopes in a token.
Add domain checks with `gov.checks.append(fn)`; a check returns `CheckResult(deny=..., reason=..., risk=..., escalate=...)`.

## MCP (any MCP client: Claude Desktop, IDEs, agent SDKs)

```python
from mcp import ClientSession
from iaiso_integrations.agents.mcp_gateway import build_gateway
server = build_gateway({"files": files_session, "crm": crm_session}, gate)   # tools appear as files__read, crm__update ...
# serve `server` over stdio or streamable HTTP; give the agent ONLY the gateway, never the upstream servers
```

## LangGraph / LangChain

```python
from iaiso_integrations.agents.langgraph import governed_tool_node, govern_tools
graph.add_node("tools", governed_tool_node([search, create_ticket], gate))
llm = llm.bind_tools(govern_tools([search, create_ticket], gate))
```

## CrewAI

```python
from iaiso_integrations.agents.crewai import govern_crewai_tool
agent = Agent(role="...", tools=[govern_crewai_tool(t, gate) for t in tools])
```

CrewAI pins `openai<3`, which conflicts with the OpenAI Agents SDK; install it in its own environment.

## AutoGen (autogen-agentchat) and AG2

```python
from iaiso_integrations.agents.autogen import govern_autogen_tool, ag2_tool
assistant = AssistantAgent("a", model_client=..., tools=[govern_autogen_tool(FunctionTool(fn, description=...), gate)])
t = ag2_tool(search, gate)            # an ag2 FunctionTool built from the governed function
```

## OpenAI Agents SDK

```python
from agents import Agent, function_tool
from iaiso_integrations.agents.openai_agents import govern_function_tool
agent = Agent(name="a", tools=[govern_function_tool(function_tool(search), gate)])
```

## Claude Agent SDK

```python
from claude_agent_sdk import ClaudeAgentOptions
from iaiso_integrations.agents.claude_agent_sdk import iaiso_hooks
options = ClaudeAgentOptions(hooks=iaiso_hooks(gate))   # escalate -> 'ask': handed to the host's permission flow
```

- **Allow defers to your host (AG-D02).** On IAIso ALLOW the hook returns no decision, so `allowed_tools`, the
  permission mode and `can_use_tool` still apply; a PreToolUse `allow` would skip them. Pass `allow_as="allow"` only
  if IAIso is meant to be the sole authority.
- **Escalate is the host's decision (AG-D07).** "ask" goes to Claude's permission prompt or your `can_use_tool`
  callback, and `allowed_tools` / `bypassPermissions` skip it. No IAIso single-use, digest-bound approval is requested
  or spent on this adapter; the PostToolUse record says `released_by: host-permission-flow`. If your host
  auto-allows, pass `escalate_as="deny"`.
- **Fails closed (AG-D06).** The PreToolUse matcher has `on_failure="block"` and the hook denies on any internal error,
  so a malformed `iaiso_approval` or a timeout blocks the call instead of counting as no decision.
- The PostToolUse record carries the action digest and IAIso's decision (AG-D04).

## SmartTasks family

```python
from iaiso_integrations.agents.smarttasks import smartgate_check, smartgate_kill, fabric_pressure, smartagency_check
gov.checks.append(smartgate_check(sf_smartgate.Gate(policy)))   # SmartGate block -> deny, prompt -> escalate
smartgate_kill(sg, gov, "support-bot")                           # mirror an IAIso lock as a SmartGate kill
fleet = fabric_pressure({"node-a": gov_a, "node-b": gov_b})      # SmartFabric FleetPressure
gov.checks.append(smartagency_check(monitor))                    # SmartAgency contract decides
```

## Tested with

The conformance suite (`tests/test_agents.py`, `tests_crewai/`) runs the same scenario against mcp 1.30.0,
langgraph 1.2.25, autogen-agentchat 0.7.5, ag2 1.4.1, openai-agents 0.26.2, claude-agent-sdk 0.2.190, crewai
1.15.50, sf-smartgate 0.1.0 and sf-smartfabric 0.5.1 (pinned list: `pow/hw/00_env/*.freeze.txt` in the proof of work).
No live LLM was called: tools were invoked the way each framework invokes them (MCP client session, a compiled
LangGraph graph, `run_json`, `on_invoke_tool`, the hook callable). The SmartAgency check is written against
`Monitor.check` and has no test with a real contract yet.
