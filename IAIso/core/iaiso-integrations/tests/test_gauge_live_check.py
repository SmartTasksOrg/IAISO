"""Battle 4 round 7 (B4-REL-D02): tools/gauge_live_check.py on a fake Raspberry Pi tree (simulated) and on this host."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "gauge_live_check.py"


def _load():
    spec = importlib.util.spec_from_file_location("gauge_live_check", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fake_pi(tmp_path, alarm="0"):
    sysr, procr = tmp_path / "sys", tmp_path / "proc"
    (procr / "device-tree").mkdir(parents=True)
    (procr / "device-tree" / "model").write_bytes(b"Raspberry Pi 5 Model B Rev 1.0\x00")
    (procr / "pressure").mkdir()
    for res in ("cpu", "memory", "io"):
        (procr / "pressure" / res).write_text("some avg10=1.00 avg60=0.50 avg300=0.10 total=10\n"
                                              "full avg10=0.00 avg60=0.00 avg300=0.00 total=0\n")
    h = sysr / "class" / "hwmon" / "hwmon1"
    h.mkdir(parents=True)
    (h / "name").write_text("rpi_volt\n")
    (h / "in0_lcrit_alarm").write_text(alarm + "\n")
    z = sysr / "class" / "thermal" / "thermal_zone0"
    z.mkdir(parents=True)
    (z / "type").write_text("cpu-thermal\n")
    (z / "temp").write_text("52300\n")
    n = sysr / "class" / "net" / "eth0" / "statistics"
    n.mkdir(parents=True)
    for c in ("rx_dropped", "tx_dropped", "rx_errors", "tx_errors"):
        (n / c).write_text("0\n")
    return str(sysr), str(procr)


def test_fake_pi_report(tmp_path):
    sysr, procr = _fake_pi(tmp_path)
    out = tmp_path / "r.json"
    assert _load().main(["--out", str(out), "--interval", "0.01", "--sys-root", sysr, "--proc-root", procr]) == 0
    doc = json.loads(out.read_text())
    assert doc["host"]["model"].startswith("Raspberry Pi 5") and doc["required"] == ["soc.undervoltage"]
    g = doc["node_gauge"]
    assert g["provenance"] == "simulated" and g["missing"] == [] and g["band"] == "nominal"
    assert "soc.undervoltage" in g["contributions"] and "psi.cpu.some" in g["contributions"]
    assert "net.eth0.rx_dropped" in g["contributions"] and "thermal.cpu-thermal" in g["observed"]
    assert doc["default_sources"] is False


def test_fake_pi_under_voltage_is_high(tmp_path):
    sysr, procr = _fake_pi(tmp_path, alarm="1")
    out = tmp_path / "r.json"
    _load().main(["--out", str(out), "--interval", "0.01", "--sys-root", sysr, "--proc-root", procr])
    g = json.loads(out.read_text())["node_gauge"]
    assert g["gauge"] == 1.0 and g["dominant"] == "soc.undervoltage"


def test_this_host_never_raises(tmp_path):
    out = tmp_path / "host.json"
    assert _load().main(["--out", str(out), "--interval", "0.01"]) == 0
    doc = json.loads(out.read_text())
    assert doc["default_sources"] is True and 0.0 <= doc["node_gauge"]["gauge"] <= 1.0
    assert all(s["provenance"] == "measured" for sec in doc["adapters"].values() for s in sec["signals"])
