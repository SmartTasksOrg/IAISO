# ROS 2 commanding

`iaiso_integrations.ros2` governs an agent that publishes to a ROS 2 topic, calls a service or sends an action goal -
any of which can move a real robot. Each command is a governed action with per-interface-and-name consent scopes and the
usual allow / escalate / deny / locked flow; `ros2_motion_check` makes **motion** commands escalate so a person
approves them.

```python
from iaiso_integrations.ros2 import Ros2Gate, ros2_motion_check
governor.checks.append(ros2_motion_check())      # register once
gate = Ros2Gate(governor, "agent-1", token=my_consent_token)
gate.command("topic", "/turtle1/cmd_vel", lambda: pub.publish(twist), summary={"linear_x": 0.5})
#   -> escalates (motion): refusal message with an approval id; the publish never runs until approved
gate.command("service", "/get_map", lambda: client.call(req))        # non-motion: runs if the governor allows
```

- **Validated first.** `normalize_name` requires a fully-qualified name (`/...`) and rejects wildcards, so a command
  cannot be remapped onto another resource. `command_scope(interface, name)` keeps every (topic|service|action, name)
  on its own consent scope.
- **Motion detection.** `is_motion(name)` matches actuation names - `cmd_vel`, a joint trajectory, a gripper,
  `navigate_to_pose`, throttle/steering/servo/arm, takeoff/land, a motor topic. Tune the pattern for your robot's
  controllers; reading a sensor topic (`/scan`, `/battery_state`) is not motion and does not escalate.
- No ROS library is imported: the publish/service/action call is injected as `send_fn()`.
