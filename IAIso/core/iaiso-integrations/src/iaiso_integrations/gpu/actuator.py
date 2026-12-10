"""Governed GPU power-limit actuator (battle 3 round 3, GPU-D01). Off by default.

A power cap is the one GPU change this package can make. It is a governed action like an OT setpoint write:
  - the actuator must be enabled by an operator (enable(operator)); a disabled actuator refuses and audits the attempt
  - every change is an Action (kind "gpu.power_limit", scope "gpu.power_limit.<node>.gpu<index>") evaluated by the
    ActionGovernor: consent scope, digest-bound approval, checks and pressure
  - the requested limit must lie inside the board's NVML constraints; raising it above the board's default limit is an
    intervention point (a person approves that exact change)
  - the limit is read back after setting; a mismatch is reported as a failure
  - restore(operator) puts every changed GPU back to the limit it had when first changed
The monitor never calls this: nothing here acts automatically. Setting a limit needs root/admin (NVML)."""
from __future__ import annotations

import threading
from typing import Any

from ..core.actions import Action, CheckResult, scope_segment
from ..core.governor import ActionGovernor
from .backends import GpuBackend


class ActuatorDisabled(PermissionError):
    pass


class PowerLimitActuator:
    def __init__(self, backend: GpuBackend, governor: ActionGovernor, node: str):
        if getattr(backend, "label", "") == "replayed":
            raise ValueError("a replayed trace cannot be actuated")
        if getattr(governor, "verifier", None) is None:   # B3 verifier F05: without one, consent is never checked
            raise ValueError("the GPU actuator needs an ActionGovernor with a consent verifier (verifier=...); "
                             "without one any agent could change power limits")
        self.backend, self.gov, self.node = backend, governor, scope_segment(node)
        self.devices = {d.index: d for d in backend.devices()}
        self._enabled_by: str | None = None
        self._original: dict[int, int] = {}
        self._lock = threading.Lock()
        governor.checks.append(self._range_check)

    # ---------------------------------------------------------------- operator controls
    def enable(self, operator: str) -> None:
        if not operator:
            raise ValueError("enable needs the operator's identity")
        self._enabled_by = operator
        self.gov.audit.append("gpu.actuator.enabled", operator, {"node": self.node, "label": self.backend.label})

    def disable(self, operator: str) -> None:
        self._enabled_by = None
        self.gov.audit.append("gpu.actuator.disabled", operator or "", {"node": self.node})

    @property
    def enabled(self) -> bool:
        return self._enabled_by is not None

    def scope(self, index: int) -> str:
        return f"gpu.power_limit.{self.node}.gpu{int(index)}"

    def action(self, index: int, watts: float, agent_id: str) -> Action:
        dev = self.devices[index]
        return Action("gpu.power_limit", f"{self.node}/{dev.uuid}", self.scope(index), agent_id,
                      {"index": int(index), "uuid": dev.uuid, "milliwatts": int(round(watts * 1000))})

    # ---------------------------------------------------------------- the governed change
    def _range_check(self, action: Action) -> CheckResult:
        if action.kind != "gpu.power_limit" or not action.target.startswith(f"{self.node}/"):
            return CheckResult()   # another node's actuator on the same governor judges its own GPUs (F11)
        i, mw = action.args.get("index"), action.args.get("milliwatts")
        dev = self.devices.get(i)
        if dev is None or dev.uuid != action.args.get("uuid"):
            return CheckResult(True, "unknown GPU", 1.0)
        if not isinstance(mw, int) or dev.power_limit_range_mw is None:
            return CheckResult(True, "this GPU does not report power limit constraints", 1.0)
        lo, hi = dev.power_limit_range_mw
        if not lo <= mw <= hi:
            return CheckResult(True, f"{mw} mW is outside the board's range {lo}..{hi} mW", 1.0)
        if dev.default_power_limit_mw is not None and mw > dev.default_power_limit_mw:
            return CheckResult(False, f"raising GPU {i} above its default limit ({dev.default_power_limit_mw} mW)", 0.5, True)
        return CheckResult()

    def set_limit(self, index: int, watts: float, agent_id: str, *, token: str | None = None,
                  approval: str | None = None) -> dict[str, Any]:
        act = self.action(index, watts, agent_id)
        if not self.enabled:
            self.gov.audit.append("gpu.actuator.refused", agent_id, {"digest": act.digest(), "reason": "actuator disabled"})
            raise ActuatorDisabled("the GPU power-limit actuator is disabled; an operator must enable it")
        mw = act.args["milliwatts"]

        def apply() -> dict[str, Any]:
            with self._lock:
                before = self.backend.power_limit_mw(index)
                self._original.setdefault(index, before)
                self.backend.set_power_limit_mw(index, mw)
                after = self.backend.power_limit_mw(index)
            if after != mw:
                raise RuntimeError(f"GPU {index} reports {after} mW after setting {mw} mW")
            return {"before_mw": before, "after_mw": after, "label": self.backend.label}

        return self.gov.run(act, apply, token=token, approval=approval)

    def restore(self, operator: str) -> dict[int, int]:
        """Operator action: every changed GPU back to its original limit. Not subject to pressure (it is the safe
        direction), but audited with the operator's identity."""
        if not operator:
            raise ValueError("restore needs the operator's identity")
        done = {}
        with self._lock:
            for i, mw in sorted(self._original.items()):
                self.backend.set_power_limit_mw(i, mw)
                done[i] = mw
            self._original.clear()
        self.gov.audit.append("gpu.actuator.restored", operator, {"node": self.node, "limits_mw": done})
        return done
