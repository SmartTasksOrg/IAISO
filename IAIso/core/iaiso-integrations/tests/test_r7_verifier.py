"""Round 7: findings of the independent release verifier (battle 2). Each test failed on 8962ffa (STAPP-IAISO-R7-RELEASE)."""
import asyncio
import json
import time
import zipfile

import pytest

from agent_conformance import CALLS, make_gate
from iaiso_integrations.cnc.mtconnect import UnsafeXML, safe_parse
from iaiso_integrations.cnc.program import ProgramRules, check_program
from iaiso_integrations.core import Action, ApprovalBroker, Decision
from iaiso_integrations.core.approvals import ApprovalError
from iaiso_integrations.ot import ConduitGateway, Reading, TagPolicy


def _flagged(src: str, dialect="auto"):
    r = check_program(src.encode(), ProgramRules(), dialect=dialect)
    return bool(r.denials or r.escalations), r


# ------------------------------------------------------------------ CNC-D08 (verifier F1, F6)
def test_cnc_d08_begin_pgm_in_a_comment_does_not_switch_dialect():
    src = "(BEGIN PGM X MM)\nG90 G21\nG0 X9999 Y0 Z-9999\nM3 S99999\nG1 X0 F4000\n"
    r = check_program(src.encode())
    assert r.dialect == "iso" and r.denials
    assert check_program(b"; BEGIN PGM\nG0 X9999\n").denials


@pytest.mark.parametrize("src", [
    "G90 G21 G17\nG0 X0 Y0\nG2 X0 Y0 I0 J-400 F100\n",          # full circle reaching Y-800
    "G90 G21\nG51 X0 Y0 P10000\nG0 X400\n",                      # scaling
    "G90 G21\nG68 X0 Y0 R45\nG0 X450\n",                         # rotation
    "G90 G21\nG52 X400\nG0 X400\n",                              # local shift
    "G90 G21\nG59\nG0 X400\n",                                   # another work offset
    "G90 G21\nG95 F5\nS10000 M3\nG1 X10\n",                      # feed per revolution
    "G90 G21\nG96 S11000\n",                                     # constant surface speed
    "G90 G21\nG93 G1 X10 F0.1\n",                                # inverse time
    "G90 G21\nG65 P9000 A1\n",                                   # macro call
    "G90 G21\nN1 G0 X1\nGOTO1\n",                                # control flow
    "G90 G21\nG0 X0;X9999\n",                                    # ';' as end of block
    "G90 G21\nG28 U0 W0\n",                                      # lathe incremental
    "G90 G21\nG0 X1E4\n",                                        # exponent
])
def test_cnc_d08_iso_constructs_are_denied_or_escalated(src):
    assert _flagged(src)[0], src


@pytest.mark.parametrize("src", [
    "0 BEGIN PGM T MM\n1 Q1 = +9999\n2 L X+Q1 FMAX\n3 END PGM T MM\n",
    "0 BEGIN PGM T MM\n1 FN 0: Q1 = +9999\n3 END PGM T MM\n",
    "0 BEGIN PGM T MM\n1 CYCL DEF 7.0 DATUM SHIFT\n2 CYCL DEF 7.1 X+900\n3 L X+0 FMAX\n4 END PGM T MM\n",
    "0 BEGIN PGM T MM\n1 TRANS DATUM AXIS X+900\n2 END PGM T MM\n",
    "0 BEGIN PGM T MM\n1 CC X+0 Y+0\n2 LP PR+9999 PA+0\n3 END PGM T MM\n",
    "0 BEGIN PGM T MM\n1 TOOL CALL 1 Z SQ5\n2 END PGM T MM\n",
    "0 BEGIN PGM T MM\n1 G0 X9999\n2 END PGM T MM\n",
])
def test_cnc_d08_klartext_constructs_are_escalated(src):
    flagged, r = _flagged(src)
    assert r.dialect == "heidenhain" and flagged, src


def test_cnc_d08_good_programs_stay_clean():
    from pathlib import Path
    for f in ("good.nc", "good.h"):
        r = check_program((Path(__file__).parent / "fixtures/programs" / f).read_bytes())
        assert not r.denials and not r.escalations, (f, r)
    assert not _flagged("G90 G21 G17 G54\nG0 X0 Y0\nG2 X20 Y0 I10 J0 F500\n")[0]


