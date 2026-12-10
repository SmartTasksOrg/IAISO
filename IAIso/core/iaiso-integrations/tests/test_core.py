import json

import pytest
from iaiso import PressureConfig

from iaiso_integrations.core import (Action, ActionDenied, ActionEscalated, ActionGovernor, ActionLocked,
                                     ApprovalBroker, ApprovalError, AuditChain, CheckResult, Decision, SignalWatch,
                                     compose_profiles, load_profile, verify_chain)
from iaiso_integrations.core.actions import scope_segment
from iaiso_integrations.core.profiles import Profile
from conftest import FakeClock


def act(agent="agent-1", scope="tool.search", args=None, kind="tool", target="search"):
    return Action(kind, target, scope, agent, args or {"q": "x"})


def test_digest_binds_every_field():
    a = act()
    assert a.digest() == act().digest()
    assert a.digest() != act(args={"q": "y"}).digest()
    assert a.digest() != act(agent="agent-2").digest()
    assert a.digest() != act(scope="tool.other").digest()


def test_scope_segment_refuses_aliasing_names():
    for bad in ("a.b", "a/b", "a b", "", "x" * 65, "pump;drop"):
        with pytest.raises(ValueError):
            scope_segment(bad)
    assert scope_segment("Pump_3-A") == "Pump_3-A"


def test_consent_subject_and_scope(make_gov, keys):
    g = make_gov(tool_coefficient=0.01)
    issuer = keys[0]
    tok = issuer.issue("agent-1", ["tool.search"], execution_id="exec-1").token
    assert g.evaluate(act(), token=tok).decision == Decision.ALLOW
    assert "required" in g.evaluate(act()).reason
    other = issuer.issue("agent-2", ["tool.search"], execution_id="exec-1").token
    assert "different subject" in g.evaluate(act(), token=other).reason
    assert "does not grant" in g.evaluate(act(scope="tool.delete"), token=tok).reason
    wrong_exec = issuer.issue("agent-1", ["tool.search"], execution_id="exec-OTHER").token
    assert g.evaluate(act(), token=wrong_exec).decision == Decision.DENY
    assert g.evaluate(act(), token=tok + "x").decision == Decision.DENY


def test_dotted_scope_grants_children(make_gov, keys):
    g = make_gov()
    tok = keys[0].issue("agent-1", ["ot.write.site1"], execution_id="exec-1").token
    assert g.evaluate(act(scope="ot.write.site1.Pump"), token=tok).decision == Decision.ALLOW
    assert g.evaluate(act(scope="ot.write.site10.Pump"), token=tok).decision == Decision.DENY


def test_denied_attempts_escalate_then_release(make_gov):
    g = make_gov(verifier=False)
    g.checks.append(lambda a: CheckResult(True, "no", 0.0))
    seen = [g.evaluate(act()).decision for _ in range(12)]
    assert seen[0] == Decision.DENY
    assert Decision.LOCKED in seen, seen                 # probing is not free: pressure climbs to release
    assert g.evaluate(act()).decision == Decision.LOCKED  # and stays locked
    g.reset("operator-jane")
    assert g.lifecycle in ("init", "running")


def test_escalation_requires_exact_single_use_approval(make_gov):
    g = make_gov(verifier=False, release_threshold=0.99, tool_coefficient=0.05)
    d = Decision.ALLOW
    while d == Decision.ALLOW:
        v = g.evaluate(act())
        d = v.decision
    assert d == Decision.ESCALATE and v.approval_id
    with pytest.raises(ApprovalError):
        g.approvals.approve(v.approval_id, "agent-1")       # no self-approval
    g.approvals.approve(v.approval_id, "operator-jane")
    assert g.evaluate(act(args={"q": "other"}), approval=v.approval_id).decision != Decision.ALLOW
    assert g.evaluate(act(), approval=v.approval_id).decision == Decision.ALLOW  # the wrong-action attempt did not consume it


def test_approval_cannot_be_replayed_or_used_late():
    clk = FakeClock()
    b = ApprovalBroker(ttl_seconds=10, clock=clk)
    r = b.request("d1", "agent-1", {})
    b.approve(r.id, "op")
    b.consume(r.id, "d1")
    with pytest.raises(ApprovalError, match="already used"):
        b.consume(r.id, "d1")
    r2 = b.request("d2", "agent-1", {})
    b.approve(r2.id, "op")
    clk.advance(11)
    with pytest.raises(ApprovalError, match="expired"):
        b.consume(r2.id, "d2")
    r3 = b.request("d3", "agent-1", {})
    with pytest.raises(ApprovalError, match="not approved"):
        b.consume(r3.id, "d3")


