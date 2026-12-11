"""Server I/O adapters for the Pressure Gauge (battle 4 round 4): PCIe AER, devlink health (bnxt and any NIC), PCI-device
temperature, MegaRAID (storcli JSON) and Emulex lpfc link state (B4-IO-D01..D07).

Trusted tools (devlink, storcli) run only from a root-owned regular file at an absolute path that is not group- or
world-writable, with a fixed argument list, no shell, a minimal environment and a timeout; or their captured output is
parsed (replayed). Provenance: measured from the host's /sys and trusted tools, simulated with any override, replayed
from captured text.
"""
from __future__ import annotations

import json
import os
import re
import signal
import stat
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

from iaiso_integrations.gauge import MALFORMED, AdapterReading, label_for, strict_input
from iaiso_integrations.gauge.linux import read_decimal

__all__ = ["parse_aer", "PcieAerSampler", "run_trusted", "parse_devlink_health", "DevlinkHealthSampler", "pci_temperatures",
           "storcli_signals", "read_storcli", "lpfc_links", "classify_lpfc", "TrustedToolError"]

BROADCOM_VENDORS = ("0x14e4", "0x1000")         # PCI_VENDOR_ID_BROADCOM, PCI_VENDOR_ID_LSI_LOGIC (pci_ids.h)
# (file, total line, signal suffix, scale events/s, weight): B4-IO-D01 placeholders (B4-IPG-Q01)
AER = (("aer_dev_correctable", "TOTAL_ERR_COR", "aer_correctable", 1.0, 0.5),
       ("aer_dev_nonfatal", "TOTAL_ERR_NONFATAL", "aer_nonfatal", 0.01, 1.0),
       ("aer_dev_fatal", "TOTAL_ERR_FATAL", "aer_fatal", 0.001, 1.0))
_BDF = re.compile(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]")
_AER_LINE = re.compile(r"(.{1,64}?) ([0-9]{1,20})")
_SAFE = re.compile(r"[A-Za-z0-9_.:/@-]{1,96}")
TOOL_DIRS = ("/usr/sbin", "/sbin", "/usr/bin", "/bin")
STORCLI_DEFAULT = "/opt/MegaRAID/storcli/storcli64"
MAX_TOOL_OUTPUT = 8 * 1024 * 1024          # B4-VER-n3: a tool's stdout is bounded; more is refused, not truncated


class TrustedToolError(OSError):
    """A tool was refused (not root-owned, writable by others, not a regular file) or failed."""


def _safe(name: object) -> bool:
    return isinstance(name, str) and bool(_SAFE.fullmatch(name)) and ".." not in name and not name.startswith("/")


# ------------------------------------------------------------------ trusted tools

def _closed(st: os.stat_result) -> bool:
    return st.st_uid == 0 and not st.st_mode & 0o022


def _closed_dir(st: os.stat_result) -> bool:
    """Root-owned and not writable by others, or root-owned with the sticky bit (as /tmp): there only root can rename
    or remove root's entries, which is the property the check needs."""
    return st.st_uid == 0 and (not st.st_mode & 0o022 or bool(st.st_mode & stat.S_ISVTX))


