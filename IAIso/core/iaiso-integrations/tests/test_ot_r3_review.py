"""Round 3 judge review defects OT-D03..D07 (each test failed on STAPP-IAISO-INT-OT)."""
import asyncio
import time

from iaiso_integrations.core import Decision
from iaiso_integrations.ot import ConduitGateway, Reading, TagPolicy
from test_ot_gateway import MemPlant


async def test_d03_approval_does_not_skip_checks(make_gov, keys):
    plant = MemPlant()
    gw = ConduitGateway(plant, "site1", {"Pump": TagPolicy(0, 80, max_step=15, approval_step=10)}, make_gov(), allow_writes=True)
    tok = keys[0].issue("agent-1", ["ot.write.site1"], execution_id="exec-1").token
    r = await gw.propose_write("agent-1", "Pump", 52, token=tok)          # 12 > approval_step: escalates
    assert r.verdict.decision == Decision.ESCALATE
    gw.governor.approvals.approve(r.verdict.approval_id, "operator-jane")
    plant.v["Pump"] = 30.0                                                 # the plant moved meanwhile: 52 is now a 22 step
    late = await gw.propose_write("agent-1", "Pump", 52, token=tok, approval=r.verdict.approval_id)
    assert late.verdict.decision == Decision.DENY and "max_step" in late.verdict.reason and not late.written
    plant.v["Pump"] = 40.0
    ok = await gw.propose_write("agent-1", "Pump", 52, token=tok, approval=r.verdict.approval_id)
    assert ok.written                                                      # a denied retry did not burn the approval


async def test_d04_two_gateways_share_one_governor(make_gov, keys):
    g = make_gov(tool_coefficient=0.01)
    a = ConduitGateway(MemPlant(), "siteA", {"Pump": TagPolicy(0, 80)}, g, allow_writes=True)
    b = ConduitGateway(MemPlant(), "siteB", {"Valve": TagPolicy(0, 100)}, g, allow_writes=True)
    tok = keys[0].issue("agent-1", ["ot.write.siteA", "ot.write.siteB"], execution_id="exec-1").token
    assert (await a.propose_write("agent-1", "Pump", 45, token=tok)).written
    assert (await b.propose_write("agent-1", "Valve", 12, token=tok)).written


class IntPlant(MemPlant):
    def validate(self, tag, value):
        return None if float(value).is_integer() else "integer node: value must be whole"


async def test_d05_checked_value_is_written_value_on_integer_nodes(make_gov, keys):
    from iaiso_integrations.ot.adapters.opcua import OpcUaAdapter
    ad = OpcUaAdapter("opc.tcp://unused", {"Count": "ns=2;s=X"})
    from asyncua import ua
    ad._types["Count"] = ua.VariantType.Int32
    assert ad.validate("Count", 45.6) and "whole" in ad.validate("Count", 45.6)
    assert ad.validate("Count", 46) is None
    ad._types["Flag"], ad.node_map["Flag"] = ua.VariantType.Boolean, "ns=2;s=F"
    assert ad.validate("Flag", 0.5) and ad.validate("Flag", 1) is None


class SlowPlant(MemPlant):
    async def write(self, tag, value):
        await asyncio.sleep(0.05)
        await super().write(tag, value)


async def test_d07_concurrent_proposals_are_serialised(make_gov, keys):
    plant = SlowPlant()
    gw = ConduitGateway(plant, "site1", {"Pump": TagPolicy(0, 80, max_step=15)}, make_gov(tool_coefficient=0.01), allow_writes=True)
    tok = keys[0].issue("agent-1", ["ot.write.site1"], execution_id="exec-1").token
    # each is 14 from the reading of 40, but 54 then 26 is a 28 step: the second must be checked against 54
    r1, r2 = await asyncio.gather(gw.propose_write("agent-1", "Pump", 54, token=tok), gw.propose_write("agent-1", "Pump", 26, token=tok))
    assert r1.written and not r2.written and r2.verdict.decision == Decision.DENY and "max_step" in r2.verdict.reason
    assert plant.writes == [("Pump", 54.0)]
