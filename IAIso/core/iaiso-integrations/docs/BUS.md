# Message-bus publishing

`iaiso_integrations.bus` governs an agent **publishing** to MQTT, Kafka, NATS or AMQP. A publish reaches other systems,
so it is a governed action with the same allow / escalate / deny / locked semantics and approval flow as a tool call.
Consuming is read-only and is not gated here. No broker library is imported: the client is injected as
`publish_fn(destination, payload, **opts)`.

```python
from iaiso_integrations.bus import BusGate
gate = BusGate(governor, "agent-1", token=my_consent_token,
               allow={("mqtt", "sensors/temp")}, max_bytes=1 << 20)
gate.publish("mqtt", "sensors/temp", b'{"c":21}', mqtt_client.publish)   # runs only if the governor allows it
```

- **Per-destination scope.** `publish_scope(bus, destination)` → `bus.<bus>.<encoded destination>`; a token for one
  topic cannot publish to another (no scope aliasing).
- **Validated first.** `normalize_destination` rejects an MQTT/NATS wildcard, a `$SYS` topic, an empty topic level, a
  bad Kafka topic name or a spaced AMQP key *before* the governor is asked. The size cap and the optional `allow`
  set are enforced the same way.
- **Refusals** come back as a message (default) or an exception (`refusal="raise"`); `LOCKED` always raises.
