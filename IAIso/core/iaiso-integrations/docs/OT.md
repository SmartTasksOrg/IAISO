# OT/SCADA: the conduit gateway

## Where it sits

```
 AI zone (agents, models)        ConduitGateway (on the conduit)              Control zone
 ────────────────────────  ──►  scope + bounds + pressure + approval  ──►   OPC UA / Modbus  (PLC, RTU, SCADA)
          ▲                     + audit + fail-closed                          │
          └──────────── OneWayPublisher: process data pushed out, no inbound ◄─┘
```

IEC 62443 groups assets into zones and controls traffic through conduits. Treat the AI as its own zone; make the
gateway its **only** write path into the control zone (firewall everything else), and let process data leave the
control zone only by push.

## Integrating

```python
from iaiso import ConsentIssuer, ConsentVerifier, PressureConfig
from iaiso_integrations.core import ActionGovernor, AuditChain, ApprovalBroker, load_profile, compose_profiles
from iaiso_integrations.ot import ConduitGateway, TagPolicy
from iaiso_integrations.ot.adapters.opcua import OpcUaAdapter

profile = compose_profiles(load_profile("ot/cisa-ai-ot-2025"), load_profile("ot/iec-62443-sl2"))
gov = ActionGovernor("plant-7-ai", config=profile.pressure_config(), verifier=ConsentVerifier(key, algorithm="HS256", audience="plant-7"),
                     audit=AuditChain("/var/log/iaiso/plant7.jsonl"), approvals=ApprovalBroker(ttl_seconds=300))
plc = await OpcUaAdapter("opc.tcp://plc:4840", {"PumpSetpoint": "ns=3;s=...", "TankLevel": "ns=3;s=..."},
                         security="Basic256Sha256,SignAndEncrypt,client_cert.der,client_key.pem").connect()
gw = ConduitGateway(plc, "plant7", {
        "PumpSetpoint": TagPolicy(0, 80, max_step=15, approval_step=10, max_rate_per_s=2, unit="%"),
        "TankLevel":    TagPolicy(0, 100, writable=False, unit="%")},
     gov, allow_writes=False)            # start in dry run; turn on writes after review

result = await gw.propose_write("agent-planner", "PumpSetpoint", 55, token=consent_token)
if result.verdict.decision == "escalate":
    ... show result.verdict.approval_id to an operator; they call gov.approvals.approve(id, "operator-name")
    ... the agent resubmits with approval=id (valid once, for that exact write)
```

- **Tag policy:** `min`/`max` bounds, `max_step` (change from the fresh reading), `max_rate_per_s` (between
  accepted writes), `approval_step` (changes above it always need a person), `writable=False` for alarms, trips
  and interlock states.
- **Consent:** tokens are issued per agent with scopes `ot.write.<site>` (all tags) or `ot.write.<site>.<tag>`.
  Tag and site names must match `[A-Za-z0-9_-]` so one name cannot alias another scope.
- **Freshness:** every watched tag is re-read before each decision; a tag that cannot be read goes stale after
  `max_age_s` and every write is `locked` until it recovers (fail closed).
- **Approvals:** `gov.approvals.approve(id, approver)` trusts the name it is given: call it only from an
  operator interface that authenticates people (OT-D06). An approval lifts the escalation only; the write is
  re-checked against the fresh reading when the agent resubmits, and the approval is spent only if it passes.
- **Release:** the governor locks; the gateway stops writing and does nothing else to the plant. An operator resets
  with `gov.reset("operator-name")` (recorded).
- **Profiles:** `ot/cisa-ai-ot-2025`, `ot/iec-62443-sl2`, `ot/nerc-cip`, `ot/eu-ai-act-annex3-critical-infra`. Drafts:
  each lists obligation -> mechanism -> test. Composition only tightens.

## Protocols

