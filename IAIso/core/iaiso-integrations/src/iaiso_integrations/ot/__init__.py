"""OT/SCADA conduit gateway (IEC 62443 conduit between an AI zone and a control zone).

The gateway is the AI's only write path into the control system. Writes need a consent scope
ot.write.<site>.<tag>, pass per-tag bounds, step and rate limits, add pressure, escalate to an operator, and stop
when the governor releases; the plant keeps running on its own automation. Reads leave OT by one-way push.
IAIso is not a safety function: interlocks and safety instrumented systems stay outside it."""
from .gateway import ConduitGateway, TagPolicy, WriteResult
from .publisher import OneWayPublisher
from .adapters.base import PlantAdapter, Reading

__all__ = ["ConduitGateway", "TagPolicy", "WriteResult", "OneWayPublisher", "PlantAdapter", "Reading"]
