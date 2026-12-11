"""Battle 4 round 2: Broadcom SoC and generic Linux gauge adapters (B4-SOC-D01..D08).

Mailbox paths use an injected ioctl over /dev/null (a real root-owned character device) or tmp files; sysfs paths use
fake trees under tmp_path, so everything here is labelled "simulated" or "replayed", as the adapters must say."""
from __future__ import annotations

import os
import struct

import pytest

from iaiso_integrations.gauge import AdapterReading, label_for
from iaiso_integrations.gauge.broadcom import soc
from iaiso_integrations.gauge.linux import NetdevSampler, find_hwmon, read_decimal, thermal_zones

# B4-WIN-D01: the mailbox tests open /dev/null (a real character device) and use symlinks: POSIX only.
posix_only = pytest.mark.skipif(os.name != "posix", reason="needs /dev/null as a character device and POSIX symlinks")


def _ioctl_answer(text: str, code: int = 0, seen: list | None = None):
    def fake(fd, req, buf, mutate):
        if seen is not None:
            seen.append((req, bytes(buf[:24]), bytes(buf[24:40]), struct.unpack_from("<I", buf, 4 * (6 + 1024))[0], len(buf)))
        struct.pack_into("<I", buf, 20, code)
        data = text.encode() + b"\x00"
        buf[24:24 + len(data)] = data
        return 0
    return fake


# ---------------------------------------------------------------- parsing and mapping

@pytest.mark.parametrize("text,bits", [("throttled=0x0", 0), ("throttled=0x50005\n", 0x50005), ("throttled=0xF000F", 0xF000F)])
def test_parse_throttled(text, bits):
    assert soc.parse_throttled(text) == bits


@pytest.mark.parametrize("text", ["", "throttled=5", "throttled=0x", "throttled=0x123456789", "temp=48.3'C",
                                  "throttled=0x5 extra", " throttled=0x5", "throttled=0x-1"])
def test_parse_throttled_is_strict(text):
    with pytest.raises(ValueError):
        soc.parse_throttled(text)


def test_current_bits_drive_the_gauge():
    r = AdapterReading(signals=soc.throttled_signals(0x50005, 100.0, "replayed", "t"))
    res = r.evaluate(now=100.0)
    by_id = {s["id"]: s for s in r.signals}
    assert by_id["soc.undervoltage"]["value"] == "active" and by_id["soc.throttled"]["value"] == "active"
    assert by_id["soc.freq_capped"]["value"] == "ok" and by_id["soc.soft_temp_limit"]["value"] == "ok"
    assert res["gauge"] == 1.0 and res["dominant"] == "soc.undervoltage" and res["provenance"] == "replayed"
    assert by_id["soc.throttle_history"]["value"] == {"raw": "0x50005", "since_boot": ["throttled", "undervoltage"]}
    assert res["observed"] == ["soc.throttle_history"]


def test_since_boot_bits_do_not_hold_pressure():
    """B4-SOC-D02 / REJECT: a brown-out at boot (bit 16) must not keep the gauge up once the condition is gone."""
    res = AdapterReading(signals=soc.throttled_signals(0xF0000, 100.0, "replayed", "t")).evaluate(now=100.0)
    assert res["gauge"] == 0.0 and res["band"] == "nominal"


def test_capped_only_is_elevated_not_high():
    res = AdapterReading(signals=soc.throttled_signals(0x2, 100.0, "replayed", "t")).evaluate(now=100.0)
    assert res["gauge"] == 0.5 and res["band"] == "elevated" and res["dominant"] == "soc.freq_capped"


def test_replay_labels_replayed():
    r = soc.replay("throttled=0x4\n", ts=5.0)
    assert {s["provenance"] for s in r.signals} == {"replayed"}


# ---------------------------------------------------------------- mailbox

def test_ioctl_number_matches_iowr_100_0_char_pointer():
    assert soc.IOCTL_MBOX_PROPERTY == (3 << 30) | (struct.calcsize("P") << 16) | (100 << 8)


@posix_only
def test_gencmd_message_layout_matches_vcgencmd():
    seen: list = []
    assert soc.gencmd("get_throttled", devices=("/dev/null",), ioctl=_ioctl_answer("throttled=0x4", seen=seen),
                      require_root_owned=False) == "throttled=0x4"
    req, head, cmd, end_tag, size = seen[0]
    assert req == soc.IOCTL_MBOX_PROPERTY
    assert struct.unpack("<6I", head) == (4124, 0, 0x00030080, 4100, 0, 0)     # size, request, tag, buf len, req len, err
    assert cmd.startswith(b"get_throttled\x00") and end_tag == 0 and size == 4 * ((4096 >> 2) + 7)


@posix_only
def test_gencmd_firmware_error_is_reported():
    with pytest.raises(soc.MailboxError, match="firmware error 1"):
        soc.gencmd("get_throttled", devices=("/dev/null",), ioctl=_ioctl_answer("", code=1), require_root_owned=False)


@posix_only
def test_gencmd_ioctl_failure_is_reported():
    def boom(*a):
        raise OSError(13, "denied")
    with pytest.raises(soc.MailboxError, match="mailbox ioctl failed"):
        soc.gencmd("get_throttled", devices=("/dev/null",), ioctl=boom, require_root_owned=False)


