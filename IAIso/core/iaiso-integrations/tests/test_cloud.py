"""In-session composer build (not a governed battle): governed cloud control-plane calls. No cloud SDK is imported; the
SDK call is a fake fn. The governor is the real one."""
import pytest

from iaiso_integrations.cloud import Category, CloudGate, classify, cloud_criticality_check, cloud_scope
from iaiso_integrations.core.actions import Action, Decision


def test_classify_across_providers():
    assert classify("aws", "ec2", "TerminateInstances") == Category.DESTRUCTIVE
    assert classify("aws", "ec2", "RunInstances") == Category.COSTLY
    assert classify("aws", "s3", "ListBuckets") == Category.READ
    assert classify("aws", "iam", "PutRolePolicy") == Category.IAM
    assert classify("aws", "cloudformation", "UpdateStack") == Category.WRITE
    assert classify("gcp", "compute", "compute.instances.delete") == Category.DESTRUCTIVE
    assert classify("gcp", "compute", "compute.instances.insert") == Category.COSTLY
    assert classify("gcp", "resourcemanager", "resourcemanager.projects.setIamPolicy") == Category.IAM
    assert classify("azure", "compute", "Microsoft.Compute/virtualMachines/delete") == Category.DESTRUCTIVE
    assert classify("azure", "compute", "Microsoft.Compute/virtualMachines/read") == Category.READ
    assert classify("azure", "authorization", "Microsoft.Authorization/roleAssignments/write") == Category.IAM


def test_criticality_check_escalates_and_ignores_other_actions():
    chk = cloud_criticality_check()
    def cr(cat):
        a = Action("cloud.call", "t", "cloud.x", "a1", {"category": cat, "provider": "aws", "service": "ec2", "operation": "X"})
        return chk(a)
    assert cr("destructive").escalate and cr("iam").escalate
    assert cr("costly").risk > 0 and not cr("costly").escalate
    assert cr("read").risk == 0 and not cr("read").escalate
    # a non-cloud action is untouched
    assert chk(Action("tool", "t", "tool.t", "a1")).escalate is False


def test_gate_runs_read_calls_and_blocks_destructive(make_gov):
    gov = make_gov(verifier=False)
    gov.checks.append(cloud_criticality_check())
    ran = []
    gate = CloudGate(gov, "a1")
    assert gate.call("aws", "s3", "ListBuckets", None, lambda: ran.append("read") or ["b1"]) == ["b1"]
    msg = gate.call("aws", "ec2", "TerminateInstances", {"InstanceId": "i-1"}, lambda: ran.append("boom"))
    assert "refused this cloud call (escalate)" in msg and "approve" in msg
    assert ran == ["read"]                              # the destructive call never ran


def test_destructive_escalates_on_a_fresh_governor(make_gov):
    gov = make_gov(verifier=False)
    gov.checks.append(cloud_criticality_check())
    assert CloudGate(gov, "a1").evaluate("gcp", "compute", "compute.instances.delete").decision == Decision.ESCALATE


def test_scope_is_per_operation():
    s1 = cloud_scope("gcp", "compute", "compute.instances.delete")
    s2 = cloud_scope("gcp", "compute", "compute.instances.insert")
    assert s1 != s2 and s1.startswith("cloud.gcp.compute.")
