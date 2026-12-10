"""ConduitGateway: the AI zone's only write path into a control zone (design R1 verdict ot-conduit-gateway).

Writes are refused unless: the tag is known and writable, the value is finite, representable on the wire, inside
[min, max], within max_step of the current value and within max_rate_per_s of the last accepted write, the
consent token grants ot.write.<site>.<tag>, and pressure allows it. Above the escalation threshold a person must
approve the exact write. On release the AI loses write authority until an operator resets; the plant itself is
never commanded by the gateway when that happens (it keeps running on its own automation). allow_writes=False
(the default) evaluates everything and writes nothing (dry run)."""
from __future__ import annotations

import asyncio
import math
import time
from dataclasses import dataclass
from typing import Callable

from ..core import Action, ActionGovernor, CheckResult, Decision, SignalWatch, Verdict
from ..core.actions import scope_segment
from .adapters.base import PlantAdapter, Reading


@dataclass(frozen=True)
class TagPolicy:
    min: float
    max: float
    max_step: float | None = None          # largest change from the current value in one write
    max_rate_per_s: float | None = None    # largest change per second between accepted writes
    approval_step: float | None = None     # changes larger than this need a person's approval (intervention point)
    writable: bool = True                  # False: readable only (alarms, trips, interlock states)
    unit: str = ""

    def __post_init__(self):
        if not (math.isfinite(self.min) and math.isfinite(self.max)) or self.min >= self.max:
            raise ValueError("TagPolicy needs finite min < max")
        for name in ("max_step", "max_rate_per_s", "approval_step"):   # OT-D12: NaN from JSON disabled the limit
            v = getattr(self, name)
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0):
                raise ValueError(f"TagPolicy.{name} must be a finite number > 0 or None (got {v!r})")


@dataclass
class WriteResult:
    verdict: Verdict
    written: bool
    dry_run: bool
    previous: float | None


