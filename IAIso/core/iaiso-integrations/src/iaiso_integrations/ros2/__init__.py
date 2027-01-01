"""Governed ROS 2 commanding (in-session composer build, not a governed battle).

An agent that publishes to a ROS 2 topic, calls a service or sends an action goal can move a real robot, so each
command is a governed action: per-interface-and-name consent scopes, an optional allowlist, and the governor's verdict
(allow / escalate / deny / locked) with the usual approval flow. `ros2_motion_check` makes **motion** commands
(/cmd_vel, a joint trajectory, a gripper, a navigation goal, ...) escalate so a person approves them, while reading a
sensor topic or calling a benign service does not.

No ROS library is imported: the publish/call is injected as `send_fn()` (an rclpy publisher.publish, a service call, an
action send_goal). ROS 2 names are validated (fully-qualified, no wildcard) before the governor is asked."""
from __future__ import annotations

import re
from typing import Any, Callable

from ..agents.gate import tool_scope
from ..core import Action, ActionDenied, ActionEscalated, ActionGovernor, ActionLocked, CheckResult, Decision, Verdict
from ..core.actions import scope_segment

INTERFACES = ("topic", "service", "action")

# Names (or trailing name segments) that actuate rather than observe. Tune for your robot's controllers.
_MOTION = re.compile(
    r"(cmd_vel|/twist|joint_trajectory|follow_joint_trajectory|trajectory|gripper|/effort|/position_controller"
    r"|/velocity_controller|set_pose|/pose_command|navigate_to_pose|move_base|/goal_pose|/drive|/steering"
    r"|/throttle|/actuator|/servo|/arm(/|_)|land|takeoff|/motor)", re.I)
_NAME = re.compile(r"/[A-Za-z_~][A-Za-z0-9_]*(?:/[A-Za-z_~][A-Za-z0-9_]*)*\Z")


class Ros2Error(ValueError):
    pass


def is_motion(name: str) -> bool:
    return bool(_MOTION.search(name))


def normalize_name(name: str) -> str:
    if not isinstance(name, str) or not name:
        raise Ros2Error("ROS 2 name must be a non-empty string")
    if "*" in name or "#" in name or "+" in name:
        raise Ros2Error("ROS 2 command name must be concrete, not a wildcard")
    if not name.startswith("/"):
        raise Ros2Error("use the fully-qualified name starting with '/' so it cannot be remapped to another resource")
    if not _NAME.match(name):
        raise Ros2Error(f"{name!r} is not a valid ROS 2 name")
    return name


def command_scope(interface: str, name: str) -> str:
    if interface not in INTERFACES:
        raise Ros2Error(f"unknown interface {interface!r}; one of {INTERFACES}")
    return f"ros2.{scope_segment(interface)}.{tool_scope(name)[len('tool.'):]}"


def ros2_motion_check(costly_risk: float = 1.0):
    """A governor check: a ROS 2 command on a motion interface escalates (a person must approve). Fires only for
    actions this module makes (kind 'ros2.command'), so it is safe to register globally."""

    def ros2_motion(action: Action) -> CheckResult:
        if action.kind != "ros2.command":
            return CheckResult()
        if action.args.get("motion"):
            who = f"{action.args.get('interface')} {action.args.get('name')}"
            return CheckResult(False, f"motion command ({who}) needs approval", max(0.0, min(1.0, costly_risk)), True)
        return CheckResult()
    return ros2_motion


class Ros2Gate:
    """Governs ROS 2 commands for one agent. Register ros2_motion_check() on the same governor so motion commands
    escalate. `allow`, when given, is the set of (interface, name) pairs the agent may command at all."""

    def __init__(self, governor: ActionGovernor, agent_id: str, token: str | Callable[[], str | None] | None = None,
                 *, refusal: str = "message", allow: set[tuple[str, str]] | None = None, tokens_per_command: int = 0):
        if refusal not in ("message", "raise"):
            raise ValueError("refusal must be 'message' or 'raise'")
        self.governor, self.agent_id, self._token = governor, agent_id, token
        self.refusal, self.tokens_per_command = refusal, tokens_per_command
        self.allow = set(allow) if allow is not None else None

    def token(self) -> str | None:
        return self._token() if callable(self._token) else self._token

    def action(self, interface: str, name: str, summary: dict | None = None) -> Action:
        if interface not in INTERFACES:
            raise Ros2Error(f"unknown interface {interface!r}; one of {INTERFACES}")
        nm = normalize_name(name)
        if self.allow is not None and (interface, nm) not in self.allow:
            raise Ros2Error(f"commanding ({interface}, {nm}) is not in this gate's allowlist")
        args = {"interface": interface, "name": nm, "motion": is_motion(nm)}
        if summary:
            args["summary"] = {k: str(v)[:200] for k, v in dict(summary).items()}
        return Action("ros2.command", f"{interface}:{nm}", command_scope(interface, nm), self.agent_id,
                      args, self.tokens_per_command)

    def evaluate(self, interface: str, name: str, summary: dict | None = None, approval: str | None = None) -> Verdict:
        return self.governor.evaluate(self.action(interface, name, summary), token=self.token(), approval=approval)

    @staticmethod
    def refusal_text(v: Verdict) -> str:
        msg = f"IAIso refused this ROS 2 command ({v.decision.value}): {v.reason}"
        if v.decision == Decision.ESCALATE and v.approval_id:
            msg += f". A person must approve request {v.approval_id}, then send the command again with that approval."
        return msg

    def refuse(self, v: Verdict) -> str:
        if v.decision == Decision.LOCKED:
            raise ActionLocked(v)
        if self.refusal == "raise":
            raise (ActionEscalated if v.decision == Decision.ESCALATE else ActionDenied)(v)
        return self.refusal_text(v)

    def command(self, interface: str, name: str, send_fn: Callable[[], Any], *, summary: dict | None = None,
                approval: str | None = None) -> Any:
        v = self.evaluate(interface, name, summary, approval)
        if v.decision != Decision.ALLOW:
            return self.refuse(v)
        try:
            res = send_fn()
        except Exception as e:
            self.governor.audit.append("action.failed", self.agent_id, {"digest": v.action_digest, "result": f"{type(e).__name__}: {e}"})
            raise
        self.governor.audit.append("action.executed", self.agent_id, {"digest": v.action_digest, "result": str(res)[:2000]})
        return res


__all__ = ["INTERFACES", "Ros2Error", "is_motion", "normalize_name", "command_scope", "ros2_motion_check", "Ros2Gate"]
