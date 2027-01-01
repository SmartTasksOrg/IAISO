# Cloud control-plane calls

`iaiso_integrations.cloud` governs an agent calling an AWS, Azure or GCP control-plane API. Each call is classified and
recorded; destructive and IAM calls escalate (a person must approve), costly calls add pressure. No cloud SDK is
imported: the call is injected as `fn()`.

```python
from iaiso_integrations.cloud import CloudGate, cloud_criticality_check
governor.checks.append(cloud_criticality_check())        # register once
gate = CloudGate(governor, "agent-1", token=my_consent_token)
gate.call("aws", "ec2", "TerminateInstances", {"InstanceId": "i-1"}, lambda: ec2.terminate_instances(...))
#   -> escalates: returns a refusal message with an approval id; the SDK call never runs until approved
```

`classify(provider, service, operation)` returns one of `read`, `write`, `costly`, `destructive`, `iam`. It is
provider-aware — AWS PascalCase verbs (`TerminateInstances`), GCP `service.collection.method`
(`compute.instances.delete`), Azure `Provider/.../action` (`.../delete`). The verb sets destructive/read; a create/run
verb on a compute service is costly; IAM is matched by service (`iam`, `sts`, `authorization`) or operation pattern
(`setIamPolicy`, `roleAssignments`, `PutRolePolicy`, …).

**Tune the catalog.** `DESTRUCTIVE`, `READ`, `COSTLY_VERBS`, `COMPUTE_SERVICES` and the IAM pattern are heuristics meant
to be adjusted to the operations you actually let agents call — confirm `classify` against that list before relying on
it, the one function to review here.
