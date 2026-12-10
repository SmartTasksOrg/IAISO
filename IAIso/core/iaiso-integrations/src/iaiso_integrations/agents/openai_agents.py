"""OpenAI Agents SDK: replace a FunctionTool's on_invoke_tool so the call goes through the ToolGate first."""
from __future__ import annotations

import dataclasses
import json
from typing import Any

from .gate import APPROVAL_ARG, APPROVAL_DESC, ToolGate


def govern_function_tool(tool: Any, gate: ToolGate):
    inner = tool.on_invoke_tool
    gate.scope_for(tool.name)

    async def on_invoke(ctx: Any, input_json: str) -> Any:
        try:
            args = json.loads(input_json or "{}")
        except json.JSONDecodeError:
            args = {"_raw": input_json}
        clean = json.dumps({k: v for k, v in args.items() if k != APPROVAL_ARG}) if isinstance(args, dict) else input_json
        if isinstance(args, dict) and args.get(APPROVAL_ARG) is None:
            args.pop(APPROVAL_ARG, None)
        return await gate.acall(tool.name, args if isinstance(args, dict) else {"_raw": args}, lambda: inner(ctx, clean))

    schema = json.loads(json.dumps(tool.params_json_schema or {"type": "object", "properties": {}}))
    schema.setdefault("properties", {})[APPROVAL_ARG] = {"type": ["string", "null"], "description": APPROVAL_DESC}
    if tool.strict_json_schema:              # strict mode: every property is required; the model sends null
        schema["required"] = sorted(set(schema.get("required", [])) | {APPROVAL_ARG})
    return dataclasses.replace(tool, on_invoke_tool=on_invoke, params_json_schema=schema,
                               description=f"[governed by IAIso] {tool.description}")
