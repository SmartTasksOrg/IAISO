"""Human-in-the-loop approval transport - Slack, Microsoft Teams, email (in-session composer build, not a governed
battle).

When the governor escalates an action it creates an ApprovalRequest (core/approvals.py) with an id bound to the exact
action's digest. This module carries that request **out** to a channel where a person can see it, and carries their
decision **back** to the ApprovalBroker. It owns no policy: the broker still enforces single-use, expiry, digest
binding and the rule that an agent may never approve its own action.

No SDK is imported: the outbound side takes a `send(payload)` callable (a Slack/Teams webhook POST, an SMTP send) and
`render_request` builds a channel-appropriate payload; the inbound side takes the channel's callback fields and
`decode_decision` maps them to (approval_id, action, approver). Adapt the exact Slack Block Kit / Teams Adaptive Card /
email shapes to your workspace - the fields used here (an approval id carried as a button value / a token in the
subject, and the human's identity) are what matter."""
from __future__ import annotations

from typing import Any, Callable

from ..core.approvals import ApprovalBroker, ApprovalError, ApprovalRequest

CHANNELS = ("slack", "teams", "email")


class HitlError(ValueError):
    pass


def _summary_lines(req: ApprovalRequest) -> list[str]:
    s = req.summary or {}
    want = [("action", s.get("kind") or s.get("action")), ("target", s.get("target")),
            ("agent", req.agent_id), ("reason", s.get("reason")), ("risk", s.get("risk"))]
    return [f"{k}: {v}" for k, v in want if v not in (None, "")]


def render_request(req: ApprovalRequest, *, channel: str, approve_hint: str | None = None) -> dict:
    """A channel-appropriate notification payload for one approval request. The approval id travels so the person's
    reply can be matched back to it; no action runs from this message - it only asks a person to decide."""
    if channel not in CHANNELS:
        raise HitlError(f"unknown channel {channel!r}; one of {CHANNELS}")
    title = f"IAIso approval needed ({req.id})"
    lines = _summary_lines(req)
    body = "\n".join(lines)
    if channel == "slack":
        return {"text": f"{title}\n{body}",
                "blocks": [
                    {"type": "section", "text": {"type": "mrkdwn", "text": f"*{title}*\n{body}"}},
                    {"type": "actions", "block_id": f"iaiso:{req.id}", "elements": [
                        {"type": "button", "action_id": "iaiso_approve", "style": "primary",
                         "text": {"type": "plain_text", "text": "Approve"}, "value": req.id},
                        {"type": "button", "action_id": "iaiso_reject", "style": "danger",
                         "text": {"type": "plain_text", "text": "Reject"}, "value": req.id}]}]}
    if channel == "teams":
        return {"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive",
                "content": {"type": "AdaptiveCard", "version": "1.4",
                            "body": [{"type": "TextBlock", "weight": "Bolder", "text": title},
                                     {"type": "TextBlock", "wrap": True, "text": body}],
                            "actions": [{"type": "Action.Submit", "title": "Approve", "data": {"iaiso": req.id, "decision": "approve"}},
                                        {"type": "Action.Submit", "title": "Reject", "data": {"iaiso": req.id, "decision": "reject"}}]}}]}
    # email: a token the reply must quote
    hint = approve_hint or f'Reply "APPROVE {req.id}" or "REJECT {req.id}" from your work account.'
    return {"subject": title, "body": f"{body}\n\n{hint}"}


class ApprovalNotifier:
    """Sends approval requests to a channel and applies decisions coming back. `send` is the channel's outbound
    callable. `approver_allow`, when given, is the set of identities permitted to decide (on top of the broker's rule
    that the agent itself never can)."""

    def __init__(self, broker: ApprovalBroker, send: Callable[[dict], Any], *, channel: str,
                 approver_allow: set[str] | None = None):
        if channel not in CHANNELS:
            raise HitlError(f"unknown channel {channel!r}; one of {CHANNELS}")
        self.broker, self.send, self.channel = broker, send, channel
        self.approver_allow = set(approver_allow) if approver_allow is not None else None

    def notify(self, req: ApprovalRequest, *, approve_hint: str | None = None) -> Any:
        return self.send(render_request(req, channel=self.channel, approve_hint=approve_hint))

    def notify_id(self, approval_id: str, **kw) -> Any:
        req = self.broker.get(approval_id)
        if req is None:
            raise HitlError(f"no approval request {approval_id!r}")
        return self.notify(req, **kw)

    def decode_decision(self, payload: dict) -> tuple[str, str, str]:
        """(approval_id, action, approver) from a channel callback, action is 'approve' or 'reject'. Raises HitlError
        on a shape it does not recognise rather than guessing a decision."""
        return decode_decision(self.channel, payload)

    def apply(self, payload: dict) -> str:
        """Decode a callback and apply it to the broker. Returns a short status string; never raises on a normal
        reject - only on a malformed payload or a broker refusal (expired, unknown, agent self-approval)."""
        approval_id, action, approver = self.decode_decision(payload)
        if self.approver_allow is not None and approver not in self.approver_allow:
            raise HitlError(f"{approver!r} is not allowed to decide IAIso approvals")
        if action == "approve":
            self.broker.approve(approval_id, approver)
            return f"approved {approval_id} by {approver}"
        if action == "reject":
            self.broker.reject(approval_id, approver)
            return f"rejected {approval_id} by {approver}"
        raise HitlError(f"unknown decision {action!r}")


def decode_decision(channel: str, payload: dict) -> tuple[str, str, str]:
    if channel == "slack":
        actions = payload.get("actions") or []
        if not actions:
            raise HitlError("slack payload has no actions")
        act = actions[0]
        approval_id = act.get("value")
        action = {"iaiso_approve": "approve", "iaiso_reject": "reject"}.get(act.get("action_id", ""))
        approver = ((payload.get("user") or {}).get("username")
                    or (payload.get("user") or {}).get("id"))
    elif channel == "teams":
        data = payload.get("data") or payload.get("value") or {}
        approval_id = data.get("iaiso")
        action = data.get("decision")
        approver = ((payload.get("from") or {}).get("name")
                    or (payload.get("from") or {}).get("id"))
    elif channel == "email":
        text = (payload.get("body") or payload.get("text") or "").strip()
        approver = payload.get("from") or payload.get("sender") or ""
        approval_id = action = None
        for word in ("APPROVE", "REJECT"):
            idx = text.upper().find(word)
            if idx != -1:
                rest = text[idx + len(word):].strip().split()
                if rest:
                    approval_id, action = rest[0], word.lower()
                    break
    else:
        raise HitlError(f"unknown channel {channel!r}; one of {CHANNELS}")
    if not approval_id or action not in ("approve", "reject") or not approver:
        raise HitlError("callback is missing the approval id, the decision or the approver's identity")
    return str(approval_id), action, str(approver)


__all__ = ["CHANNELS", "HitlError", "render_request", "decode_decision", "ApprovalNotifier",
           "ApprovalBroker", "ApprovalError"]
