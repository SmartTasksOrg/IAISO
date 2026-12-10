"""Round 6 hardening (battle 2): parser fuzzing (hypothesis), concurrency, secret leakage, fail-closed plant readings.
The CNC-D06 and OT-D08 tests failed on the round 5 tree; the rest are new coverage."""
import threading
import time
from xml.etree import ElementTree as ET

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from iaiso_integrations.cnc.mtconnect import UnsafeXML, parse_streams, safe_parse
from iaiso_integrations.cnc.program import ProgramRules, check_program
from iaiso_integrations.core import Action, Decision
from iaiso_integrations.core.audit import verify_chain
from iaiso_integrations.ot import ConduitGateway, Reading, TagPolicy

FUZZ = settings(max_examples=400, deadline=None, suppress_health_check=[HealthCheck.too_slow])
BOMB = '<?xml version="1.0" encoding="{enc}"?><!DOCTYPE r [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]><MTConnectStreams>&b;</MTConnectStreams>'


# ------------------------------------------------------------------ CNC-D06: the DTD guard must not depend on the encoding
@pytest.mark.parametrize("enc,codec", [("UTF-16", "utf-16"), ("UTF-16LE", "utf-16-le"), ("UTF-16BE", "utf-16-be"),
                                       ("UTF-32", "utf-32")])
def test_cnc_d06_dtd_refused_in_any_encoding(enc, codec):
    data = BOMB.format(enc=enc).encode(codec)
    with pytest.raises(UnsafeXML):
        safe_parse(data)


def test_cnc_d06_ebcdic_and_unknown_encodings_refused():
    with pytest.raises(UnsafeXML):
        safe_parse(b'<?xml version="1.0" encoding="cp037"?>' + "<a/>".encode("cp037"))


def test_utf8_documents_still_parse():
    assert safe_parse(b'<?xml version="1.0" encoding="UTF-8"?><a x="\xc3\xa9"/>').get("x") == "é"
    assert safe_parse(b"\xef\xbb\xbf<a/>").tag == "a"
    assert safe_parse(b'<?xml version="1.0"?><a/>').tag == "a"


@FUZZ
@given(st.binary(max_size=4096))
def test_fuzz_safe_parse_bytes(data):
    try:
        safe_parse(data)
    except (UnsafeXML, ET.ParseError):
        pass


@FUZZ
@given(st.lists(st.tuples(st.sampled_from(["Samples", "Events", "Condition", "Other"]),
                          st.sampled_from(["Execution", "SpindleSpeed", "Load", "Normal", "Fault"]),
                          st.text(max_size=8), st.text(max_size=12)), max_size=12))
def test_fuzz_parse_streams_structured(items):
    from xml.sax.saxutils import quoteattr, escape
    body = "".join(f"<{c}><{t} dataItemId={quoteattr(i or 'x')}>{escape(v)}</{t}></{c}>" for c, t, i, v in items)
    doc = f'<MTConnectStreams xmlns="urn:mtconnect.org:MTConnectStreams:2.0"><Streams><DeviceStream><ComponentStream name="c">{body}</ComponentStream></DeviceStream></Streams></MTConnectStreams>'
    try:
        obs = parse_streams(doc.encode("utf-8"))
    except (UnsafeXML, ET.ParseError):
        return       # text with characters XML 1.0 forbids
    assert all(o.category in ("Samples", "Events", "Condition") for o in obs)


@FUZZ
@given(st.binary(max_size=4096))
def test_fuzz_check_program_bytes(data):
    rep = check_program(data, ProgramRules())
    assert isinstance(rep.ok, bool)


GCODE = st.lists(st.tuples(st.sampled_from(["G0", "G1", "G2", "G20", "G21", "G53", "G90", "G91", "M3", "M30", "M98", "S", "F", "T", ""]),
                           st.lists(st.tuples(st.sampled_from("XYZABCIJKFSRP"),
                                              st.one_of(st.integers(-10**9, 10**9).map(str),
                                                        st.floats(allow_nan=True, allow_infinity=True).map(repr),
                                                        st.sampled_from(["", "-", ".", "1e999", "nan", "inf", "--1", "1.2.3"]))),
                                    max_size=5)), max_size=40)


