# Human-in-the-loop approval transport

`iaiso_integrations.hitl` carries an escalated action's approval request **out** to Slack, Microsoft Teams or email, and
the person's decision **back** to the `ApprovalBroker`. It owns no policy - the broker still enforces single-use,
expiry, digest binding and that an agent never approves its own action.

```python
from iaiso_integrations.hitl import ApprovalNotifier
notifier = ApprovalNotifier(governor.approvals, slack_webhook_post, channel="slack",
                            approver_allow={"alice", "bob"})
# on escalation: tell the channel
notifier.notify_id(verdict.approval_id)
# on the channel's callback (Slack interactive payload, Teams Action.Submit, inbound email):
notifier.apply(callback_payload)      # -> calls broker.approve / reject
```

- **Outbound** is an injected `send(payload)` (a webhook POST, an SMTP send). `render_request` builds a Slack Block Kit
  message, a Teams Adaptive Card or an email with an approval token - each carrying the approval id so the reply matches
  back. No SDK is imported.
- **Inbound** `decode_decision(channel, payload)` returns `(approval_id, action, approver)`; it raises rather than guess
  a decision from a shape it does not recognise. `apply` then calls the broker and enforces `approver_allow` on top of
  the broker's agent-self-approval rule.

Adapt the exact Block Kit / Adaptive Card / email shapes to your workspace; the fields that matter are the approval id
(button value / `data.iaiso` / a token in the reply) and the human's identity.