| Protocol | Status | Notes |
|---|---|---|
| OPC UA | implemented, tested against an asyncua simulator | use `security=` (SignAndEncrypt + certificates) in production; node ids come from your map (use the kit's `browse`) |
| Modbus TCP | implemented, tested against a pymodbus server | **no authentication and no timestamps**: put the gateway on an isolated segment and allow only it to reach the PLC's port; values are checked for encodability (scale, sign, uint16) |
| DNP3 | **read-only, sim-tested, not device-proven** | `Dnp3Adapter` (adapters/readonly.py): read path, `(group,index)` addressing, scaling, source timestamp and validation built and tested against `SimPointReader`; writes refuse. Supply a `PointReader` over a reviewed DNP3 master (Secure Authentication) and complete the checklist below before enabling writes |
| IEC 61850 | **read-only, sim-tested, not device-proven** | `Iec61850Adapter`: object reference + functional constraint addressing, keeps the data attribute timestamp; same read-only-until-reviewed rule |
| BACnet/IP | **read-only, sim-tested, not device-proven** | `BacnetAdapter`: `(object_type, instance, property)` addressing, present-value is REAL (float32) and has no timestamp |
| EtherNet/IP (CIP) | **read-only, sim-tested, not device-proven** | `EtherNetIpAdapter`: Logix tag / CIP path addressing, no inherent timestamp |

### Device-test checklist for the read-only adapters

None of DNP3, IEC 61850, BACnet/IP or EtherNet/IP has been run against a real device. Before one leaves read-only:

1. Implement a `PointReader` (adapters/readonly.py) over a reviewed protocol stack - there is no maintained pure-Python
   stack pinned for these; wrap a vendor or C/Rust library.
2. Run the **read** path against the device: confirm each point's address, engineering scale and (for DNP3/IEC 61850)
   the source timestamp against a known reference reading.
3. Review and implement the **write** path separately - it is intentionally absent here. Add encodability checks to the
   point's `representable()` for the device's actual wire type (int16/int32/float32), the way Modbus does.
4. Run in dry run first, review the audit, then enable writes per tag.
5. Keep the gateway on an isolated segment; prove interlocks/SIS hold with the gateway stopped.

## Mapping to the joint CISA/ASD guidance (3 Dec 2025)

The machine-readable mapping, with the test proving each row, is in `src/iaiso_integrations/ot/profiles/cisa-ai-ot-2025.json`.

| Principle | Mechanism |
|---|---|
| 1 Understand AI: LLMs should not make safety decisions | trips and interlocks are read-only tags; IAIso governs proposals only |
| 2 Push-based data flow, no persistent inbound access | `OneWayPublisher`; gateway is the only write path |
| 2 Limit AI control without a human in the loop | `approval_step`, escalation threshold, digest-bound single-use approvals |
| 2 Failsafe: revert to traditional automation | release locks the AI out; the plant runs on its PLC logic |
| 3 Thresholds for falling back to non-AI systems | escalation and release thresholds in the profile |
| 4 Audit trail with inputs, outputs, AI identity | `AuditChain`, subject = agent id |
| 4 Monitor against safe operating bounds | bounds, step and rate limits; denied attempts add pressure |

## Kit

Read-only; there is no write path in it. Send back the files in `--out`.

```bash
python -m iaiso_integrations.kits.ot_kit browse --url opc.tcp://<plc>:4840 [--security ...]
python -m iaiso_integrations.kits.ot_kit sample --url ... --map nodes.json --seconds 60
python -m iaiso_integrations.kits.ot_kit dryrun --url ... --map nodes.json --policy policy.json --propose proposals.json
```

## Deployment checklist

1. Gateway host in its own zone; firewall: AI zone -> gateway API only; gateway -> PLC/OPC UA port only.
2. OPC UA with SignAndEncrypt and certificates; Modbus only on an isolated segment.
3. Consent keys held by the operator, not the agent host; tokens short-lived and per agent.
4. Audit file on append-only storage; `iaiso-audit verify` in monitoring.
5. Run in dry run (`allow_writes=False`) first; review the audit; then enable writes per tag.
6. Prove interlocks and SIS work with the gateway stopped.