@FUZZ
@given(GCODE)
def test_fuzz_check_program_gcode(lines):
    text = "\n".join(c + "".join(f" {a}{v}" for a, v in words) for c, words in lines)
    rep = check_program(text.encode(), ProgramRules(), dialect="iso")
    assert isinstance(rep.ok, bool)
    # a non-numeric coordinate, feed or spindle value (inf, nan, expression) must be denied or escalated, never skipped
    # (G-code has no exponent notation: "X1e999" reads as X1 E999, which is what a controller sees too)
    if any(a in "XYZABCFS" and v.lower().lstrip("-+") in ("nan", "inf", "", "-", ".") for _, words in lines for a, v in words):
        assert not rep.ok or rep.escalations


# ------------------------------------------------------------------ Modbus encoding
@FUZZ
@given(st.floats(allow_nan=True, allow_infinity=True), st.sampled_from([0.1, 1.0, 0.01, -0.5]), st.booleans())
def test_fuzz_modbus_validate(value, scale, signed):
    from iaiso_integrations.ot.adapters.modbus import ModbusAdapter, Register
    a = ModbusAdapter("127.0.0.1", 1, {"t": Register(address=1, scale=scale, signed=signed)})
    why = a.validate("t", value)
    if why is None:
        raw = a._raw("t", value)
        assert 0 <= raw <= 65535
        back = (raw - 65536 if signed and raw > 32767 else raw) * scale
        assert abs(back - value) <= 1e-9 * max(1.0, abs(value))     # OT-D10: exactly representable or refused


# ------------------------------------------------------------------ OT-D08: a non-finite plant reading fails closed
class NanPlant:
    label = "simulated"

    def __init__(self):
        self.v = {"Pump": float("nan")}
        self.writes = []

    async def read(self, tag):
        return Reading(tag, self.v[tag], None, time.monotonic(), self.label)

    async def write(self, tag, value):
        self.writes.append((tag, value))

    def validate(self, tag, value):
        return None

    async def close(self):
        pass


async def test_ot_d08_nan_reading_does_not_disable_step_limits(make_gov, keys):
    plant = NanPlant()
    g = make_gov(escalation_threshold=0.98, release_threshold=0.99, tool_coefficient=0.01)
    gw = ConduitGateway(plant, "site1", {"Pump": TagPolicy(0, 80, max_step=5, approval_step=2)}, g, allow_writes=True)
    tok = keys[0].issue("agent-1", ["ot.write.site1"], execution_id="exec-1").token
    try:
        r = await gw.propose_write("agent-1", "Pump", 79, token=tok)
        written, dec = r.written, r.verdict.decision
    except Exception as e:          # a crash is also a failure of the gate: it must refuse cleanly
        pytest.fail(f"gateway raised {type(e).__name__}: {e}")
    assert not written and dec != Decision.ALLOW and plant.writes == []


# ------------------------------------------------------------------ concurrency
def test_approval_used_once_under_thread_race(keys, tmp_path):
    from agent_conformance import make_gate
    gate = make_gate(keys, tmp_path)
    v = gate.evaluate("transfer", {"amount": 10})
    assert v.decision == Decision.ESCALATE
    gate.governor.approvals.approve(v.approval_id, "cfo-anna")
    results, barrier = [], threading.Barrier(16)

    def go():
        barrier.wait()
        results.append(gate.evaluate("transfer", {"amount": 10, "iaiso_approval": v.approval_id}).decision)
    ts = [threading.Thread(target=go) for _ in range(16)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert results.count(Decision.ALLOW) == 1


def test_audit_chain_intact_under_concurrent_writers(keys, tmp_path):
    from agent_conformance import make_gate
    gate = make_gate(keys, tmp_path)

    def go(i):
        for j in range(25):
            gate.evaluate("add", {"a": i, "b": j})
    ts = [threading.Thread(target=go, args=(i,)) for i in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    ok, n, why = verify_chain(str(tmp_path / "audit.jsonl"))
    assert ok, why
    assert n >= 8 * 25


# ------------------------------------------------------------------ secrets
def test_consent_token_never_reaches_the_audit_or_the_model(keys, tmp_path):
    from agent_conformance import make_gate
    gate = make_gate(keys, tmp_path)
    tok = gate.token()
    texts = [gate.refusal_text(gate.evaluate(n, a)) for n, a in (("delete_all", {"path": "/"}), ("transfer", {"amount": 1}))]
    gate.evaluate("add", {"a": 1, "b": 2})
    audit = (tmp_path / "audit.jsonl").read_text()
    for part in tok.split("."):
        assert part not in audit
        assert all(part not in t for t in texts)
