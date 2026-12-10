"""Round 7, second verifier pass (battle 2). Each test failed on b1057c4 (STAPP-IAISO-INT-R7-VERIFIER-FIXES)."""
import json
import os
import zipfile

import pytest

from agent_conformance import make_gate
from iaiso_integrations.agents import tool_scope
from iaiso_integrations.cnc.program import ProgramRules, check_program
from iaiso_integrations.core import ApprovalBroker
from iaiso_integrations.core.approvals import ApprovalError

H = "G90 G21 G17 G54\nG0 X0 Y0 Z10\n"


def _flagged(src, **kw):
    r = check_program(src.encode(), ProgramRules(**kw))
    return bool(r.denials or r.escalations), r


# ------------------------------------------------------------------ CNC-D10 (N1)
@pytest.mark.parametrize("src", [
    H + "G2 I0 J-400 F100\n",                                      # full circle, I/J only
    H + "G2 X0 Y0 I0 J-1 F100\nI0 J-400\n",                         # modal arc, I/J-only line
    "G90 G21 G17 G54\nG0 X300 Y0 Z10\nG90.1\nG2 X300 Y0 I-300 J0 F100\n",
    H + "G2 X0 Y0 I#500 J0 F100\n",
    "G90 G21 G54\nG0 X-100 Y0\nG2 X100 Y0 R#500 F100\n",
    H + "G16\nG0 X390 Y90\n",
    H + "G12 I450 F100\n",
    H + "G59.1\nG0 X400\n",
    H + "G92.3\nG0 X400\n",
    H + "M3 S10000\nG33 Z-10 K5\n",
    H + "M3 S10000\nG32 Z-10 F5\n",
    H + "G#500 X400\n",
    H + "G28 X0 Y0\nG2 X0 Y0 I0 J-1 F100\n",
    "0 BEGIN PGM T MM\n1 L X+0 Y+0 R0 FMAX\n2 APPR LT X+9999 Y+0 LEN 15 RR F100\n3 END PGM T MM\n",
    "0 BEGIN PGM T MM\n1 L X+0 Y+0 R0 FMAX\n2 DEP LT LEN 9999 F100\n3 END PGM T MM\n",
    "0 BEGIN PGM T MM\n1 L X+0 Y+0 R0 FMAX\n2 CC X+0 Y-400\n3 C X+0 Y+0 DR-\n4 END PGM T MM\n",
    "0 BEGIN PGM T MM\n1 L X-100 Y+0 R0 FMAX\n2 CR X+100 Y+0 R-9999 DR+\n3 END PGM T MM\n",
    "0 BEGIN PGM T MM\n1 X9999 Z-9999 G0 S99999 M3\n2 END PGM T MM\n",
    "0 BEGIN PGM T MM\n1 CYCL DEF 200 DRILLING\n2 Q200=2 ;SET-UP CLEARANCE\n3 Q201=-9999 ;DEPTH\n4 Q206=150 ;FEED\n5 END PGM T MM\n",
    "0 BEGIN PGM T MM\n1 CYCL DEF 200 DRILLING\n2 Q201=-5 ;DEPTH\n3 Q206=99999 ;FEED\n4 END PGM T MM\n",
])
def test_cnc_d10_constructs_are_denied_or_escalated(src):
    assert _flagged(src)[0], src


@pytest.mark.parametrize("src,kw", [
    ("0 BEGIN PGM D MM\n1 TOOL CALL 1 Z S3000\n2 CYCL DEF 200 DRILLING\n3 Q200=2 ;SET-UP CLEARANCE\n"
     "4 Q201=-15 ;DEPTH\n5 Q206=150 ;FEED RATE FOR PLNGNG\n6 Q202=5 ;PLUNGING DEPTH\n7 Q203=+0 ;SURFACE COORDINATE\n"
     "8 Q204=50 ;2ND SET-UP CLEARANCE\n9 L X+10 Y+10 R0 FMAX M99\n10 END PGM D MM\n", {}),
    ("0 BEGIN PGM C MM\n1 L X+20 Y+20 R0 FMAX\n2 CC X+50 Y+50\n3 C X+20 Y+20 DR+\n4 END PGM C MM\n", {}),
    (H + "G2 X20 Y0 I10 J0 F500\nG2 I-10 J0\n", {}),
    ("G90 G21\nG0 X10 Y10\nG28 G91 Z0\nG90\nG0 X20\n", {}),
    ("G90 G21\nG0 X10 ; move to X20\n", {"semicolon": "comment"}),
])
def test_cnc_d10_ordinary_programs_stay_clean(src, kw):
    flagged, r = _flagged(src, **kw)
    assert not flagged, r


def test_cnc_d10_semicolon_end_of_block_checks_the_rest():
    assert check_program(b"G0 X0;X9999\n", ProgramRules(semicolon="end_of_block")).denials


# ------------------------------------------------------------------ AG-D10 (N2)
def test_ag_d10_tool_scopes_are_one_to_one(keys, tmp_path):
    names = ["read_file", "read.file", "read-file", "read--file", "read-x2e-file", "srv__read_file", "srv__read.file"]
    assert len({tool_scope(n) for n in names}) == len(names)
    gate = make_gate(keys, tmp_path)
    for n in names:
        gate.scope_for(n)                 # no aliasing, so no collision error either


# ------------------------------------------------------------------ OT-D13 (F5 remainder)
@pytest.mark.parametrize("who", ["", None, "agent-1"])
def test_ot_d13_rejection_needs_a_person(who):
    b = ApprovalBroker(60)
    r = b.request("d" * 64, "agent-1", {})
    b.approve(r.id, "alice")
    with pytest.raises(ApprovalError):
        b.reject(r.id, who)
    assert b.peek(r.id, "d" * 64).approved_by == "alice"


# ------------------------------------------------------------------ KIT-D02 (N3)
def test_kit_d02_bundle_redacts_quoted_and_unknown_settings_and_refuses_symlinks(tmp_path):
    from iaiso_integrations.kits.bundle import bundle
    d = tmp_path / "res"
    d.mkdir()
    secrets = ["Sq1sec", "Repr2sec", "Pp3sec", "Ps4sec", "Sk5sec", "Ck6sec", "Nu7sec", "Sl8sec", "tail9sec", "Nr10sec"]
    (d / "notes.txt").write_text(
        f"password='{secrets[0]} x'\n{{'token': '{secrets[1]}'}}\npassphrase={secrets[2]}\nOPC_PASS={secrets[3]}\n"
        f"SIGNING_KEY: {secrets[4]}\nconsent_key = {secrets[5]}\nopc.tcp://:{secrets[6]}@host:4840\n"
        f"opc.tcp://u:a/{secrets[7]}@plc:4840/x\npassword = my long {secrets[8]}\nmachine h login u password {secrets[9]}\n"
        "peer 010.020.004.017\n")
    outside = tmp_path / "outside.txt"
    outside.write_text("Outside11sec\n")
    os.symlink(outside, d / "linked.txt")
    r = bundle(str(d), [])
    with zipfile.ZipFile(r["zip"]) as z:
        blob = b"".join(z.read(n) for n in z.namelist())
        names = z.namelist()
    for s in secrets + ["010.020.004.017", "Outside11sec"]:
        assert s.encode() not in blob, s
    assert not any(n.endswith("linked.txt") for n in names)