@posix_only
def test_gencmd_refuses_a_regular_file_or_a_symlink_to_one(tmp_path):
    planted = tmp_path / "vcio"
    planted.write_bytes(b"x" * 8)
    link = tmp_path / "vcio_gencmd"
    link.symlink_to(planted)
    with pytest.raises(soc.MailboxError, match="not a root-owned character device"):
        soc.gencmd("get_throttled", devices=(str(link), str(planted)), ioctl=_ioctl_answer("throttled=0x0"), require_root_owned=False)


@posix_only
def test_gencmd_default_mode_requires_root_owner(monkeypatch):
    """A character device not owned by root is refused in the default (measured) mode, before any ioctl."""
    real = os.fstat

    class _St:
        def __init__(self, st):
            self.st_mode, self.st_uid = st.st_mode, 1000

    monkeypatch.setattr(soc, "_fstat", lambda fd: _St(real(fd)))
    called = []
    with pytest.raises(soc.MailboxError, match="not a root-owned character device"):
        soc.gencmd("get_throttled", devices=("/dev/null",), ioctl=lambda *a: called.append(a))
    assert called == []
    assert soc.gencmd("get_throttled", devices=("/dev/null",), ioctl=_ioctl_answer("throttled=0x0"),
                      require_root_owned=False) == "throttled=0x0"      # lab mode: char device still required


def test_gencmd_rejects_long_or_nul_commands():
    with pytest.raises(ValueError):
        soc.gencmd("x" * 5000, devices=("/dev/null",))
    with pytest.raises(ValueError):
        soc.gencmd("a\x00b", devices=("/dev/null",))


@posix_only
def test_adapter_reads_through_mailbox_and_is_simulated_when_injected(tmp_path):
    r = soc.SocAdapter(devices=("/dev/null",), ioctl=_ioctl_answer("throttled=0x8"), sys_root=str(tmp_path)).read(now=50.0)
    ids = {s["id"]: s for s in r.signals}
    assert ids["soc.soft_temp_limit"]["value"] == "active" and ids["soc.soft_temp_limit"]["provenance"] == "simulated"
    assert "soc.mailbox" not in r.unavailable


# ---------------------------------------------------------------- hwmon fallback, thermal

def _fake_sys(tmp_path, alarm=None, zones=()):
    if alarm is not None:
        d = tmp_path / "class" / "hwmon" / "hwmon3"
        d.mkdir(parents=True)
        (d / "name").write_text("rpi_volt\n")
        (d / "in0_lcrit_alarm").write_text(f"{alarm}\n")
        o = tmp_path / "class" / "hwmon" / "hwmon0"
        o.mkdir()
        (o / "name").write_text("cpu_thermal\n")
    for i, (kind, temp) in enumerate(zones):
        z = tmp_path / "class" / "thermal" / f"thermal_zone{i}"
        z.mkdir(parents=True)
        (z / "type").write_text(kind + "\n")
        (z / "temp").write_text(temp)
    return str(tmp_path)


def test_hwmon_fallback_gives_undervoltage_only(tmp_path):
    root = _fake_sys(tmp_path, alarm=1, zones=[("cpu-thermal", "61300\n")])
    r = soc.SocAdapter(devices=(str(tmp_path / "missing"),), sys_root=root).read(now=10.0)
    ids = {s["id"]: s for s in r.signals}
    assert ids["soc.undervoltage"]["value"] == "active" and ids["soc.undervoltage"]["provenance"] == "simulated"
    assert {"soc.freq_capped", "soc.throttled", "soc.soft_temp_limit", "soc.mailbox"} <= set(r.unavailable)
    assert ids["thermal.cpu-thermal"]["value"] == pytest.approx(61.3) and ids["thermal.cpu-thermal"]["class"] == "metadata"
    assert r.evaluate(now=10.0)["gauge"] == 1.0


def test_nothing_readable_fails_closed_when_required(tmp_path):
    r = soc.SocAdapter(devices=(str(tmp_path / "missing"),), sys_root=str(tmp_path)).read(now=10.0)
    assert r.signals == [] and "soc.undervoltage" in r.unavailable and "thermal" in r.unavailable
    res = r.evaluate(now=10.0, required=["soc.undervoltage"])
    assert res["gauge"] == 1.0 and res["missing"] == ["soc.undervoltage"]


def test_bad_alarm_value_is_unavailable_not_zero(tmp_path):
    root = _fake_sys(tmp_path, alarm=7)
    r = soc.SocAdapter(devices=(str(tmp_path / "missing"),), sys_root=root).read(now=1.0)
    assert "soc.undervoltage" in r.unavailable and not any(s["id"] == "soc.undervoltage" for s in r.signals)


def test_thermal_bad_values_are_unavailable(tmp_path):
    root = _fake_sys(tmp_path, zones=[("a", "45000\n"), ("b", "hot\n"), ("../../x", "1000\n")])
    r = thermal_zones(root, now=1.0)
    assert [s["id"] for s in r.signals] == ["thermal.a", "thermal.thermal_zone2"]   # unsafe type name -> zone name
    assert "thermal.b" in r.unavailable