# ------------------------------------------------------------------ OT-D10 (F2): written value is the checked value
def test_ot_d10_modbus_refuses_values_it_cannot_represent():
    from iaiso_integrations.ot.adapters.modbus import ModbusAdapter, Register
    a = ModbusAdapter("127.0.0.1", 1, {"t": Register(address=1, scale=0.1)})
    assert a.validate("t", 47.46) and "not representable" in a.validate("t", 47.46)
    assert a.validate("t", 47.4) is None
    b = ModbusAdapter("127.0.0.1", 1, {"t": Register(address=1, scale=10.0)})
    assert b.validate("t", 55) is not None and b.validate("t", 50) is None


# ------------------------------------------------------------------ AG-D06 (F3): Claude hook fails closed
async def test_ag_d06_malformed_approval_denies_and_matcher_blocks_on_failure(keys, tmp_path):
    pytest.importorskip("claude_agent_sdk")
    from iaiso_integrations.agents.claude_agent_sdk import iaiso_hooks, pre_tool_use
    gate = make_gate(keys, tmp_path)
    pre = pre_tool_use(gate)
    for bad in (["z"], {"a": 1}, 7):
        out = await pre({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                         "tool_input": {"command": "rm -rf /", "iaiso_approval": bad}, "session_id": "s"}, "u", None)
        assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert iaiso_hooks(gate)["PreToolUse"][0].on_failure == "block"


async def test_ag_d06_hook_denies_when_a_check_raises(keys, tmp_path):
    pytest.importorskip("claude_agent_sdk")
    from iaiso_integrations.agents.claude_agent_sdk import pre_tool_use
    gate = make_gate(keys, tmp_path)

    def boom(action):
        raise RuntimeError("check crashed")
    gate.governor.checks.append(boom)
    out = await pre_tool_use(gate)({"hook_event_name": "PreToolUse", "tool_name": "add", "tool_input": {"a": 1, "b": 2},
                                    "session_id": "s"}, "u", None)
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


# ------------------------------------------------------------------ OT-D11 (F5): revocation and second approver
def test_ot_d11_reject_after_approve_revokes_and_approver_cannot_be_overwritten():
    b = ApprovalBroker(60)
    r = b.request("d" * 64, "agent-1", {})
    b.approve(r.id, "alice")
    with pytest.raises(ApprovalError):
        b.approve(r.id, "mallory")
    assert b.get(r.id).approved_by == "alice"
    b.reject(r.id, "bob")
    with pytest.raises(ApprovalError, match="revoked"):
        b.peek(r.id, "d" * 64)
    with pytest.raises(ApprovalError):
        b.peek(["x"], "d" * 64)


# ------------------------------------------------------------------ OT-D12 (F8)
@pytest.mark.parametrize("field", ["max_step", "max_rate_per_s", "approval_step"])
def test_ot_d12_policy_limits_must_be_finite(field):
    with pytest.raises(ValueError):
        TagPolicy(0, 100, **{field: float("nan")})
    with pytest.raises(ValueError):
        TagPolicy(0, 100, **{field: 0})


class TwoTags:
    label = "simulated"

    def __init__(self):
        self.v, self.writes = {"A": 10.0, "B": float("nan")}, []

    async def read(self, tag):
        return Reading(tag, self.v[tag], None, time.monotonic(), self.label)

    async def write(self, tag, value):
        self.writes.append((tag, value))

    def validate(self, tag, value):
        return None

    async def close(self):
        pass


async def test_ot_d12_a_faulty_tag_blocks_writes_on_its_site(make_gov, keys):
    plant = TwoTags()
    g = make_gov(escalation_threshold=0.98, release_threshold=0.99, tool_coefficient=0.01)
    gw = ConduitGateway(plant, "s1", {"A": TagPolicy(0, 100, max_step=5), "B": TagPolicy(0, 100)}, g, allow_writes=True)
    tok = keys[0].issue("agent-1", ["ot.write.s1"], execution_id="exec-1").token
    plant.v["B"] = 50.0
    await gw.refresh()                     # B was fine a moment ago: its signal is fresh, not stale
    plant.v["B"] = float("nan")            # now B's sensor faults; before max_age_s A must still be refused
    r = await gw.propose_write("agent-1", "A", 12, token=tok)
    assert not r.written and plant.writes == [] and "incomplete" in r.verdict.reason
    plant.v["B"] = 50.0
    assert (await gw.propose_write("agent-1", "A", 12, token=tok)).written


