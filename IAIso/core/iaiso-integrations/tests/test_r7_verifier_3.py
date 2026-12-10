"""Round 7, third verifier pass (battle 2). Each test failed on 1e2884c (STAPP-IAISO-INT-R7-VERIFIER-FIXES-2)."""
import hashlib

import pytest

from iaiso_integrations.agents import tool_scope
from iaiso_integrations.cnc.program import ProgramRules, check_program

K = "0 BEGIN PGM T MM\n{}\n99 END PGM T MM\n"


def _flagged(src, **kw):
    r = check_program(src.encode(), ProgramRules(**kw))
    return bool(r.denials or r.escalations), r


# ------------------------------------------------------------------ AG-D11: hashed scopes cannot be forged
def test_ag_d11_long_name_scope_cannot_be_produced_by_a_short_name():
    long_name = "a" * 46 + "-" + "b" * 30
    forged = "a" * 46 + "-h" + hashlib.sha256(long_name.encode()).hexdigest()[:15]
    assert tool_scope(long_name) != tool_scope(forged)
    assert "-y" in tool_scope(long_name) and "-y" not in tool_scope("a-y" + "b" * 10)[5:].replace("--y", "")


# ------------------------------------------------------------------ CNC-D11
@pytest.mark.parametrize("src", [
    "G90 G21 G17 G54\nG0 X0 Y0 Z10\nG28 G91 Z0\nG2 I0 J-400 F100\n",
    K.format("1 L X+0 Y+0 Z+0 R0 FMAX\n2 CC X+0 Z-250\n3 C X+0 Z+0 DR+"),
    K.format("1 L X-100 Y+0 R0 FMAX\n2 CR X+100 Y+0 R+Q5 DR+"),
    K.format("1 L X+0 Y+0 R0 FMAX\n2 DEP LT LEN Q5 F100"),
    K.format("1 CYCL DEF 220 POLAR PATTERN\n2 Q216=+9999 ;CENTER 1ST AXIS\n3 Q217=+0 ;CENTER 2ND AXIS\n4 Q203=+0 ;SURFACE"),
    K.format("1 CYCL DEF 251 RECTANGULAR POCKET\n2 Q216=+0\n3 Q217=+0\n4 Q218=+9999 ;FIRST SIDE LENGTH\n5 Q203=+0"),
    K.format("1 CYCL DEF 251 RECTANGULAR POCKET\n2 Q385=+99999 ;FINISHING FEED"),
    K.format("1 CYCL DEF 200 DRILLING\n2 Q200=+9999 ;SET-UP CLEARANCE\n3 Q203=+0 ;SURFACE"),
    K.format("1 CYCL DEF 200 DRILLING\n2 Q201=-400 ;DEPTH\n3 Q203=+0 ;SURFACE"),
    K.format("1 SEL PGM \"TNC:\\\\X.h\"\n2 CALL SELECTED PGM"),
    K.format("1 FUNCTION TCPM F TCP AXIS POS PATHCTRL AXIS"),
    K.format("1 TOOL CALL 1 Z S5000\n2 L X+0 S99999 R0 FMAX"),
    K.format("1 CYCL DEF 200 DRILLING\n2 Q201=-5\n3 Q203=+0\n4 CYCL CALL POS X+9999 Y+0 Z+0 FMAX"),   # CNC-D12
])
def test_cnc_d11_constructs_are_denied_or_escalated(src):
    assert _flagged(src)[0], src


@pytest.mark.parametrize("src,kw", [
    ("G90 G21 G54\nG0 X0 Y0 Z50\nG76 X10 Y10 Z-10 R2 Q0.1 F100\nG80\nG28 G91 Z0\nG28 X0 Y0\nG90\n", {}),
    (K.format("1 TOOL CALL 1 Z S3000\n2 CYCL DEF 200 DRILLING\n3 Q200=2 ;SET-UP CLEARANCE\n4 Q201=-15 ;DEPTH\n"
              "5 Q206=150 ;FEED\n6 Q202=5 ;PLUNGING DEPTH\n7 Q210=0 ;DWELL TOP\n8 Q203=+0 ;SURFACE\n"
              "9 Q204=50 ;2ND SET-UP\n10 Q211=0 ;DWELL BOTTOM\n11 Q395=0 ;DEPTH REFERENCE\n12 L X+10 Y+10 R0 FMAX M99"), {}),
])
def test_cnc_d11_ordinary_programs_stay_clean(src, kw):
    flagged, r = _flagged(src, **kw)
    assert not flagged, r


def test_cnc_d11_g76_is_threading_on_a_lathe():
    assert _flagged("G90 G21\nG76 X10 Z-20 F1.5\n", machine="lathe")[0]


# ------------------------------------------------------------------ KIT-D03
@pytest.mark.parametrize("line,secret", [
    ("see (opc.tcp://admin:Md1sec@plc:4840)", "Md1sec"),
    ("url,opc.tcp://admin:Cs2sec@plc:4840,next", "Cs2sec"),
    ("<url>opc.tcp://admin:Xm3sec@plc:4840</url>", "Xm3sec"),
    ("OPC_PW=Pw4sec", "Pw4sec"),
    ("sshpass -p Sp5sec ssh x", "Sp5sec"),
    ("mysql -uroot -pMy6sec", "My6sec"),
    ('"password": "Es7\\"sec"', "sec"),
    ("<Password>Xe8sec</Password>", "Xe8sec"),
    ("hmac=Hm9sec", "Hm9sec"),
    ('Authorization: Digest username="a", response="Dg12sec"', "Dg12sec"),
    ("clone with ghp_" + "A" * 36, "A" * 36),                                     # KIT-D04
    ("slack xoxb-" + "1234567890-abcdefghij", "abcdefghij"),
    ("token " + "Tk13sec" * 4, "Tk13sec"),
])
def test_kit_d03_more_secret_forms(line, secret):
    from iaiso_integrations.kits.bundle import Redactor
    assert secret not in Redactor([]).text(line)
