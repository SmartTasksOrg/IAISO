"""CNC gates CNC1 (readers, hardened XML) and CNC2 (governed upload) against simulated machines."""
import asyncio
import hashlib
import json
import os

import pytest

from iaiso_integrations.cnc import GovernedUploader, LocalDirectoryTransport, MTConnectReader, ProgramRules, check_program, parse_streams
from iaiso_integrations.cnc.mtconnect import UnsafeXML, machine_state, safe_parse
from iaiso_integrations.cnc.sim import SimMachine, mtconnect_agent
from iaiso_integrations.core import Decision, load_profile, verify_chain
from conftest import free_port

FX = os.path.join(os.path.dirname(__file__), "fixtures", "programs")
rd = lambda n: open(os.path.join(FX, n), "rb").read()


# ---------------------------------------------------------------- program checks
def test_good_programs_pass_both_dialects():
    for n, d in (("good.nc", "iso"), ("good.h", "heidenhain")):
        r = check_program(rd(n))
        assert r.dialect == d and r.ok and not r.escalations, (n, r.denials, r.escalations)
        assert r.stats["max_spindle"] in (8000.0, 6000.0) and r.stats["moves"] >= 3


def test_bad_iso_program_findings():
    r = check_program(rd("bad.nc"))
    text = " | ".join(r.denials)
    for needle in ("forbidden code G10", "macro variable write", "X900 outside", "feed F9000", "spindle S20000"):
        assert needle in text, (needle, r.denials)
    assert any("M98" in e for e in r.escalations) and any("G91" in e for e in r.escalations)
    assert r.risk == 1.0


def test_bad_klartext_program_findings():
    r = check_program(rd("bad.h"))
    text = " | ".join(r.denials)
    for needle in ("forbidden function FN 17", "X900 outside", "feed F9999", "spindle S30000"):
        assert needle in text, (needle, r.denials)
    assert any("IX" in e for e in r.escalations) and any("CALL PGM" in e for e in r.escalations)


def test_non_ascii_nul_and_oversize_refused():
    assert not check_program(b"G01 X1\x00").ok
    assert not check_program("G01 X1 ÄÖ".encode()).ok
    assert not check_program(b"G00 X0\n" * 400_000).ok


# ---------------------------------------------------------------- MTConnect
def test_mtconnect_reader_and_state():
    m, port = SimMachine(execution="ACTIVE", spindle_rpm=6000, load_pct=35, fault=True), free_port()
    with mtconnect_agent(m, port):
        st = MTConnectReader(f"http://127.0.0.1:{port}", label="simulated").state()
    assert st["Execution"] == "ACTIVE" and st["Program"] == "O1000" and st["RotaryVelocity"] == "6000"
    assert st["faults"] == ["path:path_cond"] and st["label"] == "simulated"


def test_mtconnect_xml_bombs_and_wrong_documents_refused():
    bomb = b'<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;">]><MTConnectStreams>&b;</MTConnectStreams>'
    with pytest.raises(UnsafeXML):
        parse_streams(bomb)
    with pytest.raises(UnsafeXML):
        safe_parse(b'<x><!ENTITY e SYSTEM "file:///etc/passwd"></x>')
    with pytest.raises(ValueError):
        parse_streams(b"<MTConnectDevices/>")
    with pytest.raises(ValueError):
        MTConnectReader("file:///etc/passwd")


# ---------------------------------------------------------------- governed upload
@pytest.fixture
def uploader(make_gov, tmp_path):
    def mk(allow_send=True, state=None, require_hash=False, **cfg):
        g = make_gov(**cfg)
        drop = tmp_path / "share"
        drop.mkdir(exist_ok=True)
        up = GovernedUploader(g, LocalDirectoryTransport(str(drop)), "VMC1", ProgramRules(), state=state,
                              require_program_hash_in_token=require_hash, allow_send=allow_send)
        return g, up, drop
    return mk


async def test_good_program_uploaded_byte_for_byte(uploader, keys):
    g, up, drop = uploader()
    tok = keys[0].issue("agent-1", ["cnc.upload.VMC1"], execution_id="exec-1").token
    data = rd("good.h")
    r = await up.propose_upload("agent-1", "POCKET.h", data, token=tok)
    assert r.sent and r.verdict.decision == Decision.ALLOW
    assert (drop / "POCKET.h").read_bytes() == data and r.sha256 == hashlib.sha256(data).hexdigest()


async def test_upload_audit_records_hash_and_location(uploader, keys):
    g, up, drop = uploader()
    tok = keys[0].issue("agent-1", ["cnc.upload.VMC1"], execution_id="exec-1").token
    r = await up.propose_upload("agent-1", "P1.nc", rd("good.nc"), token=tok)
    recs = [json.loads(l) for l in open(g.audit.path)]
    ex = [x for x in recs if x["kind"] == "action.executed"][-1]
    assert ex["data"]["sha256"] == r.sha256 and ex["data"]["location"].endswith("P1.nc") and verify_chain(g.audit.path)[0]


