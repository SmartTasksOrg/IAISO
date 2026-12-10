"""MTConnect reader (read-only by design: MTConnect has no write path). Parses an agent's /current streams.

XML hardening (B2-R08): documents with a DOCTYPE or ENTITY declaration are refused before parsing, so entity
expansion and external entities never reach the parser; size is capped. Only http(s) URLs are fetched."""
from __future__ import annotations

import re
import time
import urllib.request
from dataclasses import dataclass
from xml.etree import ElementTree as ET

MAX_XML_BYTES = 8_000_000


class UnsafeXML(ValueError):
    pass


_ALLOWED_ENC = {"utf-8", "utf8", "us-ascii", "ascii"}


def safe_parse(data: bytes) -> ET.Element:
    if len(data) > MAX_XML_BYTES:
        raise UnsafeXML("document too large")
    # CNC-D06: the DTD check below reads ASCII bytes, so the document must be UTF-8 (or ASCII). UTF-16/32 (BOM or NUL
    # bytes) and any other declared encoding would carry a DOCTYPE past it.
    if b"\x00" in data or data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        raise UnsafeXML("only UTF-8 documents are accepted")
    try:                          # CNC-D09: the whole document must be UTF-8, whatever it declares
        data.decode("utf-8")
    except UnicodeDecodeError:
        raise UnsafeXML("only UTF-8 documents are accepted (not valid UTF-8)") from None
    head = data.lstrip(b"\xef\xbb\xbf").lstrip()
    if head.startswith(b"<?xml"):
        end = head.find(b"?>")
        if end < 0 or end > 1024:
            raise UnsafeXML("XML declaration missing its end or longer than 1024 bytes")
        m = re.search(rb"\bencoding\s*=\s*[\"']([A-Za-z0-9._-]+)", head[:end])
        if m and m.group(1).decode("ascii").lower() not in _ALLOWED_ENC:
            raise UnsafeXML(f"only UTF-8 documents are accepted (declared {m.group(1).decode('ascii')})")
    up = data.upper()             # CNC-D03: the whole document, not a prefix (comments can pad a DOCTYPE past any prefix)
    if b"<!DOCTYPE" in up or b"<!ENTITY" in up:
        raise UnsafeXML("DTDs and entity declarations are refused")
    try:
        return ET.fromstring(data)
    except ValueError as e:       # CNC-D09: e.g. "multi-byte encodings are not supported" is not a ParseError
        if isinstance(e, ET.ParseError):
            raise
        raise UnsafeXML(f"refused: {e}") from None


@dataclass(frozen=True)
class Observation:
    data_item_id: str
    name: str | None
    type: str            # element local name, e.g. Execution, SpindleSpeed, Load
    value: str
    timestamp: str | None
    component: str | None
    category: str        # Samples | Events | Condition


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_streams(data: bytes) -> list[Observation]:
    root = safe_parse(data)
    if _local(root.tag) != "MTConnectStreams":
        raise ValueError(f"not an MTConnectStreams document ({_local(root.tag)})")
    out = []
    for cs in root.iter():
        if _local(cs.tag) != "ComponentStream":
            continue
        comp = cs.get("name") or cs.get("component")
        for cat in cs:
            c = _local(cat.tag)
            if c not in ("Samples", "Events", "Condition"):
                continue
            for ob in cat:
                did = ob.get("dataItemId")
                if not did:
                    continue
                t = _local(ob.tag)
                v = (ob.text or "").strip() if c != "Condition" else t     # Condition: Normal | Warning | Fault | Unavailable
                typ = (ob.get("type") or t) if c == "Condition" else t
                out.append(Observation(did, ob.get("name"), typ, v,
                                       ob.get("timestamp"), comp, c))
    return out


STATE_TYPES = ("Execution", "ControllerMode", "EmergencyStop", "Program", "SpindleSpeed", "RotaryVelocity", "Load",
               "PathFeedrateOverride", "RotaryVelocityOverride")


def machine_state(obs: list[Observation]) -> dict:
    """First observation of each well-known type, plus any Fault conditions. Values are strings as the agent sent them."""
    st: dict = {}
    for o in obs:
        if o.type in STATE_TYPES and o.type not in st:
            st[o.type] = o.value
    st["faults"] = [f"{o.component}:{o.name or o.data_item_id}" for o in obs if o.category == "Condition" and o.value == "Fault"]
    return st


class MTConnectReader:
    def __init__(self, base_url: str, timeout: float = 5.0, label: str = "measured"):
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("MTConnect agent URL must be http(s)")
        self.base, self.timeout, self.label = base_url.rstrip("/"), timeout, label

    def current(self) -> tuple[list[Observation], float]:
        with urllib.request.urlopen(f"{self.base}/current", timeout=self.timeout) as r:   # noqa: S310 (scheme checked)
            data = r.read(MAX_XML_BYTES + 1)
        return parse_streams(data), time.monotonic()

    def state(self) -> dict:
        obs, at = self.current()
        return {**machine_state(obs), "label": self.label, "read_at": at}