def run_trusted(path: str, argv: list[str], timeout: float = 5.0, check_owner: bool = True,
                max_output: int = MAX_TOOL_OUTPUT) -> str:
    """Run an absolute-path tool that root owns and nobody else can write, with fixed argv and no shell.

    B4-VER-n3: symlinks are resolved first and the real file is checked, together with every directory above it (a
    root-owned binary in a user-writable directory can be swapped; a root-owned sticky directory such as /tmp is
    accepted, since only root can replace root's entries there); the resolved path is what runs. stdout is bounded
    by max_output: a tool that writes more is killed and refused. A check-to-exec race remains possible only for
    root, who owns every checked path."""
    if os.name != "posix":   # B4-WIN-D01: ownership and mode checks mean nothing without POSIX permissions
        raise TrustedToolError(f"{path}: trusted tools run only on POSIX systems (Linux), where ownership can be checked")
    if not os.path.isabs(path):
        raise TrustedToolError(f"{path}: not an absolute path")
    real = os.path.realpath(path)
    try:
        st = os.stat(real)
        parents = []
        d = os.path.dirname(real)
        while True:
            parents.append((d, os.stat(d)))
            if d == os.path.dirname(d):
                break
            d = os.path.dirname(d)
    except OSError as e:
        raise TrustedToolError(f"{path}: {os.strerror(e.errno) if e.errno else e}") from e
    if not stat.S_ISREG(st.st_mode) or (check_owner and not _closed(st)):
        raise TrustedToolError(f"{path}: not a root-owned regular file closed to group and world writes")
    if check_owner:
        for d, dst in parents:
            if not _closed_dir(dst):
                raise TrustedToolError(f"{path}: directory {d} is not root-owned and closed to group and world writes")
    try:
        p = subprocess.Popen([real, *argv], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             shell=False, env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"},
                             start_new_session=True)     # its own process group, so its children can be stopped too
    except OSError as e:
        raise TrustedToolError(f"{path}: {e}") from e
    chunks: list[bytes] = []
    size = [0]

    def kill_group() -> None:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass

    def drain() -> None:
        assert p.stdout is not None
        try:
            while True:
                b = p.stdout.read(65536)
                if not b:
                    return
                size[0] += len(b)
                if size[0] > max_output:
                    kill_group()
                    return
                chunks.append(b)
        except (OSError, ValueError):
            return

    # Battle 4 recheck F5: the deadline covers the whole call. A tool that exits while a child of it keeps stdout
    # open used to hold the call past its timeout; now the group is killed and the call refused.
    deadline = time.monotonic() + timeout
    t = threading.Thread(target=drain, daemon=True)
    t.start()
    try:
        rc = p.wait(timeout=timeout)
    except subprocess.TimeoutExpired as e:
        kill_group()
        p.wait()
        t.join(timeout=1.0)
        raise TrustedToolError(f"{path}: timed out after {timeout} s") from e
    t.join(timeout=max(0.0, deadline - time.monotonic()))
    if t.is_alive():
        kill_group()
        t.join(timeout=1.0)
        if p.stdout is not None:
            p.stdout.close()
        raise TrustedToolError(f"{path}: output still open after the tool exited; stopped at the {timeout} s deadline")
    if p.stdout is not None:
        p.stdout.close()
    if size[0] > max_output:
        raise TrustedToolError(f"{path}: output larger than {max_output} bytes")
    if rc != 0:
        raise TrustedToolError(f"{path}: exit {rc}")
    return b"".join(chunks).decode("utf-8", errors="replace")


def _find_tool(name: str) -> str | None:
    for d in TOOL_DIRS:
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return p
    return None


# ------------------------------------------------------------------ PCIe AER (B4-IO-D01)

@strict_input
def parse_aer(text: str, total: str) -> int:
    """The TOTAL_* count from an aer_dev_* file ('name count' lines). Strict: ValueError on anything else."""
    found = None
    for line in text.splitlines():
        if not line.strip():
            continue
        m = _AER_LINE.fullmatch(line.strip())
        if not m:
            raise ValueError(f"not an AER line: {line[:40]!r}")
        if m.group(1) == total:
            found = int(m.group(2))
    if found is None or found >= 2 ** 64:
        raise ValueError(f"no {total} line")
    return found


class PcieAerSampler:
    """AER error rates for selected PCI devices and their upstream ports. First sample primes."""

    def __init__(self, root: str = "/sys", vendors: tuple[str, ...] | None = BROADCOM_VENDORS, include_upstream: bool = True):
        self.root, self.vendors, self.include_upstream = root, vendors, include_upstream
        self._prev: dict[str, tuple[int, float]] = {}

    def _devices(self) -> list[tuple[str, Path]]:
        base = Path(self.root) / "bus" / "pci" / "devices"
        out = []
        if not base.is_dir():
            return out
        for d in sorted(base.iterdir()):
            if not _BDF.fullmatch(d.name):
                continue
            if self.vendors is not None:
                try:
                    vendor = (d / "vendor").read_text(encoding="ascii").strip().lower()
                except (OSError, UnicodeDecodeError):
                    continue
                if vendor not in self.vendors:
                    continue
            out.append((d.name, d))
            if self.include_upstream:
                up = d.resolve().parent
                if _BDF.fullmatch(up.name):
                    out.append((f"{d.name}.upstream", up))
        return out

    def sample(self, now: float | None = None) -> AdapterReading:
        out = AdapterReading()
        ts = time.time() if now is None else now
        label = label_for(self.root == "/sys")
        devs = self._devices()
        if not devs:
            out.unavailable["pcie"] = "no selected PCI devices"
        for name, path in devs:
            for fname, total, suffix, scale, weight in AER:
                sid = f"pcie.{name}.{suffix}"
                try:
                    v = parse_aer((path / fname).read_text(encoding="ascii"), total)
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    out.unavailable[sid] = f"{fname}: {e}"
                    self._prev.pop(sid, None)
                    continue
                prev = self._prev.get(sid)
                self._prev[sid] = (v, ts)
                if prev is None:
                    out.unavailable[sid] = "priming: first sample"
                    continue
                out.signals.append({"id": sid, "class": "rate", "provenance": label, "ts": ts, "prev_ts": prev[1],
                                    "prev_count": str(prev[0]), "count": str(v), "width": 64, "scale": scale, "weight": weight,
                                    "unit": "errors/s", "layer": "pcie", "source": str(path / fname)})
        return out