def test_approved_action_allowed_once(make_gov):
    g = make_gov(verifier=False, release_threshold=0.95)
    v = g.evaluate(act())
    while v.decision == Decision.ALLOW:
        v = g.evaluate(act())
    g.approvals.approve(v.approval_id, "operator-jane")
    assert g.evaluate(act(), approval=v.approval_id).decision == Decision.ALLOW
    assert g.evaluate(act(), approval=v.approval_id).decision != Decision.ALLOW


def test_broken_check_fails_closed(make_gov):
    g = make_gov(verifier=False)

    def boom(a):
        raise RuntimeError("bug")
    g.checks.append(boom)
    v = g.evaluate(act())
    assert v.decision == Decision.DENY and "raised RuntimeError" in v.reason


def test_stale_signal_locks(make_gov):
    clk = FakeClock()
    g = make_gov(verifier=False)
    g.signals = SignalWatch(5.0, clk).watch("plant/level")
    assert g.evaluate(act()).decision == Decision.LOCKED          # never seen
    g.signals.touch("plant/level")
    assert g.evaluate(act()).decision == Decision.ALLOW
    clk.advance(6)
    assert "stale" in g.evaluate(act()).reason


def test_run_and_arun_raise_typed_errors(make_gov):
    g = make_gov(verifier=False)
    assert g.run(act(), lambda: 41 + 1) == 42
    g.checks.append(lambda a: CheckResult(True, "nope"))
    with pytest.raises(ActionDenied):
        g.run(act(), lambda: 1)

    import asyncio

    async def f():
        return "x"
    g2 = make_gov("exec-2", verifier=False)
    assert asyncio.run(g2.arun(act(), f)) == "x"


def test_audit_chain_verifies_and_detects_tampering(make_gov, tmp_path):
    g = make_gov(verifier=False)
    g.run(act(), lambda: "ok")
    path = g.audit.path
    ok, n, _ = verify_chain(path)
    assert ok and n >= 3
    kinds = [json.loads(l)["kind"] for l in open(path)]
    assert {"action.requested", "action.decided", "action.executed"} <= set(kinds)
    subjects = {json.loads(l)["subject"] for l in open(path)}
    assert "agent-1" in subjects                                   # the AI has its own identity in the log
    lines = open(path).read().splitlines()
    lines[1] = lines[1].replace('"agent-1"', '"agent-X"')
    bad = tmp_path / "bad.jsonl"
    bad.write_text("\n".join(lines) + "\n")
    assert verify_chain(str(bad))[0] is False
    with pytest.raises(ValueError, match="broken audit chain"):
        AuditChain(str(bad))
    c2 = AuditChain(path)                                          # resumes a good chain
    c2.append("x", "y", {})
    assert verify_chain(path)[0]


def test_profiles_only_tighten_and_bundled_profiles_load():
    a = Profile("a", {"escalation_threshold": 0.7, "release_threshold": 0.9, "tool_coefficient": 0.05, "max_total_steps": 100})
    b = Profile("b", {"escalation_threshold": 0.8, "release_threshold": 0.85, "tool_coefficient": 0.02, "max_total_steps": 0})
    c = compose_profiles(a, b)
    assert c.pressure == {"escalation_threshold": 0.7, "release_threshold": 0.85, "tool_coefficient": 0.05, "max_total_steps": 100}
    for pid in ("ot/cisa-ai-ot-2025", "ot/iec-62443-sl2", "ot/nerc-cip", "ot/eu-ai-act-annex3-critical-infra"):
        p = load_profile(pid)
        assert p.status == "draft" and p.evidence and isinstance(p.pressure_config(), PressureConfig)
    allp = compose_profiles(*[load_profile(f"ot/{x}") for x in ("cisa-ai-ot-2025", "iec-62443-sl2", "nerc-cip", "eu-ai-act-annex3-critical-infra")])
    assert allp.pressure["escalation_threshold"] == 0.6 and allp.pressure["release_threshold"] == 0.85
    with pytest.raises(ValueError):
        compose_profiles(Profile("x", {"escalation_threshold": 0.9}), Profile("y", {"release_threshold": 0.5}))
