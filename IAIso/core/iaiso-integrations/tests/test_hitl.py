"""In-session composer build (not a governed battle): HITL approval transport over Slack/Teams/email. No SDK is used;
outbound is a fake send that captures the payload, inbound is a decoded callback applied to the real ApprovalBroker."""
import pytest

from iaiso_integrations.hitl import ApprovalNotifier, HitlError, decode_decision, render_request
from iaiso_integrations.core.approvals import ApprovalBroker, ApprovalError


def _req(broker, agent="agent-1"):
    return broker.request("digest-abc", agent, {"kind": "cloud.call", "target": "aws:ec2:TerminateInstances",
                                                "reason": "destructive", "risk": 1.0})


def test_render_carries_the_approval_id_on_every_channel():
    b = ApprovalBroker()
    r = _req(b)
    slack = render_request(r, channel="slack")
    assert slack["blocks"][1]["elements"][0]["value"] == r.id and r.id in slack["text"]
    teams = render_request(r, channel="teams")
    assert teams["attachments"][0]["content"]["actions"][0]["data"]["iaiso"] == r.id
    email = render_request(r, channel="email")
    assert r.id in email["subject"] and r.id in email["body"]
    with pytest.raises(HitlError):
        render_request(r, channel="irc")


def test_notify_sends_payload():
    b = ApprovalBroker()
    sent = []
    n = ApprovalNotifier(b, sent.append, channel="slack")
    r = _req(b)
    n.notify(r)
    assert sent and sent[0]["blocks"][0]["text"]["text"].startswith("*IAIso approval needed")


def test_apply_approve_and_reject_through_the_broker():
    b = ApprovalBroker()
    n = ApprovalNotifier(b, lambda p: None, channel="slack")
    r = _req(b)
    assert "approved" in n.apply({"actions": [{"action_id": "iaiso_approve", "value": r.id}], "user": {"username": "alice"}})
    assert b.get(r.id).approved_by == "alice"
    r2 = _req(b)
    n.apply({"actions": [{"action_id": "iaiso_reject", "value": r2.id}], "user": {"username": "bob"}})
    assert b.get(r2.id).rejected_by == "bob"


def test_agent_cannot_approve_its_own_action():
    b = ApprovalBroker()
    n = ApprovalNotifier(b, lambda p: None, channel="slack")
    r = _req(b, agent="agent-1")
    with pytest.raises(ApprovalError, match="cannot approve its own"):
        n.apply({"actions": [{"action_id": "iaiso_approve", "value": r.id}], "user": {"username": "agent-1"}})


def test_approver_allowlist():
    b = ApprovalBroker()
    n = ApprovalNotifier(b, lambda p: None, channel="slack", approver_allow={"alice"})
    r = _req(b)
    with pytest.raises(HitlError, match="not allowed"):
        n.apply({"actions": [{"action_id": "iaiso_approve", "value": r.id}], "user": {"username": "mallory"}})


def test_decode_email_and_teams_and_malformed():
    rid = "tok123"
    assert decode_decision("email", {"from": "carol@corp", "body": f"please APPROVE {rid} thanks"}) == (rid, "approve", "carol@corp")
    assert decode_decision("teams", {"data": {"iaiso": rid, "decision": "reject"}, "from": {"name": "dan"}}) == (rid, "reject", "dan")
    with pytest.raises(HitlError):
        decode_decision("slack", {"actions": []})
    with pytest.raises(HitlError):
        decode_decision("email", {"from": "x", "body": "no decision here"})