def test_find_hwmon_exact_name(tmp_path):
    _fake_sys(tmp_path, alarm=0)
    assert find_hwmon("rpi_volt", str(tmp_path)).name == "hwmon3" and find_hwmon("rpi", str(tmp_path)) is None


@pytest.mark.parametrize("content,signed,want", [("12\n", False, 12), ("18446744073709551615", False, 2 ** 64 - 1),
                                                  ("-5\n", True, -5), ("-5", False, None), ("12abc", False, None),
                                                  ("", False, None), ("1 2", False, None), ("18446744073709551616", False, None)])
def test_read_decimal_is_strict(tmp_path, content, signed, want):
    p = tmp_path / "v"
    p.write_text(content)
    assert read_decimal(p, signed=signed) == want


# ---------------------------------------------------------------- netdev sampler

def _netdev(tmp_path, iface, **counters):
    d = tmp_path / "class" / "net" / iface / "statistics"
    d.mkdir(parents=True, exist_ok=True)
    for k, v in counters.items():
        (d / k).write_text(f"{v}\n")


def test_netdev_refused_names_are_listed(tmp_path):                      # battle 4 recheck F8
    s = NetdevSampler(interfaces=["eth0", "..", "eth#0"], root=str(tmp_path))
    r = s.sample(now=1.0)
    assert "2 interface name(s)" in r.unavailable["net.names"]


def test_netdev_primes_then_gives_rates(tmp_path):
    _netdev(tmp_path, "lan1", rx_dropped=100, tx_dropped=0, rx_errors=5, tx_errors=0)
    s = NetdevSampler(root=str(tmp_path), scale=10.0)
    first = s.sample(now=100.0)
    assert first.signals == [] and first.unavailable["net.lan1.rx_dropped"].startswith("priming")
    _netdev(tmp_path, "lan1", rx_dropped=200, tx_dropped=0, rx_errors=5, tx_errors=0)
    second = s.sample(now=110.0)
    res = second.evaluate(now=110.0)
    assert res["dominant"] == "net.lan1.rx_dropped" and res["provenance"] == "simulated"
    assert res["contributions"]["net.lan1.rx_dropped"] == pytest.approx(1 - 2.718281828459045 ** -1)   # 10/s, scale 10
    assert res["contributions"]["net.lan1.rx_errors"] == 0.0


def test_netdev_counter_going_backwards_is_a_reset_not_a_spike(tmp_path):
    _netdev(tmp_path, "eth0", rx_dropped=4294967290)
    s = NetdevSampler(root=str(tmp_path), counters=("rx_dropped",))
    s.sample(now=1.0)
    _netdev(tmp_path, "eth0", rx_dropped=3)            # a 32-bit kernel counter wrapped, or the driver reloaded
    res = s.sample(now=2.0).evaluate(now=2.0)
    assert res["resets"] == ["net.eth0.rx_dropped"] and res["gauge"] == 0.0


def test_netdev_unreadable_counter_is_unavailable_and_reprimes(tmp_path):
    _netdev(tmp_path, "eth0", rx_dropped=1)
    s = NetdevSampler(root=str(tmp_path), counters=("rx_dropped",))
    s.sample(now=1.0)
    _netdev(tmp_path, "eth0", rx_dropped="junk")
    assert "net.eth0.rx_dropped" in s.sample(now=2.0).unavailable
    _netdev(tmp_path, "eth0", rx_dropped=9)
    assert s.sample(now=3.0).signals == []              # primes again: no rate across the gap


def test_netdev_skips_unsafe_interface_names(tmp_path):
    _netdev(tmp_path, "eth0", rx_dropped=1)
    s = NetdevSampler(interfaces=["eth0", "../../etc"], root=str(tmp_path), counters=("rx_dropped",))
    assert set(s.sample(now=1.0).unavailable) == {"net.eth0.rx_dropped", "net.names"}   # refused names are listed (F8)


def test_netdev_rejects_bad_scale():
    with pytest.raises(ValueError):
        NetdevSampler(scale=0)


# ---------------------------------------------------------------- provenance and the default adapter on this host

def test_label_for():
    assert (label_for(True), label_for(False), label_for(True, replayed=True)) == ("measured", "simulated", "replayed")


def test_mailbox_without_fcntl_is_unavailable(monkeypatch, tmp_path):   # B4-WIN-D01
    monkeypatch.setattr(soc, "fcntl", None)
    with pytest.raises(soc.MailboxError, match="needs Linux"):
        soc.gencmd("get_throttled")
    r = soc.SocAdapter(sys_root=str(tmp_path)).read(now=1.0)
    assert "needs Linux" in r.unavailable["soc.mailbox"]


def test_default_adapter_never_raises_and_labels_measured():
    r = soc.SocAdapter().read()
    assert all(s["provenance"] == "measured" for s in r.signals)
    if not os.path.exists("/dev/vcio") and not os.path.exists("/dev/vcio_gencmd"):
        assert "soc.mailbox" in r.unavailable
