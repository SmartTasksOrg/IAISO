"""In-session composer build (not a governed battle): governed ROS 2 commanding. No rclpy is imported; the publish/call
is a fake send_fn. The governor is the real one."""
import pytest

from iaiso_integrations.ros2 import INTERFACES, Ros2Error, Ros2Gate, command_scope, is_motion, normalize_name, ros2_motion_check
from iaiso_integrations.core.actions import Decision


def test_name_validation_and_motion_classification():
    assert normalize_name("/turtle1/cmd_vel") == "/turtle1/cmd_vel"
    for bad in ["cmd_vel", "/a/*", "/a/+", ""]:
        with pytest.raises(Ros2Error):
            normalize_name(bad)
    assert is_motion("/turtle1/cmd_vel") and is_motion("/arm/follow_joint_trajectory") and is_motion("/navigate_to_pose")
    assert not is_motion("/scan") and not is_motion("/battery_state")


def test_scope_is_per_interface_and_name():
    a = command_scope("topic", "/cmd_vel")
    b = command_scope("service", "/cmd_vel")
    c = command_scope("topic", "/status")
    assert a != b and a != c and a.startswith("ros2.topic.")
    assert set(INTERFACES) == {"topic", "service", "action"}


def test_non_motion_command_runs(make_gov):
    gov = make_gov(verifier=False)
    gov.checks.append(ros2_motion_check())
    ran = []
    gate = Ros2Gate(gov, "agent-1")
    assert gate.command("topic", "/status", lambda: ran.append("sent") or "ok") == "ok"
    assert ran == ["sent"]


def test_motion_command_escalates_and_is_blocked(make_gov):
    gov = make_gov(verifier=False)
    gov.checks.append(ros2_motion_check())
    ran = []
    gate = Ros2Gate(gov, "agent-1", refusal="message")
    msg = gate.command("topic", "/turtle1/cmd_vel", lambda: ran.append("moved"), summary={"linear_x": 0.5})
    assert "refused this ROS 2 command (escalate)" in msg and "approve" in msg and ran == []


def test_allowlist_blocks_unlisted_targets(make_gov):
    gov = make_gov(verifier=False)
    gate = Ros2Gate(gov, "a1", allow={("topic", "/status")})
    assert gate.command("topic", "/status", lambda: "ok") == "ok"
    with pytest.raises(Ros2Error, match="allowlist"):
        gate.command("topic", "/cmd_vel", lambda: "ok")
