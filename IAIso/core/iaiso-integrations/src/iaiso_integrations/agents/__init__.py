"""Agent framework adapters. One ToolGate (this module) decides every tool call; the adapters only translate it into
each framework's idiom, so allow / escalate / deny / locked mean the same thing in MCP, LangGraph, CrewAI, AutoGen,
AG2, the OpenAI Agents SDK, the Claude Agent SDK and the SmartTasks family. Framework packages are optional extras
and imported only by their adapter module."""
from .gate import ToolGate, tool_scope

__all__ = ["ToolGate", "tool_scope"]
