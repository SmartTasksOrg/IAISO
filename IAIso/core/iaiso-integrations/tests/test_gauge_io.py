"""Battle 4 round 4: PCIe AER, devlink health, PCI temperatures, MegaRAID (storcli JSON), Emulex lpfc (B4-IO-D01..D07).
sysfs trees are fake (simulated); the storcli fixture is a reduced extract of a public exporter's mock data (Apache-2.0,
attributed in the file); the devlink JSON follows iproute2's printer (devlink.c, health section)."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

import pytest

from iaiso_integrations.gauge.broadcom import io

# B4-WIN-D01: os.geteuid does not exist on Windows; these tests must still import there. The fake sysfs trees use
# symlinks and trusted tools need POSIX ownership, so those tests run only on POSIX.
POSIX = os.name == "posix"
ROOT = POSIX and getattr(os, "geteuid", lambda: -1)() == 0
posix_only = pytest.mark.skipif(not POSIX, reason="needs POSIX symlinks, modes and ownership (Linux sysfs semantics)")

STORCLI = json.loads((Path(__file__).parent / "fixtures" / "gauge" / "storcli_show_all.json").read_text())
ABI_SAMPLE = """Receiver Error 2
Bad TLP 0
Bad DLLP 0
RELAY_NUM Rollover 0
Replay Timer Timeout 0
Advisory Non-Fatal 0
Corrected Internal Error 0
Header Log Overflow 0
TOTAL_ERR_COR 2
"""


def _aer_text(total_name: str, n: int) -> str:
    return f"Undefined 0\nData Link Protocol 0\n{total_name} {n}\n"


def _pci(tmp_path, bdf="0000:01:00.0", vendor="0x14e4", upstream="0000:00:1c.0", cor=0, nonfatal=0, fatal=0, up_cor=0, temp=None):
    real = tmp_path / "devices" / "pci0000:00" / upstream / bdf
    real.mkdir(parents=True, exist_ok=True)
    (real / "vendor").write_text(vendor + "\n")
    for d, c in ((real, cor), (real.parent, up_cor)):
        (d / "aer_dev_correctable").write_text(_aer_text("TOTAL_ERR_COR", c))
        (d / "aer_dev_nonfatal").write_text(_aer_text("TOTAL_ERR_NONFATAL", nonfatal if d is real else 0))
        (d / "aer_dev_fatal").write_text(_aer_text("TOTAL_ERR_FATAL", fatal if d is real else 0))
    if temp is not None:
        h = real / "hwmon" / "hwmon7"
        h.mkdir(parents=True, exist_ok=True)
        (h / "temp1_input").write_text(f"{temp}\n")
    link = tmp_path / "bus" / "pci" / "devices" / bdf
    link.parent.mkdir(parents=True, exist_ok=True)
    if not link.exists():
        link.symlink_to(real)
    return str(tmp_path)


# ------------------------------------------------------------------ AER

def test_parse_aer_kernel_abi_sample():
    assert io.parse_aer(ABI_SAMPLE, "TOTAL_ERR_COR") == 2


@pytest.mark.parametrize("text", ["Receiver Error 2\n", "TOTAL_ERR_COR two\n", "TOTAL_ERR_COR 2 3\n", ""])
def test_parse_aer_is_strict(text):
    with pytest.raises(ValueError):
        io.parse_aer(text, "TOTAL_ERR_COR")


@posix_only
def test_aer_rates_for_device_and_upstream_port(tmp_path):
    root = _pci(tmp_path)
    s = io.PcieAerSampler(root=root)
    first = s.sample(now=100.0)
    assert first.signals == [] and first.unavailable["pcie.0000:01:00.0.aer_correctable"].startswith("priming")
    assert "pcie.0000:01:00.0.upstream.aer_correctable" in first.unavailable          # the link partner is read too
    _pci(tmp_path, cor=50, fatal=1, up_cor=500)
    res = s.sample(now=110.0).evaluate(now=110.0)
    c = res["contributions"]
    assert c["pcie.0000:01:00.0.aer_correctable"] == pytest.approx(0.5 * (1 - 2.718281828459045 ** -5))   # 5/s, scale 1, weight 0.5
    assert c["pcie.0000:01:00.0.upstream.aer_correctable"] <= 0.5                    # correctable never above its weight
    assert c["pcie.0000:01:00.0.aer_fatal"] == pytest.approx(1.0)                    # 0.1/s against 0.001/s
    assert res["dominant"] == "pcie.0000:01:00.0.aer_fatal" and res["provenance"] == "simulated"


@posix_only
def test_vendor_filter(tmp_path):
    root = _pci(tmp_path, bdf="0000:02:00.0", vendor="0x8086", upstream="0000:00:1d.0")
    assert io.PcieAerSampler(root=root).sample(now=1.0).unavailable == {"pcie": "no selected PCI devices"}
    assert "pcie.0000:02:00.0.aer_fatal" in io.PcieAerSampler(root=root, vendors=None).sample(now=1.0).unavailable


@posix_only
def test_aer_bad_file_is_unavailable(tmp_path):
    root = _pci(tmp_path)
    (tmp_path / "devices" / "pci0000:00" / "0000:00:1c.0" / "0000:01:00.0" / "aer_dev_fatal").write_text("garbage\n")
    r = io.PcieAerSampler(root=root, include_upstream=False).sample(now=1.0)
    assert r.unavailable["pcie.0000:01:00.0.aer_fatal"].startswith("aer_dev_fatal")


@posix_only
def test_pci_temperatures_are_metadata(tmp_path):
    root = _pci(tmp_path, temp=58250)
    r = io.pci_temperatures(root=root, now=1.0)
    assert r.signals[0]["id"] == "pcie.0000:01:00.0.hwmon7.temp1" and r.signals[0]["value"] == pytest.approx(58.25)
    assert r.signals[0]["class"] == "metadata"


# ------------------------------------------------------------------ devlink health

HEALTH = {"health": {"pci/0000:01:00.0": [{"reporter": "fw", "state": "healthy", "error": 0, "recover": 0, "grace_period": 0},
                                          {"reporter": "fw_fatal", "state": "healthy", "error": 0, "recover": 0}]}}


def test_devlink_health_states_and_error_rate():
    texts = [json.dumps(HEALTH)]
    later = copy.deepcopy(HEALTH)
    later["health"]["pci/0000:01:00.0"][0].update(state="error", error=3)
    texts.append(json.dumps(later))
    s = io.DevlinkHealthSampler(source=lambda: texts.pop(0))
    first = s.sample(now=10.0).evaluate(now=10.0)
    assert first["gauge"] == 0.0 and first["provenance"] == "simulated"
    second = s.sample(now=20.0).evaluate(now=20.0)
    assert second["gauge"] == 1.0 and second["dominant"] == "devlink.pci/0000:01:00.0.fw.state"
    assert second["contributions"]["devlink.pci/0000:01:00.0.fw.errors"] == pytest.approx(1.0, abs=1e-9)   # 1 - e^-30


@pytest.mark.parametrize("bad", ["not json", json.dumps({"nope": 1}), json.dumps({"health": {"../x": []}}),
                                 json.dumps({"health": {"pci/0": [{"reporter": "fw", "state": 7, "error": 0, "recover": 0}]}}),
                                 json.dumps({"health": {"pci/0": ["fw"]}}), "[" * 100000])     # B4-VER-M6: no raise
def test_devlink_bad_output_is_unavailable(bad):
    r = io.DevlinkHealthSampler(source=lambda: bad).sample(now=1.0)
    assert r.signals == [] and "devlink.health" in r.unavailable


def test_devlink_unknown_state_fails_closed():
    weird = {"health": {"pci/0": [{"reporter": "fw", "state": "dumping", "error": 0, "recover": 0}]}}
    res = io.DevlinkHealthSampler(source=lambda: json.dumps(weird)).sample(now=1.0).evaluate(now=1.0)
    assert res["gauge"] == 1.0 and res["invalid"] == [{"id": "devlink.pci/0.fw.state", "reason": "unknown_state"}]


# ------------------------------------------------------------------ trusted tools

def _tool(tmp_path, body: str, mode=0o755, uid=0) -> str:
    p = tmp_path / "tool"
    p.write_text("#!/bin/sh\n" + body + "\n")
    os.chmod(p, mode)
    if ROOT:
        os.chown(p, uid, 0)
    return str(p)


@pytest.mark.skipif(not ROOT, reason="ownership changes need root on POSIX")
def test_run_trusted_rules(tmp_path):
    ok = _tool(tmp_path, "echo hello")
    assert io.run_trusted(ok, []).strip() == "hello"
    with pytest.raises(io.TrustedToolError, match="absolute"):
        io.run_trusted("tool", [])
    os.chmod(ok, 0o775)
    with pytest.raises(io.TrustedToolError, match="root-owned"):
        io.run_trusted(ok, [])
    os.chmod(ok, 0o755)
    os.chown(ok, 1000, 0)
    with pytest.raises(io.TrustedToolError, match="root-owned"):
        io.run_trusted(ok, [])


@pytest.mark.skipif(not ROOT, reason="ownership changes need root on POSIX")
def test_run_trusted_timeout_exit_and_no_shell(tmp_path):
    slow = _tool(tmp_path, "sleep 5")
    with pytest.raises(io.TrustedToolError):
        io.run_trusted(slow, [], timeout=0.2)
    bad = _tool(tmp_path, "exit 3")
    with pytest.raises(io.TrustedToolError, match="exit 3"):
        io.run_trusted(bad, [])
    echo = _tool(tmp_path, 'printf "%s" "$1"')
    assert io.run_trusted(echo, ["$(id)"]) == "$(id)"                      # argument passed as data, never a shell


@pytest.mark.skipif(not ROOT, reason="ownership changes need root on POSIX")
def test_run_trusted_checks_the_real_file_and_its_directories(tmp_path):   # B4-VER-n3
    good = _tool(tmp_path, "echo real")
    link = tmp_path / "link"
    link.symlink_to(good)
    assert io.run_trusted(str(link), []).strip() == "real"                 # the resolved path runs
    open_dir = tmp_path / "open"
    open_dir.mkdir()
    os.chmod(open_dir, 0o777)                                              # world-writable, not sticky
    tool = open_dir / "t"
    tool.write_text("#!/bin/sh\necho x\n")
    os.chmod(tool, 0o755)
    with pytest.raises(io.TrustedToolError, match="directory"):
        io.run_trusted(str(tool), [])
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    os.chown(user_dir, 1000, 1000)
    t2 = user_dir / "t"
    t2.write_text("#!/bin/sh\necho x\n")
    os.chmod(t2, 0o755)
    with pytest.raises(io.TrustedToolError, match="directory"):
        io.run_trusted(str(t2), [])
    (tmp_path / "link2").symlink_to(t2)
    with pytest.raises(io.TrustedToolError, match="directory"):             # a symlink in a good place does not help
        io.run_trusted(str(tmp_path / "link2"), [])


@pytest.mark.skipif(not ROOT, reason="ownership changes need root on POSIX")
def test_run_trusted_bounds_output(tmp_path):                              # B4-VER-n3
    big = _tool(tmp_path, "head -c 300000 /dev/zero")
    assert len(io.run_trusted(big, [], max_output=400000)) == 300000
    with pytest.raises(io.TrustedToolError, match="larger than"):
        io.run_trusted(big, [], max_output=100000)
    endless = _tool(tmp_path, "yes")
    with pytest.raises(io.TrustedToolError, match="larger than"):
        io.run_trusted(endless, [], max_output=65536, timeout=10.0)


@pytest.mark.skipif(not ROOT, reason="ownership changes need root on POSIX")
def test_run_trusted_deadline_covers_a_child_holding_stdout(tmp_path):    # battle 4 recheck F5
    import time
    tool = _tool(tmp_path, "(sleep 20; echo late) &\necho early")
    t0 = time.monotonic()
    with pytest.raises(io.TrustedToolError, match="output still open"):
        io.run_trusted(tool, [], timeout=1.0)
    assert time.monotonic() - t0 < 4.0


@pytest.mark.parametrize("cs", ["Failure", ["Success"], 0, {"Status": "Failure"}])
def test_storcli_command_status_must_be_success(cs):                      # battle 4 recheck F6
    doc = {"Controllers": [{"Command Status": cs, "Response Data": {"Status": {"Controller Status": "Optimal"}}}]}
    r = io.storcli_signals(doc, 1.0, "replayed")
    assert r.signals == [] and "megaraid.c0" in r.unavailable


def test_lpfc_unreadable_proc_name_is_listed(tmp_path):                   # battle 4 recheck F7
    h = tmp_path / "class" / "scsi_host" / "host5"
    (h / "proc_name").mkdir(parents=True)                                 # a directory: reading it fails
    r = io.lpfc_links(str(tmp_path), now=1.0)
    assert "lpfc.host5" in r.unavailable


def test_devlink_non_integer_error_count_keeps_the_state():               # B4-VER-n4
    for err in (-1, True, "unlimited", 2 ** 64):
        doc = {"health": {"pci/0": [{"reporter": "fw", "state": "error", "error": err, "recover": 0}]}}
        r = io.DevlinkHealthSampler(source=lambda d=doc: json.dumps(d)).sample(now=1.0)
        assert [s["id"] for s in r.signals] == ["devlink.pci/0.fw.state"]
        assert "not an unsigned 64-bit integer" in r.unavailable["devlink.pci/0.fw.errors"]


def test_storcli_missing_parts_are_listed():                              # B4-VER-m1
    doc = {"Controllers": [{"Command Status": {"Status": "Success"}, "Response Data": {
        "Basics": {"Controller": 0}, "Status": {"Controller Status": "Optimal"},
        "VD LIST": [{"DG/VD": "0/0", "State": "Optl"}, {"State": "Optl"}], "Cachevault_Info": [{"Model": "CVPM02"}]}},
        "junk", {"Response Data": {"VD LIST": 5}}]}
    r = io.storcli_signals(doc, 1.0, "replayed")
    assert [s["id"] for s in r.signals] == ["megaraid.c0.status", "megaraid.c0.vd0_0"]
    assert set(r.unavailable) == {"megaraid.c0.vd_entry1", "megaraid.c0.cachevault0", "megaraid.c1", "megaraid.c2.status", "megaraid.c2.vd"}


def test_lpfc_unreadable_link_state_is_listed(tmp_path):                   # B4-VER-m1
    h = tmp_path / "class" / "scsi_host" / "host3"
    h.mkdir(parents=True)
    (h / "proc_name").write_text("lpfc\n")
    (h / "link_state").write_bytes(b"\xff\xfe")
    r = io.lpfc_links(str(tmp_path), now=1.0)
    assert r.signals == [] and "lpfc.host3.link" in r.unavailable and "lpfc" not in r.unavailable


def test_run_trusted_refuses_directories_and_missing(tmp_path):
    if not POSIX:                                       # B4-WIN-D01: refused outright off POSIX
        with pytest.raises(io.TrustedToolError, match="POSIX"):
            io.run_trusted("C:\\Windows\\System32\\cmd.exe", [])
        return
    with pytest.raises(io.TrustedToolError):
        io.run_trusted(str(tmp_path), [])
    with pytest.raises(io.TrustedToolError):
        io.run_trusted(str(tmp_path / "missing"), [])


# ------------------------------------------------------------------ storcli

def test_storcli_public_fixture_is_all_ok():
    res = io.storcli_signals(STORCLI, 5.0, "replayed").evaluate(now=5.0)
    assert res["gauge"] == 0.0 and res["provenance"] == "replayed" and res["invalid"] == []
    assert {"megaraid.c0.status", "megaraid.c0.vd0_0", "megaraid.c0.cachevault0"} <= set(res["contributions"])
    assert "megaraid.c0.bbu_status" in res["observed"]


def _with(status=None, vd=None, cv=None, cmd=None):
    d = copy.deepcopy(STORCLI)
    rd = d["Controllers"][0]["Response Data"]
    if status is not None:
        rd["Status"]["Controller Status"] = status
    if vd is not None:
        rd["VD LIST"][0]["State"] = vd
    if cv is not None:
        rd["Cachevault_Info"][0]["State"] = cv
    if cmd is not None:
        d["Controllers"][0]["Command Status"]["Status"] = cmd
    return d


@pytest.mark.parametrize("kw,want,dominant", [({"status": "Degraded"}, 0.7, "megaraid.c0.status"),
                                              ({"status": "Needs Attention"}, 1.0, "megaraid.c0.status"),
                                              ({"vd": "Dgrd"}, 1.0, "megaraid.c0.vd0_0"),
                                              ({"cv": "Failed"}, 1.0, "megaraid.c0.cachevault0")])
def test_storcli_states(kw, want, dominant):
    res = io.storcli_signals(_with(**kw), 1.0, "replayed").evaluate(now=1.0)
    assert res["gauge"] == pytest.approx(want) and res["dominant"] == dominant


def test_storcli_raw_state_is_kept():
    sig = [s for s in io.storcli_signals(_with(vd="Rec"), 1.0, "replayed").signals if s["id"] == "megaraid.c0.vd0_0"][0]
    assert sig["value"] == "not_optimal" and sig["source"] == "VD State=Rec"


def test_storcli_failed_command_is_unavailable():
    r = io.storcli_signals(_with(cmd="Failure"), 1.0, "replayed")
    assert r.signals == [] and "megaraid.c0" in r.unavailable


def test_read_storcli_never_raises():
    def boom(path, argv):
        raise io.TrustedToolError("not there")
    assert io.read_storcli(runner=boom).unavailable == {"megaraid": "not there"}
    assert io.read_storcli(runner=lambda p, a: "{bad").unavailable["megaraid"]
    seen = []
    r = io.read_storcli(path="/opt/x/storcli64", runner=lambda p, a: (seen.append((p, a)), json.dumps(STORCLI))[1], now=2.0)
    assert seen == [("/opt/x/storcli64", ["/call", "show", "all", "J"])] and {s["provenance"] for s in r.signals} == {"simulated"}


# ------------------------------------------------------------------ lpfc

@pytest.mark.parametrize("text,cls", [("Link Up - Ready:\n   Fabric\n", "ready"), ("Link Up - Discovery\n", "up_not_ready"),
                                      ("Link Down\n", "down"), ("Link Down - User disabled\n", "admin_down"), ("??\n", "unknown")])
def test_classify_lpfc(text, cls):
    assert io.classify_lpfc(text) == cls


def test_lpfc_links(tmp_path):
    for i, (proc, state) in enumerate((("lpfc", "Link Up - Ready:\n"), ("lpfc", "Link Down\n"), ("qla2xxx", "x"))):
        h = tmp_path / "class" / "scsi_host" / f"host{i}"
        h.mkdir(parents=True)
        (h / "proc_name").write_text(proc + "\n")
        (h / "link_state").write_text(state)
    res = io.lpfc_links(str(tmp_path), now=1.0).evaluate(now=1.0)
    assert res["contributions"] == {"lpfc.host0.link": 0.0, "lpfc.host1.link": 1.0} and res["provenance"] == "simulated"


def test_lpfc_absent(tmp_path):
    assert "lpfc" in io.lpfc_links(str(tmp_path), now=1.0).unavailable