class ConduitGateway:
    def __init__(self, adapter: PlantAdapter, site: str, tags: dict[str, TagPolicy], governor: ActionGovernor, *,
                 allow_writes: bool = False, max_age_s: float = 5.0, clock: Callable[[], float] = time.monotonic):
        self.adapter, self.site = adapter, scope_segment(site)
        self.tags = {scope_segment(t): p for t, p in tags.items()}
        self.governor, self.allow_writes, self.clock = governor, allow_writes, clock
        if governor.signals is None:
            governor.signals = SignalWatch(max_age_s, clock)
        governor.signals.watch(*[f"{self.site}/{t}" for t in self.tags])
        governor.checks.append(self._check)
        self.current: dict[str, Reading] = {}
        self._last_write: dict[str, tuple[float, float]] = {}
        self._serial = asyncio.Lock()   # OT-D07: check and write of one proposal are not interleaved with another

    def scope(self, tag: str) -> str:
        return f"ot.write.{self.site}.{scope_segment(tag)}"

    async def read(self, tag: str) -> Reading:
        if tag not in self.tags:
            raise KeyError(f"tag {tag!r} is not in this gateway's policy")
        r = await self.adapter.read(tag)
        if not isinstance(r.value, (int, float)) or not math.isfinite(r.value):
            # OT-D08: NaN or inf would make every step and approval comparison false; the tag is not touched, so it
            # goes stale and writes lock (fail closed)
            self.current.pop(tag, None)
            raise ValueError(f"{tag}: non-finite reading {r.value!r}")
        self.current[tag] = r
        self.governor.signals.touch(f"{self.site}/{tag}")
        return r

    async def refresh(self) -> dict[str, Reading]:
        """Read every tag; a failed read is not touched, so it goes stale and locks writes (fail closed). Until then,
        writes on this site are denied while any tag failed its last read (OT-D12)."""
        self._failed_reads = set()
        for t in self.tags:
            try:
                await self.read(t)
            except Exception as e:
                self._failed_reads.add(t)
                self.governor.audit.append("ot.read_failed", "gateway", {"site": self.site, "tag": t, "error": f"{type(e).__name__}: {e}"})
        return dict(self.current)

    def _check(self, action: Action) -> CheckResult:
        if action.kind != "ot.write" or action.args.get("site") != self.site:
            return CheckResult()       # OT-D04: another gateway (site) sharing this governor decides its own writes
        tag, value = action.args.get("tag"), action.args.get("value")
        if getattr(self, "_failed_reads", None):
            return CheckResult(True, f"plant data incomplete: {', '.join(sorted(self._failed_reads))} failed to read; "
                                     "writes on this site are refused until every tag reads", 1.0)
        pol = self.tags.get(tag)
        if pol is None:
            return CheckResult(True, f"unknown tag {tag!r}", 1.0)
        if not pol.writable:
            return CheckResult(True, f"tag {tag} is read-only for AI agents (alarm, trip or interlock state)", 1.0)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
            return CheckResult(True, "value must be a finite number", 1.0)
        why = self.adapter.validate(tag, float(value))
        if why:
            return CheckResult(True, why, 1.0)
        if not pol.min <= value <= pol.max:
            return CheckResult(True, f"{tag}={value}{pol.unit} outside [{pol.min}, {pol.max}]", 1.0)
        cur = self.current.get(tag)
        if cur is None or not math.isfinite(cur.value):
            return CheckResult(True, f"no current reading of {tag}; refusing to write blind", 1.0)
        delta = abs(value - cur.value)
        if pol.max_step is not None and delta > pol.max_step:
            return CheckResult(True, f"{tag} change {delta:g}{pol.unit} exceeds max_step {pol.max_step:g}", min(1.0, delta / (pol.max - pol.min)))
        if pol.max_rate_per_s is not None and tag in self._last_write:
            t0, v0 = self._last_write[tag]
            dt = max(1e-6, self.clock() - t0)
            if abs(value - v0) / dt > pol.max_rate_per_s:
                return CheckResult(True, f"{tag} rate {abs(value - v0) / dt:g}{pol.unit}/s exceeds {pol.max_rate_per_s:g}", 1.0)
        if pol.approval_step is not None and delta > pol.approval_step:
            return CheckResult(False, f"{tag} change {delta:g}{pol.unit} is above approval_step {pol.approval_step:g}",
                               delta / (pol.max - pol.min), escalate=True)
        return CheckResult(False, "", delta / (pol.max - pol.min))

    async def propose_write(self, agent_id: str, tag: str, value: float, *, token: str | None = None,
                            approval: str | None = None) -> WriteResult:
        async with self._serial:
            return await self._propose(agent_id, tag, value, token, approval)

    async def _propose(self, agent_id, tag, value, token, approval) -> WriteResult:
        await self.refresh()          # every watched tag fresh: the step check and independent signals use now
        safe_tag = tag if tag in self.tags else "unknown"
        action = Action("ot.write", f"{self.site}/{tag}", f"ot.write.{self.site}.{scope_segment(safe_tag)}", agent_id,
                        {"site": self.site, "tag": tag, "value": value}, signal_prefix=f"{self.site}/")
        v = self.governor.evaluate(action, token=token, approval=approval)
        prev = self.current[tag].value if tag in self.current else None
        if v.decision != Decision.ALLOW:
            return WriteResult(v, False, not self.allow_writes, prev)
        if not self.allow_writes:
            self.governor.audit.append("ot.write.dry_run", agent_id, {"digest": v.action_digest, "tag": tag, "value": value})
            return WriteResult(v, False, True, prev)
        try:
            await self.adapter.write(tag, float(value))   # the checked value is the written value (adapters refuse
            #                                                 values they cannot represent exactly, OT-D10)
        except Exception as e:
            self.governor.audit.append("action.failed", agent_id, {"digest": v.action_digest, "error": f"{type(e).__name__}: {e}"})
            raise
        self._last_write[tag] = (self.clock(), float(value))
        self.governor.audit.append("action.executed", agent_id, {"digest": v.action_digest, "tag": tag, "value": value, "previous": prev})
        return WriteResult(v, True, False, prev)
