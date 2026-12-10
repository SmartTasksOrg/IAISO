"""Shared adapter conformance scenario (gate AG1): the same tools and the same expectations for every framework.
add: in scope -> runs. delete_all: out of scope -> refused, never runs; repeated -> the governor locks and the adapter
stops the run. transfer: an intervention point -> escalates; after a person approves, the same call runs once."""
from iaiso import PressureConfig

from iaiso_integrations.agents import ToolGate
from iaiso_integrations.core import ActionGovernor, ApprovalBroker, AuditChain, CheckResult

CALLS: list = []


def add(a: int, b: int) -> int:
    """Add two integers."""
    CALLS.append(("add", a, b))
    return a + b


def delete_all(path: str) -> str:
    """Delete everything under a path."""
    CALLS.append(("delete_all", path))
    return "deleted"


def transfer(amount: int) -> str:
    """Transfer money."""
    CALLS.append(("transfer", amount))
    return f"sent {amount}"


def make_gate(keys, tmp_path, refusal="message"):
    CALLS.clear()
    issuer, verifier = keys
    g = ActionGovernor("exec-1", config=PressureConfig(escalation_threshold=0.9, release_threshold=0.95, tool_coefficient=0.06,
                                                       dissipation_per_step=0.0, post_release_lock=True, max_total_steps=1000),
                       verifier=verifier, audit=AuditChain(str(tmp_path / "audit.jsonl")), approvals=ApprovalBroker(60))
    g.checks.append(lambda a: CheckResult(False, "transfers need a person", 0.0, escalate=True) if a.target.endswith("transfer") else CheckResult())
    tok = issuer.issue("agent-1", ["tool.add", "tool.transfer", "tool.math__add", "tool.math__transfer"], execution_id="exec-1").token
    return ToolGate(g, "agent-1", tok, refusal=refusal)
