"""In-session composer build (not a governed battle): governed publishing to MQTT/Kafka/NATS/AMQP. No broker library is
imported; the bus client is a fake publish_fn. The governor is the real one."""
import pytest

from iaiso_integrations.bus import BUSES, BusError, BusGate, normalize_destination, publish_scope
from iaiso_integrations.core.actions import CheckResult, Decision


def test_destination_validation_rejects_wildcards_and_bad_forms():
    assert normalize_destination("nats", "orders.new") == "orders.new"
    for bus, dest in [("mqtt", "a/+/c"), ("mqtt", "#"), ("mqtt", "$SYS/x"), ("mqtt", "a//b"),
                      ("nats", "orders.*"), ("nats", "a b"), ("kafka", ".."), ("amqp", "ex /rk")]:
        with pytest.raises(BusError):
            normalize_destination(bus, dest)


def test_scopes_are_per_destination_and_distinct():
    a = publish_scope("mqtt", "sensors/temp")
    b = publish_scope("mqtt", "sensors/door")
    assert a != b and a.startswith("bus.mqtt.")
    with pytest.raises(BusError):
        publish_scope("unknownbus", "x")


def test_publish_runs_and_audits(make_gov):
    gov = make_gov(verifier=False)
    sent = []
    gate = BusGate(gov, "agent-1")
    out = gate.publish("kafka", "orders", b"hello", lambda d, p, **o: sent.append((d, p)) or "ok")
    assert out == "ok" and sent == [("orders", b"hello")]


def test_allowlist_and_size_cap_are_enforced_before_governing(make_gov):
    gov = make_gov(verifier=False)
    gate = BusGate(gov, "a1", allow={("mqtt", "sensors/temp")}, max_bytes=8)
    assert gate.publish("mqtt", "sensors/temp", b"12345678", lambda d, p, **o: "ok") == "ok"
    with pytest.raises(BusError, match="allowlist"):
        gate.publish("mqtt", "sensors/door", b"x", lambda d, p, **o: "ok")
    with pytest.raises(BusError, match="cap"):
        gate.publish("mqtt", "sensors/temp", b"123456789", lambda d, p, **o: "ok")


def test_escalation_blocks_the_publish(make_gov):
    gov = make_gov(verifier=False)
    gov.checks.append(lambda a: CheckResult(False, "needs a person", 0.0, True) if a.kind == "bus.publish" else CheckResult())
    called = []
    gate = BusGate(gov, "a1", refusal="message")
    msg = gate.publish("nats", "payments.capture", b"{}", lambda d, p, **o: called.append(1))
    assert "refused this publish (escalate)" in msg and "approve" in msg and called == []
    assert gate.evaluate("nats", "payments.capture", b"{}").decision == Decision.ESCALATE


def test_payload_must_be_bytes_or_str(make_gov):
    gate = BusGate(make_gov(verifier=False), "a1")
    with pytest.raises(BusError, match="bytes or str"):
        gate.action("kafka", "t", 123)
    assert set(BUSES) == {"mqtt", "kafka", "nats", "amqp"}
