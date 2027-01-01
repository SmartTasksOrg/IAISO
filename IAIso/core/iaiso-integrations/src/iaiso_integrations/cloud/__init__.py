"""Governed cloud control-plane calls - AWS, Azure, GCP (in-session composer build, not a governed battle).

An agent calling a cloud API can create, delete or re-permission real infrastructure and spend money, so each call is a
governed action. `classify(provider, service, operation)` sorts the operation into one of:
    read         Get/List/Describe and the like - no change
    write        other mutations that are neither costly nor destructive
    costly       spins up billable compute (RunInstances, create cluster/DB, ...)
    destructive  deletes or terminates
    iam          changes identity or permissions
`cloud_criticality_check` turns destructive and iam calls into escalations (a person must approve) and costly calls into
pressure (risk). The SDK call is injected as `fn()`; this module imports no cloud SDK (boto3, azure-*, google-cloud-*).

The classifier is heuristic and provider-aware (AWS PascalCase verbs, GCP `service.collection.method`, Azure
`Provider/.../action`). Tune `DESTRUCTIVE`, `READ`, `COSTLY_VERBS`, the compute-service set and the IAM pattern for your
estate; `classify` is the one function to confirm against the operations you actually let agents call."""
from __future__ import annotations

import re
from enum import Enum
from typing import Any, Callable

from ..agents.gate import tool_scope
from ..core import Action, ActionDenied, ActionEscalated, ActionGovernor, ActionLocked, CheckResult, Decision, Verdict
from ..core.actions import scope_segment

PROVIDERS = ("aws", "azure", "gcp")


class Category(str, Enum):
    READ = "read"
    WRITE = "write"
    COSTLY = "costly"
    DESTRUCTIVE = "destructive"
    IAM = "iam"


DESTRUCTIVE = {"delete", "terminate", "destroy", "remove", "purge", "deregister", "revoke", "drop", "disable"}
READ = {"get", "list", "describe", "read", "head", "search", "lookup", "query", "watch", "batchget"}
COSTLY_VERBS = {"run", "create", "insert", "start", "provision", "launch", "requestspotinstances"}
COMPUTE_SERVICES = {"ec2", "compute", "eks", "aks", "gke", "container", "rds", "sql", "emr", "sagemaker", "redshift",
                    "dataproc", "bigquery", "elasticache", "dynamodb", "kinesis", "batch", "lambda", "fargate", "vm",
                    "virtualmachines", "containerservice"}
_IAM_PAT = re.compile(r"iampolicy|roleassignment|rolepolicy|userpolicy|grouppolicy|accesskey|setiam|addusertogroup"
                      r"|createrole|createpolicy|attachrole|putrole|createaccesskey|createloginprofile|assumerole", re.I)
_IAM_SERVICES = {"iam", "sts", "authorization", "iamcredentials", "accessmanagement"}


class CloudError(ValueError):
    pass


def _verb(provider: str, operation: str) -> str:
    if "/" in operation:                     # Azure: Microsoft.Compute/virtualMachines/delete
        return operation.rsplit("/", 1)[-1].lower()
    if provider == "gcp" and "." in operation:   # GCP: compute.instances.insert
        return operation.rsplit(".", 1)[-1].lower()
    m = re.match(r"[A-Z][a-z]+", operation)  # AWS: TerminateInstances -> terminate
    return (m.group(0) if m else operation).lower()


def classify(provider: str, service: str, operation: str) -> Category:
    if provider not in PROVIDERS:
        raise CloudError(f"unknown provider {provider!r}; one of {PROVIDERS}")
    svc = service.lower()
    verb = _verb(provider, operation)
    if svc in _IAM_SERVICES or _IAM_PAT.search(operation) or "roleassignments" in operation.lower():
        return Category.IAM
    if verb in DESTRUCTIVE:
        return Category.DESTRUCTIVE
    if verb in COSTLY_VERBS and (svc in COMPUTE_SERVICES or any(c in svc for c in ("cluster", "instance", "node"))):
        return Category.COSTLY
    if verb in READ:
        return Category.READ
    return Category.WRITE