def pci_temperatures(root: str = "/sys", vendors: tuple[str, ...] | None = BROADCOM_VENDORS, now: float | None = None) -> AdapterReading:
    """hwmon temp*_input under each selected PCI device (no driver name needed): metadata in degrees C (B4-IO-D03)."""
    out = AdapterReading()
    ts = time.time() if now is None else now
    label = label_for(root == "/sys")
    for bdf, dev in PcieAerSampler(root, vendors, include_upstream=False)._devices():
        for t in sorted(dev.glob("hwmon/hwmon*/temp*_input")):
            milli = read_decimal(t, signed=True)
            sid = f"pcie.{bdf}.{t.parent.name}.{t.name.removesuffix('_input')}"
            if milli is None:
                out.unavailable[sid] = f"{t} unreadable"
                continue
            out.signals.append({"id": sid, "class": "metadata", "provenance": label, "ts": ts, "value": milli / 1000.0,
                                "unit": "C", "layer": "pcie", "source": str(t)})
    return out


# ------------------------------------------------------------------ devlink health (B4-IO-D02)

def _count(x: object) -> int | None:
    return x if isinstance(x, int) and not isinstance(x, bool) and 0 <= x < 2 ** 64 else None


@strict_input
def parse_devlink_health(text: str) -> list[tuple[str, str, str, int | None, int | None]]:
    """(handle, reporter, state, error, recover) from `devlink -j health show`. ValueError if the shape is wrong.
    B4-VER-n4: error / recover counts that are not unsigned 64-bit integers (devlink can print other values, such as
    "unlimited" style words, in some fields) come back as None, so only the rate is unavailable; the state is kept."""
    doc = json.loads(text)
    health = doc.get("health") if isinstance(doc, dict) else None
    if not isinstance(health, dict):
        raise ValueError("no 'health' section")
    out = []
    for handle, reps in health.items():
        if not _safe(handle) or not isinstance(reps, list):
            raise ValueError(f"bad handle {str(handle)[:40]!r}")
        for r in reps:
            if not isinstance(r, dict):                                      # B4-VER-M6
                raise ValueError(f"reporter entry under {handle} is not an object")
            name, state = r.get("reporter"), r.get("state")
            if not _safe(name) or not isinstance(state, str) or len(state) > 64:
                raise ValueError(f"bad reporter entry under {handle}")
            out.append((handle, name, state, _count(r.get("error")), _count(r.get("recover"))))
    return out


