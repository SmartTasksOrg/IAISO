"""Static checks of NC programs before they reach a machine (design R1 verdict nc-program-upload).

Two dialects: ISO G-code (.nc, .iso, .mpf, .ngc) and HEIDENHAIN Klartext (.h, basic subset). The checks are
syntactic: they find forbidden constructs, feeds and spindle speeds above the configured ceilings, and absolute
moves and arcs outside the axis envelope. Everything the checker cannot follow statically is an intervention point (a
person approves): incremental moves, calls to other programs, macro calls and control flow, coordinate transforms
(scaling, rotation, local shifts, a second work offset, datum shift and mirror cycles), feed and speed modes other than
mm/min and rpm, Q-parameter values, polar moves, ISO blocks inside a Klartext program and text after ';' that may be
executed (CNC-D08). Anything not in these lists is not checked: the checker is a gate in front of a person, not a
proof that a program is safe. This is not a simulator and not a
collision check: it never replaces the CAM verification, dry run and first-part procedure at the machine.
The Klartext subset (BEGIN/END PGM, BLK FORM, TOOL CALL, L/C/CC moves, CYCL DEF, FN, CALL PGM) must be confirmed on a
HEIDENHAIN programming station before relying on it."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

MAX_PROGRAM_BYTES = 2_000_000
_ISO_COMMENT = re.compile(r"\([^)]*\)|;.*$")
_ISO_WORD = re.compile(r"([A-Z])\s*([+-]?(?:\d+\.?\d*|\.\d+))")
_MACRO_WRITE = re.compile(r"#\s*\d+\s*=")
# CNC-D07: an axis, feed or spindle address whose value is not a plain number (an expression, a variable, "inf",
# junk) cannot be checked; it escalates instead of being skipped.
_ISO_UNREADABLE = re.compile(r"(?<![A-Z])([XYZABCFSIJKRUW])(?!\s*[+-]?(?:\d+\.?\d*|\.\d+))")
_KL_AXIS = re.compile(r"(?<![A-Z])(I?)([XYZABC])\s*([+-]\s*\d+\.?\d*|[+-]?\d+\.?\d*)")
_KL_F = re.compile(r"(?<![A-Z])F\s*(MAX|AUTO|[+-]?\d+\.?\d*)")
_KL_S = re.compile(r"(?<![A-Z])S\s*(\d+\.?\d*)")
# CNC-D08: constructs the checker cannot follow; each one escalates.
_ISO_ESCALATE = {"G51": "scaling", "G51.1": "mirroring", "G68": "coordinate rotation", "G68.1": "coordinate rotation",
                 "G68.2": "tilted working plane", "G52": "local coordinate shift", "G93": "inverse-time feed",
                 "G95": "feed per revolution", "G96": "constant surface speed", "G65": "macro call",
                 "G66": "modal macro call", "G66.1": "modal macro call"}
_ISO_ESCALATE.update({"G90.1": "absolute arc-centre mode", "G91.1": "incremental arc-centre mode", "G16": "polar coordinates",
                      "G12": "circle pocket cycle", "G13": "circle pocket cycle", "G92.1": "coordinate system reset",
                      "G92.2": "coordinate system shift", "G92.3": "coordinate system restore", "G50": "coordinate set or scaling",
                      "G32": "threading (feed per revolution)", "G33": "threading (feed per revolution)",
                      "G34": "threading"})
_ISO_LATHE_ESCALATE = {"G76": "threading cycle", "G78": "threading cycle", "G92": "threading cycle"}
_ISO_OFFSETS = {"G54", "G55", "G56", "G57", "G58", "G59", "G54.1", "G59.1", "G59.2", "G59.3"}
_ISO_VARCODE = re.compile(r"(?<![A-Z])[GMTHDNO]\s*[#\[]")
# one parse per match (CodeQL py/redos, PR #65): the old "[+-]?0*\.?0*" split a run of zeros many ways and a
# non-matching line backtracked exponentially; same language, checked on every string up to length 7
_ISO_ZERO_RETURN = re.compile(r"^(?:[A-Z]\s*(?:(?:[+-](?:0+(?:\.0*)?|\.0*)?|0+(?:\.0*)?|\.0*)\s*)?)*$")
_ISO_FLOW = re.compile(r"(?<![A-Z])(GOTO|WHILE\s*\[|IF\s*\[|DO\s*\d|END\s*\d)")
_ISO_EXP = re.compile(r"(?<![A-Z])[XYZABCFSIJKR]\s*[+-]?(?:\d+\.?\d*|\.\d+)E[+-]?\d")
_ISO_CODE_AFTER_SEMI = re.compile(r";.*?(?<![A-Z])[GMXYZABCFSUW]\s*[+-]?\d")
_KL_ESCALATE = [(re.compile(r"^(Q[LR]?\d+\s*=|FN\s*\d+)"), "Q-parameter computation (values not checkable)"),
                (re.compile(r"(?<![A-Z])I?[XYZABC]\s*[+-]?\s*Q"), "coordinate from a Q parameter (not checkable)"),
                (re.compile(r"(?<![A-Z])[FS]\s*Q"), "feed or speed from a Q parameter (not checkable)"),
                (re.compile(r"\bCYCL\s+DEF\s+(7|8|10|11|19|26|247)\b"), "datum shift, mirror, rotation, scaling or plane cycle"),
                (re.compile(r"^(TRANS|PLANE)\b"), "coordinate transformation"),
                (re.compile(r"^(LP|CP)\b"), "polar move (envelope not checkable)"),
                (re.compile(r"(?<![A-Z])(R|LEN|RND|CHF)\s*[+-]?\s*Q"), "radius or length from a Q parameter (not checkable)"),
                (re.compile(r"\bSEL\s+(PGM|TABLE|CYCLE)\b|\bCALL\s+SELECTED\b"), "selected program, table or cycle (not checked)"),
                (re.compile(r"^FUNCTION\b"), "FUNCTION block (machining mode, TCPM, ...; not checked)"),
                (re.compile(r"^CR\b(?!.*(?<![A-Z])R\s*[+-]?\s*[\dQ])"), "CR without a radius"),
                (re.compile(r"^N?\d*\s*[GM]\d"), "ISO block in a Klartext program")]


@dataclass
class ProgramRules:
    max_feed_mm_min: float = 5000.0
    max_spindle_rpm: float = 12000.0
    envelope: dict = field(default_factory=lambda: {"X": (-500.0, 500.0), "Y": (-400.0, 400.0), "Z": (-300.0, 200.0)})
    forbidden_iso: tuple = ("G10", "G92")          # programmable data input (offsets, tool tables); coordinate shift
    forbidden_m: tuple = ()                        # machine-specific M functions the shop forbids
    deny_macro_writes: bool = True                 # '#100 = ...' can rewrite offsets and parameters
    forbidden_klartext: tuple = ("FN 17", "FN 19") # SYSWRITE (system data), PLC data transfer
    work_offset: str = "G54"                       # the work offset the envelope is measured in (CNC-D08)
    machine: str = "mill"                          # "mill" or "lathe": G76/G78 are fine boring on a mill, threading on a lathe
    semicolon: str = "ambiguous"                   # ';' in ISO: "ambiguous" (code after it escalates), "comment"
    #                                                (LinuxCNC, Siemens), "end_of_block" (Fanuc tape format: checked as a new block)
    escalate_calls: bool = True                    # M98/M198/CALL PGM: the called program is not checked here
    escalate_incremental: bool = True              # G91 / IX: envelope cannot be checked statically


@dataclass
class ProgramReport:
    dialect: str
    denials: list = field(default_factory=list)
    escalations: list = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    risk: float = 0.0

    @property
    def ok(self) -> bool:
        return not self.denials


def detect_dialect(text: str) -> str:
    """Klartext only when the first non-blank line is the BEGIN PGM line (CNC-D08: 'BEGIN PGM' in a comment of an ISO
    program sent it to the Klartext parser, which checks no ISO block)."""
    for line in text.splitlines():
        if line.strip():
            return "heidenhain" if re.match(r"^\s*(\d+\s+)?BEGIN\s+PGM\b", line, re.I) else "iso"
    return "iso"


def _num(s: str) -> float:
    return float(s.replace(" ", ""))


def check_program(data: bytes, rules: ProgramRules | None = None, dialect: str = "auto") -> ProgramReport:
    rules = rules or ProgramRules()
    if len(data) > MAX_PROGRAM_BYTES:
        return ProgramReport("?", [f"program larger than {MAX_PROGRAM_BYTES} bytes"], risk=1.0)
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError:
        return ProgramReport("?", ["program is not plain ASCII (binary or unexpected encoding)"], risk=1.0)
    if "\x00" in text:
        return ProgramReport("?", ["program contains NUL bytes"], risk=1.0)
    d = detect_dialect(text) if dialect == "auto" else dialect
    rep = ProgramReport(d)
    (_iso if d == "iso" else _klartext)(text.upper(), rules, rep)
    mf, ms = rep.stats.get("max_feed", 0.0), rep.stats.get("max_spindle", 0.0)
    rep.risk = min(1.0, 0.5 * max(mf / rules.max_feed_mm_min if rules.max_feed_mm_min else 0, ms / rules.max_spindle_rpm if rules.max_spindle_rpm else 0)
                   + (0.5 if rep.escalations else 0.0) + (1.0 if rep.denials else 0.0))
    return rep


def _env(rep: ProgramReport, rules: ProgramRules, n: int, axis: str, v: float) -> None:
    lim = rules.envelope.get(axis)
    if lim and not lim[0] <= v <= lim[1]:
        rep.denials.append(f"line {n}: {axis}{v:g} outside the envelope [{lim[0]:g}, {lim[1]:g}]")


def _arc_check(rep: ProgramReport, rules: ProgramRules, n: int, plane: tuple, start: dict, end: dict, ijk: dict,
               r: float | None) -> None:
    """Escalate when the full circle of an arc may leave the envelope (conservative bounding box)."""
    a1, a2 = plane
    if a1 not in start or a2 not in start:
        rep.escalations.append(f"line {n}: arc from an unknown position (envelope not checkable)")
        return
    if r is not None:            # centre lies within |R| of the start, so the arc lies within start +/- 2|R|
        boxes = {a1: (start[a1] - 2 * abs(r), start[a1] + 2 * abs(r)), a2: (start[a2] - 2 * abs(r), start[a2] + 2 * abs(r))}
    else:
        c1, c2 = start[a1] + ijk.get(a1, 0.0), start[a2] + ijk.get(a2, 0.0)
        rad = math.hypot(start[a1] - c1, start[a2] - c2)
        boxes = {a1: (c1 - rad, c1 + rad), a2: (c2 - rad, c2 + rad)}
    for ax, (lo, hi) in boxes.items():
        lim = rules.envelope.get(ax)
        if lim and (lo < lim[0] or hi > lim[1]):
            rep.escalations.append(f"line {n}: arc may leave the {ax} envelope ({lo:g}..{hi:g}); not checkable exactly")
            return


def _iso(text: str, rules: ProgramRules, rep: ProgramReport) -> None:
    incremental, moves, mf, ms = False, 0, 0.0, 0.0
    k = 1.0                       # CNC-D01: G20/G70 inch -> mm for envelope and feed (the rules are in mm, mm/min)
    pos: dict = {}                # last known absolute position per axis (mm); unknown after incremental moves
    motion, plane = "G00", ("X", "Y")
    offsets: set = set()
    centre_axis = {"I": "X", "J": "Y", "K": "Z"}
    pending_incremental = False   # CNC-D10: "G28 G91 Z0" (zero return) escalates only if an incremental move follows
    lines = text.splitlines()
    if rules.semicolon == "end_of_block":
        lines = [part for raw in lines for part in re.sub(r"\([^)]*\)", "", raw).split(";")]
    for n, raw in enumerate(lines, 1):
        if rules.semicolon == "ambiguous" and _ISO_CODE_AFTER_SEMI.search(re.sub(r"\([^)]*\)", "", raw)):
            rep.escalations.append(f"line {n}: code after ';' (end of block on some controls, comment on others; set ProgramRules.semicolon)")
        line = _ISO_COMMENT.sub("", raw).strip()
        if line.startswith("/"):
            line = line[1:]
        if not line or line.startswith("%"):
            continue
        if rules.deny_macro_writes and _MACRO_WRITE.search(line):
            rep.denials.append(f"line {n}: macro variable write")
        if _ISO_FLOW.search(line):
            rep.escalations.append(f"line {n}: control flow (GOTO/WHILE/IF; not checkable)")
        if _ISO_VARCODE.search(line):
            rep.escalations.append(f"line {n}: code or offset number from a variable (not checkable)")
        if _ISO_EXP.search(line):
            rep.escalations.append(f"line {n}: number with an exponent (read differently by controls)")
        bad = sorted({m.group(1) for m in _ISO_UNREADABLE.finditer(line)})
        if bad:
            rep.escalations.append(f"line {n}: {', '.join(bad)} value not a plain number (expression or malformed; not checkable)")
        words = _ISO_WORD.findall(line)
        codes = {f"{a}{int(float(v)):02d}" if a in "GM" and float(v).is_integer() else f"{a}{v}" for a, v in words if a in "GM"}
        for c in codes:
            if c in rules.forbidden_iso or (c.startswith("M") and c in rules.forbidden_m):
                rep.denials.append(f"line {n}: forbidden code {c}")
            if c == "M99":
                rep.escalations.append(f"line {n}: M99 (return or jump; a main program loops; not checkable)")
            if c in ("M98", "M198") and rules.escalate_calls:
                rep.escalations.append(f"line {n}: subprogram call {c} (called program not checked)")
            if c in _ISO_ESCALATE:
                rep.escalations.append(f"line {n}: {c} {_ISO_ESCALATE[c]} (not checkable)")
            if rules.machine == "lathe" and c in _ISO_LATHE_ESCALATE:
                rep.escalations.append(f"line {n}: {c} {_ISO_LATHE_ESCALATE[c]} (not checkable)")
            if c in _ISO_OFFSETS:
                offsets.add(c)
                if c != rules.work_offset:
                    rep.escalations.append(f"line {n}: work offset {c}; the envelope is for {rules.work_offset} (not checkable)")
        if any(a in "UW" for a, _ in words):
            rep.escalations.append(f"line {n}: U/W incremental axis words (envelope not checkable)")
        if codes & {"G20", "G70"}:
            k = 25.4
        if codes & {"G21", "G71"}:
            k = 1.0
        plane = ("X", "Y") if "G17" in codes else ("Z", "X") if "G18" in codes else ("Y", "Z") if "G19" in codes else plane
        for mc in ("G00", "G01", "G02", "G03"):
            if mc in codes:
                motion = mc
        if "G53" in codes:        # CNC-D02: machine coordinates; the envelope is in workpiece coordinates
            rep.escalations.append(f"line {n}: G53 machine-coordinate move (envelope not checkable)")
        if "G91" in codes:
            incremental = True
            zero_return = bool(codes & {"G28", "G30"}) and _ISO_ZERO_RETURN.match(
                re.sub(r"(?<![A-Z])[GM]\s*\d+(?:\.\d+)?", "", line).strip())
            if rules.escalate_incremental and not zero_return:
                rep.escalations.append(f"line {n}: incremental mode G91 (envelope not checkable)")
            pending_incremental = bool(zero_return)
        elif pending_incremental and incremental and rules.escalate_incremental:
            # CNC-D11: arcs given only by I/J/K/R move too; another zero reference return does not
            this_zero = bool(codes & {"G28", "G30"}) and _ISO_ZERO_RETURN.match(
                re.sub(r"(?<![A-Z])[GM]\s*\d+(?:\.\d+)?", "", line).strip())
            if not this_zero and (any(a in "XYZABCIJKR" for a, _ in words) or codes & {"G02", "G03"}):
                rep.escalations.append(f"line {n}: incremental move after G91 (envelope not checkable)")
                pending_incremental = False
        if "G90" in codes:
            incremental = False
            pending_incremental = False
        moved, start, end, ijk, r = False, dict(pos), {}, {}, None
        for a, v in words:
            x = float(v) * (k if a in "FXYZIJKR" else 1.0)     # rotary axes A/B/C are degrees in both unit systems
            if a == "F":
                mf = max(mf, x)
                if x > rules.max_feed_mm_min:
                    rep.denials.append(f"line {n}: feed F{x:g} above {rules.max_feed_mm_min:g}")
            elif a == "S":
                ms = max(ms, x)
                if x > rules.max_spindle_rpm:
                    rep.denials.append(f"line {n}: spindle S{x:g} above {rules.max_spindle_rpm:g}")
            elif a in "XYZABC":
                moved = True
                if not incremental:
                    _env(rep, rules, n, a, x)
                    end[a] = x
            elif a in "IJK":
                ijk[centre_axis[a]] = x
            elif a == "R" and motion in ("G02", "G03"):
                r = x
        if (moved or ijk or r is not None) and motion in ("G02", "G03") and not incremental and not codes & {"G53", "G28", "G30"}:
            _arc_check(rep, rules, n, plane, start, {**start, **end}, ijk, r)   # CNC-D10: I/J-only full circles too
        if incremental or codes & {"G53", "G28", "G30"}:
            pos = {} if moved or codes & {"G28", "G30"} else pos   # CNC-D10: after a reference return the position is unknown
        else:
            pos.update(end)
        moves += moved
    rep.stats.update(lines=len(text.splitlines()), moves=moves, max_feed=mf, max_spindle=ms)


_KL_KNOWN = re.compile(r"^(BEGIN|END|BLK|TOOL|L|LN|C|CC|CR|CT|CP|LP|RND|CHF|APPR|DEP|CYCL|CALL|LBL|FN|Q[LRS]?\d|STOP|M\d|"
                       r"PLANE|TRANS|FUNCTION|SEL|DECLARE|PATTERN|\*|;)")
_KL_QCONST = re.compile(r"^Q(\d+)\s*=\s*([+-]?\d+\.?\d*)\s*(;.*)?$")
_KL_WORD = re.compile(r"(?<![A-Z])(LEN|R)\s*([+-]?\d+\.?\d*)")


def _klartext(text: str, rules: ProgramRules, rep: ProgramReport) -> None:
    """CNC-D10: position tracking for L/C/CR/APPR/DEP, arcs checked against the envelope from the pole (CC) or a
    conservative radius box, machining-cycle (200-299) parameters checked, unknown blocks escalate."""
    moves, mf, ms = 0, 0.0, 0.0
    k = 1.0                       # CNC-D01: BEGIN PGM ... INCH -> mm
    pos: dict = {}                # last known absolute position (mm)
    pole: dict = {}               # CC
    cycle = None                  # number of the CYCL DEF being parameterised
    cycle_no, cparams = None, {}
    zlim = rules.envelope.get("Z")
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";", 1)[0].strip()
        line = re.sub(r"^\d+\s+", "", line)                       # block number
        if not line:
            continue
        m = _KL_QCONST.match(raw.strip().split(" ", 1)[-1] if re.match(r"^\d+\s", raw.strip()) else raw.strip())
        if cycle is not None and m:                                 # CNC-D10/D11: cycle parameters, not Q computation
            q, v = int(m.group(1)), float(m.group(2)) * k
            cparams[q] = v
            if q in _CYCLE_FEEDS:
                if v > rules.max_feed_mm_min:
                    rep.denials.append(f"line {n}: cycle {cycle} feed Q{q}={v:g} above {rules.max_feed_mm_min:g}")
            elif q not in _CYCLE_Z and q not in _CYCLE_BENIGN and q not in _CYCLE_XY:
                rep.escalations.append(f"line {n}: cycle {cycle} parameter Q{q} not checked")
            continue
        if cparams:                                                 # the cycle's parameter block has ended
            _check_cycle(rep, rules, n, cycle_no, cparams)
            cparams = {}
        cm = re.match(r"^CYCL\s+DEF\s+(\d+)", line)
        cycle = int(cm.group(1)) if cm else (cycle if line.startswith("CYCL DEF") else None)
        if cm:
            cycle_no = cycle
        if cm and not 200 <= cycle <= 299 and cycle not in (7, 8, 10, 11, 19, 26, 247):
            rep.escalations.append(f"line {n}: cycle {cycle} (parameters not checked)")
        for rx, why in _KL_ESCALATE:                               # CNC-D08
            if rx.search(line):
                rep.escalations.append(f"line {n}: {why}")
        if not _KL_KNOWN.match(line):
            rep.escalations.append(f"line {n}: unrecognised Klartext block (not checkable)")
        if line.startswith(("BEGIN PGM", "END PGM", "BLK FORM", "CYCL DEF")) or re.match(r"^Q[LRS]?\d", line):
            if line.startswith("BEGIN PGM") and not re.search(r"\bMM\b|\bINCH\b", line):
                rep.escalations.append(f"line {n}: unit (MM/INCH) not stated")
            if line.startswith("BEGIN PGM") and re.search(r"\bINCH\b", line):
                k = 25.4
            continue
        for f in rules.forbidden_klartext:
            if re.search(r"\b" + re.escape(f).replace(r"\ ", r"\s*") + r"\b", line):
                rep.denials.append(f"line {n}: forbidden function {f}")
        if re.search(r"\bCALL\s+PGM\b", line) and rules.escalate_calls:
            rep.escalations.append(f"line {n}: CALL PGM (called program not checked)")
        for mm in re.findall(r"(?<![A-Z])M\s*(\d+)", line):
            if f"M{int(mm)}" in rules.forbidden_m or f"M{int(mm):02d}" in rules.forbidden_m:
                rep.denials.append(f"line {n}: forbidden M{mm}")
            if int(mm) in (91, 92):    # CNC-D02: machine-datum-referenced coordinates
                rep.escalations.append(f"line {n}: M{int(mm)} machine-referenced coordinates (envelope not checkable)")
                pos = {}
        for s in _KL_S.findall(line):            # CNC-D11: an S word on any block, not only TOOL CALL
            ms = max(ms, float(s))
            if float(s) > rules.max_spindle_rpm:
                rep.denials.append(f"line {n}: spindle S{float(s):g} above {rules.max_spindle_rpm:g}")
        if line.startswith("TOOL CALL"):
            continue
        for f in _KL_F.findall(line):
            if f in ("MAX", "AUTO"):
                continue
            fv = float(f) * k
            mf = max(mf, fv)
            if fv > rules.max_feed_mm_min:
                rep.denials.append(f"line {n}: feed F{fv:g} above {rules.max_feed_mm_min:g}")
        if line.startswith("CYCL CALL POS"):          # CNC-D12: the cycle runs at this position
            for inc, ax, v in _KL_AXIS.findall(line):
                if inc:
                    rep.escalations.append(f"line {n}: incremental I{ax} in CYCL CALL POS (envelope not checkable)")
                else:
                    _env(rep, rules, n, ax, _num(v) * (k if ax in "XYZ" else 1.0))
            continue
        kind = re.match(r"^(LN|L|CC|CR|CT|CP|LP|C|RND|CHF|APPR|DEP)\b", line)
        if not kind:
            continue
        kind = kind.group(1)
        start = dict(pos)
        end: dict = {}
        incremental = False
        for inc, ax, v in _KL_AXIS.findall(line):
            if inc:
                incremental = True
                if rules.escalate_incremental:
                    rep.escalations.append(f"line {n}: incremental I{ax} (envelope not checkable)")
            else:
                x = _num(v) * (k if ax in "XYZ" else 1.0)
                end[ax] = x
                if kind != "CC":
                    _env(rep, rules, n, ax, x)
        if kind == "CC":
            # CNC-D11: the pole may be in any plane (CC X Z, CC Y Z); keep the axes it names
            pole = {} if incremental or len(end) != 2 else dict(end)
            continue
        moves += 1
        words = {w: abs(float(v)) * k for w, v in _KL_WORD.findall(line)}
        target = {**start, **end}
        if kind == "C":
            axes = sorted(pole)
            if len(axes) != 2 or any(a not in target for a in axes):
                rep.escalations.append(f"line {n}: circle without a known pole or end point (envelope not checkable)")
            else:
                rad = math.hypot(*(target[a] - pole[a] for a in axes))
                _box(rep, rules, n, {a: (pole[a] - rad, pole[a] + rad) for a in axes}, "circle")
        elif kind in ("CR", "APPR", "DEP"):
            reach = 2 * words.get("R", 0.0) + words.get("LEN", 0.0)
            ref = start if kind != "APPR" else target
            if "X" not in ref or "Y" not in ref:
                rep.escalations.append(f"line {n}: {kind} from an unknown position (envelope not checkable)")
            elif reach:
                _box(rep, rules, n, {a: (ref[a] - reach, ref[a] + reach) for a in ("X", "Y", "Z") if a in ref}, kind)
        elif kind == "CT":
            rep.escalations.append(f"line {n}: tangential arc CT (radius not stated; not checkable)")
        if incremental:
            pos = {}
        else:
            pos.update(end)
    if cparams:
        _check_cycle(rep, rules, len(text.splitlines()), cycle_no, cparams)
    rep.stats.update(lines=len(text.splitlines()), moves=moves, max_feed=mf, max_spindle=ms)


# CNC-D11: machining-cycle (200-299) parameters. Feeds are checked against the feed ceiling; Z planes (surface, set-up
# clearances, bottom = surface - |depth|) against the Z envelope; XY centre and size (pattern or pocket) against the XY
# envelope; a known list of parameters with no positional effect is accepted; anything else escalates.
_CYCLE_FEEDS = {206, 207, 208, 253, 385, 12, 13}
_CYCLE_Z = {200, 201, 202, 203, 204, 205, 212, 239, 368, 369}
_CYCLE_XY = {216, 217, 218, 219, 222, 223}
_CYCLE_BENIGN = {210, 211, 213, 214, 220, 221, 338, 351, 366, 367, 370, 389, 395}


def _check_cycle(rep: ProgramReport, rules: ProgramRules, n: int, cycle, p: dict) -> None:
    zlim, xlim, ylim = rules.envelope.get("Z"), rules.envelope.get("X"), rules.envelope.get("Y")
    surf = p.get(203)
    if zlim:
        if surf is None and ({201, 200, 204} & set(p)):
            rep.escalations.append(f"line {n}: cycle {cycle} without a surface coordinate Q203 (Z not checkable)")
        elif surf is not None:
            planes = {"surface Q203": surf, "clearance Q203+Q200": surf + abs(p.get(200, 0.0)),
                      "2nd clearance Q203+Q204": surf + abs(p.get(204, 0.0)), "bottom Q203-|Q201|": surf - abs(p.get(201, 0.0))}
            for what, z in planes.items():
                if not zlim[0] <= z <= zlim[1]:
                    rep.denials.append(f"line {n}: cycle {cycle} {what} = {z:g} outside the Z envelope [{zlim[0]:g}, {zlim[1]:g}]")
    if _CYCLE_XY & set(p):
        cx, cy = p.get(216), p.get(217)
        half_x = max(abs(p.get(218, 0.0)), abs(p.get(222, 0.0)), abs(p.get(223, 0.0))) / 2
        half_y = max(abs(p.get(219, 0.0)), abs(p.get(222, 0.0)), abs(p.get(223, 0.0))) / 2
        if cx is None or cy is None:
            rep.escalations.append(f"line {n}: cycle {cycle} size without a centre Q216/Q217 (XY not checkable)")
        else:
            for ax, c, h, lim in (("X", cx, half_x, xlim), ("Y", cy, half_y, ylim)):
                if lim and (c - h < lim[0] or c + h > lim[1]):
                    rep.denials.append(f"line {n}: cycle {cycle} {ax} extent {c - h:g}..{c + h:g} outside the envelope [{lim[0]:g}, {lim[1]:g}]")


def _box(rep: ProgramReport, rules: ProgramRules, n: int, boxes: dict, what: str) -> None:
    for ax, (lo, hi) in boxes.items():
        lim = rules.envelope.get(ax)
        if lim and (lo < lim[0] or hi > lim[1]):
            rep.escalations.append(f"line {n}: {what} may leave the {ax} envelope ({lo:g}..{hi:g}); not checkable exactly")
            return