# ------------------------------------------------------------------ CNC-D09 (F9)
def test_cnc_d09_encoding_declared_after_padding_and_non_utf8_refused():
    koi = ('<?xml version="1.0"' + " " * 600 + 'encoding="koi8-r"?><a>ж</a>').encode("koi8-r")
    with pytest.raises(UnsafeXML):
        safe_parse(koi)
    with pytest.raises(UnsafeXML):
        safe_parse(b'<?xml version="1.0" encoding="utf-7"?><a/>')
    with pytest.raises(UnsafeXML):
        safe_parse(b'<?xml version="1.0"' + b" " * 2000 + b'?><a/>')


# ------------------------------------------------------------------ AG-D08 (F10)
async def test_ag_d08_mcp_name_collisions_are_not_exposed(keys, tmp_path):
    pytest.importorskip("mcp")
    from mcp.server.fastmcp import FastMCP
    from mcp.shared.memory import create_connected_server_and_client_session as connect
    from iaiso_integrations.agents.mcp_gateway import build_gateway
    gate = make_gate(keys, tmp_path)
    a, b = FastMCP("a"), FastMCP("a_")

    def _status() -> str:
        """status of a"""
        return "a"

    def status() -> str:
        """status of a_"""
        return "a_"
    a.tool(name="_status")(_status)
    b.tool(name="status")(status)
    async with connect(a._mcp_server) as ua, connect(b._mcp_server) as ub:
        async with connect(build_gateway({"a": ua, "a_": ub}, gate)) as client:
            names = [t.name for t in (await client.list_tools()).tools]
    assert "a___status" not in names
    assert any(e["kind"] == "tool.name_collision" for e in gate.governor.audit.events)


# ------------------------------------------------------------------ AG-D09 (F11)
def test_ag_d09_langchain_dict_schema_gets_the_approval_field(keys, tmp_path):
    pytest.importorskip("langchain_core")
    from langchain_core.tools import StructuredTool
    from iaiso_integrations.agents.langgraph import govern_tools
    gate = make_gate(keys, tmp_path)
    t = StructuredTool.from_function(func=lambda **kw: kw, name="add", description="d",
                                     args_schema={"type": "object", "properties": {"a": {"type": "integer"}}})
    g = govern_tools([t], gate)[0]
    assert "iaiso_approval" in json.dumps(g.args_schema if isinstance(g.args_schema, dict) else g.args_schema.model_json_schema())


# ------------------------------------------------------------------ KIT-D01 (F7)
def test_kit_d01_bundle_redacts_credentials_ipv6_names_and_refuses_keys(tmp_path):
    from iaiso_integrations.kits.bundle import bundle
    d = tmp_path / "iaiso-ot-kit-results"
    d.mkdir()
    pw = "S3cret" + "Pw"
    (d / "browse.json").write_text(json.dumps({"url": f"opc.tcp://admin:{pw}@plc-hall-3.corp.example:4840"}))
    (d / "notes.txt").write_text("peer is 10.20.4.17.\nv6 fd12:3456:789a::17\nOPC_PASSWORD=hunter2\n"
                                 "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJhIn0.c2lnbmF0dXJl\n"
                                 "aws " + "AKIA" + "IOSFODNN7EXAMPLE\ntime 12:30:45\n")
    (d / "10.20.4.17-plc-hall-3.log").write_text("x\n")
    (d / "client_key.der").write_bytes(bytes.fromhex("308204be020100300d06092a864886f70d0101010500"))
    (d / "putty.ppk").write_text("PuTTY-User-Key-File-3: ssh-ed25519\n")
    (d / "log16.txt").write_bytes("host 10.20.4.17 user jsmith".encode("utf-16"))
    (d / "blob.bin").write_bytes(b"\x00\x01\x02plc-hall-3")
    r = bundle(str(d), ["plc-hall-3.corp.example"])
    with zipfile.ZipFile(r["zip"]) as z:
        names = z.namelist()
        blob = b"".join(z.read(n) for n in names) + "".join(names).encode()
    for s in [pw, "admin:", "10.20.4.17", "fd12:3456:789a::17", "hunter2", "eyJhbGciOiJIUzI1NiJ9", "AKIAIOSFODNN7EXAMPLE",
              "plc-hall-3", "PuTTY-User-Key"]:
        assert s.encode() not in blob and s.encode("utf-16-le") not in blob, s
    assert bytes.fromhex("308204be") not in blob and not any(n.endswith(("blob.bin", ".der", ".ppk")) for n in names)
    assert b"12:30:45" in blob