def cloud_scope(provider: str, service: str, operation: str) -> str:
    if provider not in PROVIDERS:
        raise CloudError(f"unknown provider {provider!r}; one of {PROVIDERS}")
    return f"cloud.{scope_segment(provider)}.{scope_segment(service)}.{tool_scope(operation)[len('tool.'):]}"


def cloud_criticality_check(costly_risk: float = 0.85):
    """A governor check: destructive and iam cloud calls escalate (a person must approve); costly calls add pressure.
    It only fires for actions this module makes (kind 'cloud.call'), so it is safe to register globally."""

    def cloud_criticality(action: Action) -> CheckResult:
        if action.kind != "cloud.call":
            return CheckResult()
        cat = action.args.get("category")
        who = f"{action.args.get('provider')} {action.args.get('service')}:{action.args.get('operation')}"
        if cat in (Category.DESTRUCTIVE.value, Category.IAM.value):
            return CheckResult(False, f"{cat} cloud call ({who}) needs approval", 1.0, True)
        if cat == Category.COSTLY.value:
            return CheckResult(False, f"costly cloud call ({who})", max(0.0, min(1.0, costly_risk)))
        return CheckResult()
    return cloud_criticality


class CloudGate:
    """Governs cloud calls for one agent. Each call is classified and recorded with its category; register
    cloud_criticality_check() on the same governor so destructive/iam calls escalate and costly ones add pressure."""

    def __init__(self, governor: ActionGovernor, agent_id: str, token: str | Callable[[], str | None] | None = None,
                 *, refusal: str = "message", tokens_per_call: int = 0):
        if refusal not in ("message", "raise"):
            raise ValueError("refusal must be 'message' or 'raise'")
        self.governor, self.agent_id, self._token = governor, agent_id, token
        self.refusal, self.tokens_per_call = refusal, tokens_per_call

    def token(self) -> str | None:
        return self._token() if callable(self._token) else self._token

    def action(self, provider: str, service: str, operation: str, params: dict | None = None) -> Action:
        cat = classify(provider, service, operation)
        args = {"provider": provider, "service": service, "operation": operation, "category": cat.value}
        if params:
            args["params"] = {k: str(v)[:200] for k, v in dict(params).items()}
        return Action("cloud.call", f"{provider}:{service}:{operation}", cloud_scope(provider, service, operation),
                      self.agent_id, args, self.tokens_per_call)

    def evaluate(self, provider: str, service: str, operation: str, params: dict | None = None,
                 approval: str | None = None) -> Verdict:
        return self.governor.evaluate(self.action(provider, service, operation, params),
                                      token=self.token(), approval=approval)

    @staticmethod
    def refusal_text(v: Verdict) -> str:
        msg = f"IAIso refused this cloud call ({v.decision.value}): {v.reason}"
        if v.decision == Decision.ESCALATE and v.approval_id:
            msg += f". A person must approve request {v.approval_id}, then retry the call with that approval."
        return msg

    def refuse(self, v: Verdict) -> str:
        if v.decision == Decision.LOCKED:
            raise ActionLocked(v)
        if self.refusal == "raise":
            raise (ActionEscalated if v.decision == Decision.ESCALATE else ActionDenied)(v)
        return self.refusal_text(v)

    def call(self, provider: str, service: str, operation: str, params: dict | None, fn: Callable[[], Any],
             approval: str | None = None) -> Any:
        v = self.evaluate(provider, service, operation, params, approval)
        if v.decision != Decision.ALLOW:
            return self.refuse(v)
        try:
            res = fn()
        except Exception as e:
            self.governor.audit.append("action.failed", self.agent_id, {"digest": v.action_digest, "result": f"{type(e).__name__}: {e}"})
            raise
        self.governor.audit.append("action.executed", self.agent_id, {"digest": v.action_digest, "result": str(res)[:2000]})
        return res


__all__ = ["PROVIDERS", "Category", "CloudError", "classify", "cloud_scope", "cloud_criticality_check", "CloudGate"]
