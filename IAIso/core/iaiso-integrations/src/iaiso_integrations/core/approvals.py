"""Human approvals: single-use, expiring, bound to the digest of the exact action (B2-R04: no replay)."""
from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Callable


class ApprovalError(Exception):
    pass


@dataclass
class ApprovalRequest:
    id: str
    digest: str
    agent_id: str
    summary: dict
    created: float
    expires: float
    approved_by: str | None = None
    rejected_by: str | None = None
    consumed: bool = False


class ApprovalBroker:
    def __init__(self, ttl_seconds: float = 300.0, clock: Callable[[], float] = time.time):
        self.ttl, self.clock = ttl_seconds, clock
        self._reqs: dict[str, ApprovalRequest] = {}
        self._lock = threading.Lock()

    def request(self, digest: str, agent_id: str, summary: dict) -> ApprovalRequest:
        now = self.clock()
        r = ApprovalRequest(secrets.token_urlsafe(18), digest, agent_id, summary, now, now + self.ttl)
        with self._lock:
            self._reqs[r.id] = r
        return r

    def pending(self) -> list[ApprovalRequest]:
        now = self.clock()
        with self._lock:
            return [r for r in self._reqs.values() if not r.approved_by and not r.rejected_by and r.expires > now]

    def get(self, rid: str) -> ApprovalRequest | None:
        return self._reqs.get(rid)

    def approve(self, rid: str, approver: str) -> str:
        with self._lock:
            r = self._reqs.get(rid)
            if r is None:
                raise ApprovalError("unknown approval request")
            if not approver or approver == r.agent_id:
                raise ApprovalError("an agent cannot approve its own action; the approver must be a person or "
                                    "an identity other than the agent")
            if r.rejected_by or r.consumed:
                raise ApprovalError("request already decided")
            if r.approved_by:          # OT-D11: a second approver cannot overwrite the first one's name
                raise ApprovalError(f"request already approved by {r.approved_by}")
            if self.clock() >= r.expires:
                raise ApprovalError("request expired")
            r.approved_by = approver
            return r.id

    def reject(self, rid: str, approver: str) -> None:
        with self._lock:
            r = self._reqs.get(rid)
            if r is None:
                raise ApprovalError("unknown approval request")
            if not approver or not isinstance(approver, str):     # OT-D13: an empty rejector was ignored silently
                raise ApprovalError("a rejection needs the rejecting person's identity")
            if approver == r.agent_id:                            # OT-D13: the agent cannot veto a person's decision
                raise ApprovalError("the agent cannot reject its own request")
            if r.consumed:
                raise ApprovalError("approval already used; it cannot be revoked")
            r.rejected_by = approver   # OT-D11: rejecting after approval revokes the approval

    def peek(self, rid: str, digest: str) -> ApprovalRequest:
        """Validate without using it (OT-D03: an approval is spent only if the action then passes every check)."""
        with self._lock:
            return self._check(rid, digest)

    def consume(self, rid: str, digest: str) -> ApprovalRequest:
        """Valid once, before expiry, only for the action it was issued for."""
        with self._lock:
            r = self._check(rid, digest)
            r.consumed = True
            return r

    def _check(self, rid: str, digest: str) -> ApprovalRequest:
            if not isinstance(rid, str):   # AG-D06: a list or dict from the model raised TypeError (hook failed open)
                raise ApprovalError("approval id must be a string")
            r = self._reqs.get(rid)
            if r is None:
                raise ApprovalError("unknown approval")
            if r.consumed:
                raise ApprovalError("approval already used")
            if r.rejected_by:
                raise ApprovalError(f"approval revoked by {r.rejected_by}")
            if not r.approved_by:
                raise ApprovalError("not approved")
            if self.clock() >= r.expires:
                raise ApprovalError("approval expired")
            if not secrets.compare_digest(r.digest, digest):
                raise ApprovalError("approval was issued for a different action")
            return r