class DevlinkHealthSampler:
    """State per reporter (healthy 0, error 1) and the reporter's error count as a rate (first sample primes it).
    source: a callable returning `devlink -j health show` text; default runs the trusted devlink binary."""

    def __init__(self, source: Callable[[], str] | None = None, provenance: str | None = None, error_scale: float = 0.01):
        self.source, self.error_scale = source, error_scale
        self.provenance = provenance or ("measured" if source is None else "simulated")
        self._prev: dict[str, tuple[int, float]] = {}

    def _text(self) -> str:
        if self.source is not None:
            return self.source()
        tool = _find_tool("devlink")
        if tool is None:
            raise TrustedToolError("devlink not found in " + ", ".join(TOOL_DIRS))
        return run_trusted(tool, ["-j", "health", "show"])

    def sample(self, now: float | None = None) -> AdapterReading:
        out = AdapterReading()
        ts = time.time() if now is None else now
        try:
            entries = parse_devlink_health(self._text())
        except (TrustedToolError, ValueError) as e:
            out.unavailable["devlink.health"] = str(e)
            return out
        if not entries:
            out.unavailable["devlink.health"] = "no health reporters"
        for handle, rep, state, err, _rec in entries:
            base = f"devlink.{handle}.{rep}"
            out.signals.append({"id": f"{base}.state", "class": "state", "provenance": self.provenance, "ts": ts, "value": state,
                                "states": {"healthy": 0.0, "error": 1.0}, "layer": "nic", "source": "devlink health"})
            if err is None:                                                  # B4-VER-n4
                out.unavailable[f"{base}.errors"] = "error count is not an unsigned 64-bit integer"
                self._prev.pop(base, None)
                continue
            prev = self._prev.get(base)
            self._prev[base] = (err, ts)
            if prev is None:
                out.unavailable[f"{base}.errors"] = "priming: first sample"
            else:
                out.signals.append({"id": f"{base}.errors", "class": "rate", "provenance": self.provenance, "ts": ts,
                                    "prev_ts": prev[1], "prev_count": str(prev[0]), "count": str(err), "width": 64,
                                    "scale": self.error_scale, "unit": "errors/s", "layer": "nic"})
        return out


# ------------------------------------------------------------------ MegaRAID via storcli JSON (B4-IO-D05)

STATUS_STATES = {"Optimal": 0.0, "Degraded": 0.7, "Failed": 1.0}


def _status(value: object) -> str:
    return value if isinstance(value, str) and value in STATUS_STATES else "not_optimal"


def storcli_signals(doc: dict, ts: float, provenance: str) -> AdapterReading:
    """Signals from `storcli /call show all J`: controller status, virtual drives, CacheVault; BBU as metadata.
    Never raises (B4-VER-M6): a controller whose section is malformed is listed in `unavailable`, and so is every
    virtual drive or CacheVault entry that cannot be read (B4-VER-m1)."""
    out = AdapterReading()
    ctrls = doc.get("Controllers") if isinstance(doc, dict) else None
    if not isinstance(ctrls, list) or not ctrls:
        out.unavailable["megaraid"] = "no Controllers in storcli output"
        return out
    for i, c in enumerate(ctrls):
        part = AdapterReading()
        try:
            _storcli_controller(part, i, c, ts, provenance)
        except MALFORMED as e:
            out.unavailable[f"megaraid.c{i}"] = f"malformed controller section: {type(e).__name__}"
            continue
        out.extend(part)
    return out