async def test_bad_program_denied_and_not_sent(uploader, keys):
    g, up, drop = uploader(tool_coefficient=0.01)
    tok = keys[0].issue("agent-1", ["cnc.upload.VMC1"], execution_id="exec-1").token
    r = await up.propose_upload("agent-1", "BAD.h", rd("bad.h"), token=tok)
    assert r.verdict.decision == Decision.DENY and not r.sent and not (drop / "BAD.h").exists()
    assert "FN 17" in r.verdict.reason


async def test_escalation_on_calls_and_approval_bound_to_hash(uploader, keys):
    g, up, drop = uploader(tool_coefficient=0.01)
    tok = keys[0].issue("agent-1", ["cnc.upload.VMC1"], execution_id="exec-1").token
    prog = b"O2000\nG90\nG00 X0 Y0\nM98 P3000\nM30\n"
    r = await up.propose_upload("agent-1", "CALLER.nc", prog, token=tok)
    assert r.verdict.decision == Decision.ESCALATE and "M98" in r.verdict.reason and not r.sent
    g.approvals.approve(r.verdict.approval_id, "setter-max")
    swapped = await up.propose_upload("agent-1", "CALLER.nc", prog.replace(b"X0", b"X1"), token=tok, approval=r.verdict.approval_id)
    assert not swapped.sent and swapped.verdict.decision != Decision.ALLOW      # approval is for the original bytes only
    ok = await up.propose_upload("agent-1", "CALLER.nc", prog, token=tok, approval=r.verdict.approval_id)
    assert ok.sent and (drop / "CALLER.nc").read_bytes() == prog


async def test_token_bound_to_program_hash(uploader, keys):
    g, up, drop = uploader(require_hash=True, tool_coefficient=0.01)
    data = rd("good.nc")
    h = hashlib.sha256(data).hexdigest()
    other = keys[0].issue("agent-1", ["cnc.upload.VMC1"], execution_id="exec-1", metadata={"program_sha256": "0" * 64}).token
    assert "not bound" in (await up.propose_upload("agent-1", "P.nc", data, token=other)).verdict.reason
    bound = keys[0].issue("agent-1", ["cnc.upload.VMC1"], execution_id="exec-1", metadata={"program_sha256": h}).token
    assert (await up.propose_upload("agent-1", "P.nc", data, token=bound)).sent


async def test_names_cannot_be_paths_and_no_overwrite(uploader, keys):
    g, up, drop = uploader(tool_coefficient=0.01)
    tok = keys[0].issue("agent-1", ["cnc.upload.VMC1"], execution_id="exec-1").token
    for bad in ("../x.nc", "/etc/x", "a/b.nc", ".hidden", "x" * 80):
        assert (await up.propose_upload("agent-1", bad, rd("good.nc"), token=tok)).verdict.decision == Decision.DENY
    assert (await up.propose_upload("agent-1", "SAME.nc", rd("good.nc"), token=tok)).sent
    with pytest.raises(FileExistsError):
        await up.propose_upload("agent-1", "SAME.nc", rd("good.h"), token=tok)


async def test_running_program_is_not_replaced(uploader, keys):
    g, up, drop = uploader(state=lambda: {"Execution": "ACTIVE", "ActiveProgram": "RUNNING.nc"}, tool_coefficient=0.01)
    tok = keys[0].issue("agent-1", ["cnc.upload.VMC1"], execution_id="exec-1").token
    r = await up.propose_upload("agent-1", "RUNNING.nc", rd("good.nc"), token=tok)
    assert r.verdict.decision == Decision.DENY and "running" in r.verdict.reason
    assert (await up.propose_upload("agent-1", "NEXT.nc", rd("good.nc"), token=tok)).sent


async def test_dry_run_default_and_bytes_type_enforced(make_gov, tmp_path):
    g = make_gov(verifier=False)
    up = GovernedUploader(g, LocalDirectoryTransport(str(tmp_path)), "VMC1")
    r = await up.propose_upload("agent-1", "P.nc", rd("good.nc"))
    assert r.dry_run and not r.sent and os.listdir(tmp_path) == [os.path.basename(g.audit.path)]
    with pytest.raises(TypeError):
        await up.propose_upload("agent-1", "P.nc", "G00 X0")


def test_uploader_never_starts_programs():
    import iaiso_integrations.cnc.upload as u
    import iaiso_integrations.cnc.machinetool as mt
    src = open(u.__file__).read() + open(mt.__file__).read()
    for word in ("Start", "Select", "Activate", "CycleStart"):
        assert f'"{word}' not in src                       # no method call that selects or starts a program


def test_zero_return_pattern_has_no_catastrophic_backtracking():
    """CodeQL py/redos (PR #65): 'A' + '0A' * n + '!' took ~1 s at n=22 and doubled per repetition."""
    import subprocess
    import sys
    code = ("from iaiso_integrations.cnc.program import _ISO_ZERO_RETURN as R\n"
            "assert not R.match('A' + '0A' * 40 + '!')\n"
            "assert R.match('X0 Y0. Z-0.0 U+.0 W') and R.match('') and not R.match('X0.5')\n")
    subprocess.run([sys.executable, "-c", code], timeout=10, check=True, env=dict(os.environ))


def test_machinery_profile_loads():
    p = load_profile("cnc/eu-machinery-regulation-2023-1230")
    assert p.status == "draft" and len(p.evidence) == 4
