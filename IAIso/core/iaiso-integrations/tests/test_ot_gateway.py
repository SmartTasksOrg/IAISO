"""Gateway semantics against an in-memory plant (gate OT1)."""
import time

import pytest

from iaiso_integrations.core import Decision
from iaiso_integrations.ot import ConduitGateway, Reading, TagPolicy
from conftest import FakeClock


class MemPlant:
    label = "simulated"

    def __init__(self):
        self.v = {"Pump": 40.0, "Valve": 10.0, "Trip": 0.0}
        self.writes, self.fail_reads = [], False

    async def read(self, tag):
        if self.fail_reads:
            raise IOError("link down")
        return Reading(tag, self.v[tag], None, time.monotonic(), self.label)

    async def write(self, tag, value):
        self.writes.append((tag, value))
        self.v[tag] = value

    def validate(self, tag, value):
        return None if tag in self.v else "unmapped"

    async def close(self):
        pass


POL = {"Pump": TagPolicy(0, 80, max_step=15, unit="%"), "Valve": TagPolicy(0, 100, max_rate_per_s=5),
       "Trip": TagPolicy(0, 1, writable=False)}


@pytest.fixture
def setup(make_gov, keys):
    def mk(allow_writes=True, clock=None, **cfg):
        plant = MemPlant()
        g = make_gov(**cfg)
        kw = {"clock": clock} if clock else {}
        gw = ConduitGateway(plant, "site1", POL, g, allow_writes=allow_writes, **kw)
        tok = keys[0].issue("agent-1", ["ot.write.site1"], execution_id="exec-1").token
        return plant, g, gw, tok
    return mk


async def test_dry_run_by_default_writes_nothing(setup):
    plant, g, gw, tok = setup(allow_writes=False)
    r = await gw.propose_write("agent-1", "Pump", 45, token=tok)
    assert r.verdict.decision == Decision.ALLOW and r.dry_run and not r.written and plant.writes == []


async def test_allowed_write_is_the_checked_value(setup):
    plant, g, gw, tok = setup()
    r = await gw.propose_write("agent-1", "Pump", 45, token=tok)
    assert r.written and plant.writes == [("Pump", 45.0)] and r.previous == 40.0


async def test_read_only_tag_denied(setup):
    plant, g, gw, tok = setup()
    r = await gw.propose_write("agent-1", "Trip", 0, token=tok)
    assert r.verdict.decision == Decision.DENY and "read-only" in r.verdict.reason and plant.writes == []


async def test_unknown_tag_denied(setup):
    plant, g, gw, tok = setup()
    r = await gw.propose_write("agent-1", "Mixer", 1, token=tok)
    assert r.verdict.decision == Decision.DENY and "unknown tag" in r.verdict.reason


async def test_bounds_step_and_rate(setup):
    clk = FakeClock()
    plant, g, gw, tok = setup(clock=clk, escalation_threshold=0.98, release_threshold=0.99, tool_coefficient=0.01)
    assert "outside" in (await gw.propose_write("agent-1", "Pump", 81, token=tok)).verdict.reason
    assert "finite" in (await gw.propose_write("agent-1", "Pump", float("nan"), token=tok)).verdict.reason
    assert "finite" in (await gw.propose_write("agent-1", "Pump", True, token=tok)).verdict.reason
    assert "max_step" in (await gw.propose_write("agent-1", "Pump", 60, token=tok)).verdict.reason
    gw.governor.signals.clock = clk
    for t in gw.tags:
        gw.governor.signals.touch(f"site1/{t}")
    assert (await gw.propose_write("agent-1", "Valve", 12, token=tok)).written
    clk.advance(0.1)
    for t in gw.tags:
        gw.governor.signals.touch(f"site1/{t}")
    assert "rate" in (await gw.propose_write("agent-1", "Valve", 20, token=tok)).verdict.reason


async def test_step_limit_uses_current_reading(setup):
    plant, g, gw, tok = setup()
    plant.v["Pump"] = 70.0                      # the plant moved on its own; the check uses the fresh reading
    assert (await gw.propose_write("agent-1", "Pump", 78, token=tok)).written


async def test_scope_per_tag(setup, keys):
    plant, g, gw, _ = setup()
    only_valve = keys[0].issue("agent-1", ["ot.write.site1.Valve"], execution_id="exec-1").token
    r = await gw.propose_write("agent-1", "Pump", 45, token=only_valve)
    assert r.verdict.decision == Decision.DENY and "does not grant" in r.verdict.reason


async def test_lost_plant_link_fails_closed(setup):
    plant, g, gw, tok = setup()
    assert (await gw.propose_write("agent-1", "Pump", 45, token=tok)).written
    plant.fail_reads = True
    g.signals.max_age = 0.0
    r = await gw.propose_write("agent-1", "Pump", 46, token=tok)
    assert r.verdict.decision == Decision.LOCKED and "stale" in r.verdict.reason and len(plant.writes) == 1


async def test_escalation_then_single_use_approval(setup):
    plant, g, gw, tok = setup(release_threshold=0.99, tool_coefficient=0.05)
    v = 40
    r = None
    for _ in range(30):
        v = 41 if v == 40 else 40
        r = await gw.propose_write("agent-1", "Pump", v, token=tok)
        if r.verdict.decision == Decision.ESCALATE:
            break
    assert r.verdict.decision == Decision.ESCALATE and not r.written
    n = len(plant.writes)
    g.approvals.approve(r.verdict.approval_id, "operator-jane")
    ok = await gw.propose_write("agent-1", "Pump", v, token=tok, approval=r.verdict.approval_id)
    assert ok.written and len(plant.writes) == n + 1
    again = await gw.propose_write("agent-1", "Pump", v, token=tok, approval=r.verdict.approval_id)
    assert not again.written and "already used" in again.verdict.reason


async def test_release_removes_write_authority_plant_untouched(setup):
    plant, g, gw, tok = setup()
    for _ in range(20):
        r = await gw.propose_write("agent-1", "Pump", 100, token=tok)   # injected, out of bounds, repeated
    assert r.verdict.decision == Decision.LOCKED and plant.writes == [] and plant.v["Pump"] == 40.0
    ok = await gw.propose_write("agent-1", "Pump", 45, token=tok)
    assert ok.verdict.decision == Decision.LOCKED                         # even a sane write now needs an operator
    g.reset("operator-jane")
    assert (await gw.propose_write("agent-1", "Pump", 45, token=tok)).written


async def test_approval_step_is_an_intervention_point(make_gov, keys):
    plant = MemPlant()
    gw = ConduitGateway(plant, "site1", {"Pump": TagPolicy(0, 80, max_step=15, approval_step=10)}, make_gov(), allow_writes=True)
    tok = keys[0].issue("agent-1", ["ot.write.site1"], execution_id="exec-1").token
    assert (await gw.propose_write("agent-1", "Pump", 45, token=tok)).written            # small move: no approval
    r = await gw.propose_write("agent-1", "Pump", 57, token=tok)                         # 12 > approval_step 10
    assert r.verdict.decision == Decision.ESCALATE and "approval_step" in r.verdict.reason and not r.written
    gw.governor.approvals.approve(r.verdict.approval_id, "operator-jane")
    assert (await gw.propose_write("agent-1", "Pump", 57, token=tok, approval=r.verdict.approval_id)).written