def _storcli_controller(out: AdapterReading, i: int, c: object, ts: float, provenance: str) -> None:
    states = {**STATUS_STATES, "not_optimal": 1.0}
    rd = c.get("Response Data") if isinstance(c, dict) else None
    cs = c.get("Command Status") if isinstance(c, dict) else None
    # battle 4 recheck F6: a Command Status that is not an object (e.g. "Failure") is not a success
    ok = cs is None or (isinstance(cs, dict) and cs.get("Status") in (None, "Success"))
    if not isinstance(rd, dict) or not ok:
        out.unavailable[f"megaraid.c{i}"] = "controller query did not succeed"
        return
    basics = rd.get("Basics") if isinstance(rd.get("Basics"), dict) else {}
    idx = basics.get("Controller", i)
    cid = f"megaraid.c{idx}" if isinstance(idx, int) and not isinstance(idx, bool) and 0 <= idx < 10000 else f"megaraid.c{i}"
    st = rd.get("Status") if isinstance(rd.get("Status"), dict) else {}
    raw = st.get("Controller Status")
    if raw is None:
        out.unavailable[f"{cid}.status"] = "no Controller Status"
    else:
        out.signals.append({"id": f"{cid}.status", "class": "state", "provenance": provenance, "ts": ts,
                            "value": _status(raw), "states": states, "layer": "storage", "source": f"Controller Status={str(raw)[:40]}"})
    if "BBU Status" in st:
        out.signals.append({"id": f"{cid}.bbu_status", "class": "metadata", "provenance": provenance, "ts": ts,
                            "value": str(st["BBU Status"])[:64], "layer": "storage"})
    vds = rd.get("VD LIST") or []
    if not isinstance(vds, list):
        out.unavailable[f"{cid}.vd"] = "VD LIST is not a list"
        vds = []
    for k, vd in enumerate(vds):
        name = vd.get("DG/VD") if isinstance(vd, dict) else None
        if not isinstance(name, str) or not re.fullmatch(r"[0-9]{1,4}/[0-9]{1,4}", name):
            out.unavailable[f"{cid}.vd_entry{k}"] = "virtual drive entry without a DG/VD name"     # B4-VER-m1
            continue
        raw = vd.get("State")
        out.signals.append({"id": f"{cid}.vd{name.replace('/', '_')}", "class": "state", "provenance": provenance, "ts": ts,
                            "value": "ok" if raw == "Optl" else "not_optimal", "states": {"ok": 0.0, "not_optimal": 1.0},
                            "layer": "storage", "source": f"VD State={str(raw)[:40]}"})
    cvs = rd.get("Cachevault_Info") or []
    if not isinstance(cvs, list):
        out.unavailable[f"{cid}.cachevault"] = "Cachevault_Info is not a list"
        cvs = []
    for j, cv in enumerate(cvs):
        if isinstance(cv, dict) and "State" in cv:
            out.signals.append({"id": f"{cid}.cachevault{j}", "class": "state", "provenance": provenance, "ts": ts,
                                "value": _status(cv["State"]), "states": states, "layer": "storage",
                                "source": f"CacheVault State={str(cv['State'])[:40]}"})
        else:
            out.unavailable[f"{cid}.cachevault{j}"] = "CacheVault entry without a State"            # B4-VER-m1


def read_storcli(path: str = STORCLI_DEFAULT, now: float | None = None, runner: Callable[[str, list[str]], str] = run_trusted) -> AdapterReading:
    """Run storcli (trusted path) and map its JSON. Never raises for an unavailable tool."""
    ts = time.time() if now is None else now
    try:
        text = runner(path, ["/call", "show", "all", "J"])
        doc = json.loads(text)
    except (TrustedToolError, ValueError, RecursionError) as e:              # B4-VER-M6: deeply nested JSON
        return AdapterReading(unavailable={"megaraid": str(e)})
    return storcli_signals(doc, ts, "measured" if runner is run_trusted and path == STORCLI_DEFAULT else "simulated")


# ------------------------------------------------------------------ Emulex lpfc (B4-IO-D06)

def classify_lpfc(text: str) -> str:
    t = text.strip()
    if t.startswith("Link Down - User disabled"):
        return "admin_down"
    if t.startswith("Link Down"):
        return "down"
    if t.startswith("Link Up - Ready"):
        return "ready"
    if t.startswith("Link Up"):
        return "up_not_ready"
    return "unknown"


def lpfc_links(root: str = "/sys", now: float | None = None) -> AdapterReading:
    out = AdapterReading()
    ts = time.time() if now is None else now
    label = label_for(root == "/sys")
    base = Path(root) / "class" / "scsi_host"
    hosts = sorted(base.glob("host*")) if base.is_dir() else []
    found = False
    for h in hosts:
        try:
            if (h / "proc_name").read_text(encoding="ascii").strip() != "lpfc":
                continue
        except (OSError, UnicodeDecodeError) as e:                           # battle 4 recheck F7
            out.unavailable[f"lpfc.{h.name}"] = f"proc_name unreadable ({type(e).__name__}): may be an lpfc host"
            continue
        found = True
        try:
            text = (h / "link_state").read_text(encoding="ascii", errors="strict")
        except (OSError, UnicodeDecodeError) as e:                           # B4-VER-m1: an lpfc host we cannot read
            out.unavailable[f"lpfc.{h.name}.link"] = f"link_state unreadable: {type(e).__name__}"
            continue
        out.signals.append({"id": f"lpfc.{h.name}.link", "class": "state", "provenance": label, "ts": ts,
                            "value": classify_lpfc(text),
                            "states": {"ready": 0.0, "admin_down": 0.0, "up_not_ready": 0.5, "down": 1.0},
                            "layer": "storage", "source": text.strip()[:80]})
    if not found:
        out.unavailable["lpfc"] = f"no lpfc hosts under {base}"
    return out
