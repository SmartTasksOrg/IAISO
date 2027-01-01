"""Governed publishing to message buses - MQTT, Kafka, NATS, AMQP (in-session composer build, not a governed battle).

An agent that publishes to a bus reaches other systems, so a publish is a governed action:
  * each (bus, destination) is its own consent scope - a token for one topic cannot publish to another (B2: no aliasing);
  * there is a payload-size cap and an optional destination allowlist, both enforced before the governor is asked;
  * the governor's verdict (allow / escalate / deny / locked) decides whether the publish runs, exactly as for a tool
    call, with the same approval flow.
Subscribing / consuming is read-only and is not gated here.

The bus client is injected as `publish_fn(destination, payload, **opts)`; this module imports no broker library
(paho-mqtt, confluent-kafka, nats-py, pika). Destination rules per bus are validated first - e.g. an MQTT publish must
be a concrete topic, never a wildcard; a NATS publish subject may not contain `*` or `>`."""
from __future__ import annotations

import re
from typing import Any, Callable

from ..agents.gate import tool_scope          # the vetted one-to-one scope encoder (agents pkg imports no broker deps)
from ..core import Action, ActionDenied, ActionEscalated, ActionGovernor, ActionLocked, Decision, Verdict
from ..core.actions import scope_segment

BUSES = ("mqtt", "kafka", "nats", "amqp")
DEFAULT_MAX_BYTES = 1 << 20


class BusError(ValueError):
    pass


def _dest_segment(destination: str) -> str:
    return tool_scope(destination)[len("tool."):]      # reuse the collision-resistant encoder, drop its 'tool.' prefix


def publish_scope(bus: str, destination: str) -> str:
    """bus.<bus>.<encoded destination>: distinct destinations never share a scope."""
    if bus not in BUSES:
        raise BusError(f"unknown bus {bus!r}; one of {BUSES}")
    return f"bus.{scope_segment(bus)}.{_dest_segment(destination)}"


_KAFKA = re.compile(r"[A-Za-z0-9._-]{1,249}\Z")
_NATS_TOKEN = re.compile(r"[^.\s*>]+\Z")


def normalize_destination(bus: str, destination: str) -> str:
    """Validate a publish destination for the bus and return it unchanged, or raise BusError. Rejects the wildcard and
    malformed forms that would broadcast or alias: an MQTT or NATS wildcard, an empty topic level, a stray space."""
    if bus not in BUSES:
        raise BusError(f"unknown bus {bus!r}; one of {BUSES}")
    if not isinstance(destination, str) or not destination or len(destination) > 1024:
        raise BusError("destination must be a non-empty string under 1024 chars")
    if bus == "mqtt":
        if "+" in destination or "#" in destination:
            raise BusError("MQTT publish topic must be concrete, not a wildcard ('+'/'#')")
        if destination.startswith("$"):
            raise BusError("MQTT publish to a '$' system topic is refused")
        if destination.startswith("/") or destination.endswith("/") or "//" in destination:
            raise BusError("MQTT topic has an empty level")
    elif bus == "kafka":
        if destination in (".", "..") or not _KAFKA.match(destination):
            raise BusError("Kafka topic must match [A-Za-z0-9._-]{1,249} and not be '.' or '..'")
    elif bus == "nats":
        toks = destination.split(".")
        if any(not _NATS_TOKEN.match(t) for t in toks):
            raise BusError("NATS publish subject may not be empty or contain a space or a wildcard ('*'/'>')")
    elif bus == "amqp":
        # destination is "exchange" or "exchange/routing_key"; both parts non-empty, no spaces
        parts = destination.split("/", 1)
        if any(p == "" for p in parts) or " " in destination:
            raise BusError("AMQP destination must be 'exchange' or 'exchange/routing_key' with no spaces")
    return destination


def _as_bytes(payload: Any) -> bytes:
    if isinstance(payload, bytes):
        return payload
    if isinstance(payload, str):
        return payload.encode("utf-8")
    raise BusError("payload must be bytes or str")


class BusGate:
    """Governs publishes for one agent. `allow`, when given, is the set of (bus, destination) pairs the agent may
    publish to at all - anything else is denied before the governor is asked (a cheap pre-filter on top of consent)."""

    def __init__(self, governor: ActionGovernor, agent_id: str, token: str | Callable[[], str | None] | None = None,
                 *, refusal: str = "message", allow: set[tuple[str, str]] | None = None,
                 max_bytes: int = DEFAULT_MAX_BYTES, tokens_per_publish: int = 0):
        if refusal not in ("message", "raise"):
            raise ValueError("refusal must be 'message' or 'raise'")
        self.governor, self.agent_id, self._token = governor, agent_id, token
        self.refusal, self.max_bytes, self.tokens_per_publish = refusal, max_bytes, tokens_per_publish
        self.allow = set(allow) if allow is not None else None

    def token(self) -> str | None:
        return self._token() if callable(self._token) else self._token

    def action(self, bus: str, destination: str, payload: Any) -> Action:
        dest = normalize_destination(bus, destination)
        if self.allow is not None and (bus, dest) not in self.allow:
            raise BusError(f"publishing to ({bus}, {dest}) is not in this gate's allowlist")
        body = _as_bytes(payload)
        if len(body) > self.max_bytes:
            raise BusError(f"payload is {len(body)} bytes, over the {self.max_bytes}-byte cap")
        return Action("bus.publish", f"{bus}:{dest}", publish_scope(bus, dest), self.agent_id,
                      {"bus": bus, "destination": dest, "bytes": len(body)}, self.tokens_per_publish)

    def evaluate(self, bus: str, destination: str, payload: Any, approval: str | None = None) -> Verdict:
        return self.governor.evaluate(self.action(bus, destination, payload), token=self.token(), approval=approval)

    @staticmethod
    def refusal_text(v: Verdict) -> str:
        msg = f"IAIso refused this publish ({v.decision.value}): {v.reason}"
        if v.decision == Decision.ESCALATE and v.approval_id:
            msg += f". A person must approve request {v.approval_id}, then publish again with that approval."
        return msg

    def refuse(self, v: Verdict) -> str:
        if v.decision == Decision.LOCKED:
            raise ActionLocked(v)
        if self.refusal == "raise":
            raise (ActionEscalated if v.decision == Decision.ESCALATE else ActionDenied)(v)
        return self.refusal_text(v)

    def publish(self, bus: str, destination: str, payload: Any, publish_fn: Callable[..., Any],
                approval: str | None = None, **opts: Any) -> Any:
        v = self.evaluate(bus, destination, payload, approval)
        if v.decision != Decision.ALLOW:
            return self.refuse(v)
        try:
            res = publish_fn(normalize_destination(bus, destination), _as_bytes(payload), **opts)
        except Exception as e:
            self.governor.audit.append("action.failed", self.agent_id, {"digest": v.action_digest, "result": f"{type(e).__name__}: {e}"})
            raise
        self.governor.audit.append("action.executed", self.agent_id, {"digest": v.action_digest, "result": str(res)[:2000]})
        return res


__all__ = ["BUSES", "BusError", "publish_scope", "normalize_destination", "BusGate"]
