"""Broadcom SoC adapter for the Pressure Gauge (battle 4 round 2): BCM2837/BCM2711/BCM2712 (Raspberry Pi 3/4/5) and
other VideoCore boards, plus thermal metadata for any Broadcom SoC (set-top brcmstb included).

Read path (B4-SOC-D01): the firmware's GENCMD mailbox tag (0x00030080) through the kernel's character device, exactly
as vcgencmd does (/dev/vcio_gencmd first, then /dev/vcio; ioctl _IOWR(100, 0, char *)), command "get_throttled".
No subprocess and no PATH lookup, so an impostor `vcgencmd` cannot answer. The device must be a root-owned character
device.

Signals (B4-SOC-D02), from the documented bits (Raspberry Pi documentation, "vcgencmd get_throttled"):
    bit 0  under-voltage detected      -> soc.undervoltage    state, active 1.0
    bit 1  Arm frequency capped        -> soc.freq_capped     state, active 0.5
    bit 2  currently throttled         -> soc.throttled       state, active 0.7
    bit 3  soft temperature limit      -> soc.soft_temp_limit state, active 0.5
    bits 16-19 (the same, since boot) and the raw value -> soc.throttle_history, metadata (never pressure)
The weights are placeholders until calibrated on real boards (B4-IPG-Q01). The firmware's own throttling at 80-85 C
is the safety function; the gauge only tells governed agents that the platform is constrained.

Fallback (B4-SOC-D03): without the mailbox, mainline's `rpi_volt` hwmon device gives under-voltage only
(in0_lcrit_alarm); the other three are reported unavailable, never zero.
"""
from __future__ import annotations

import errno
try:
    import fcntl          # POSIX only. The mailbox exists only on Linux, but the module (its parsers, replay and the
except ImportError:       # adapter's "unavailable" path) must import everywhere: battle 4 Windows run, B4-WIN-D01
    fcntl = None  # type: ignore[assignment]
import os
import re
import stat
import struct
import time
from pathlib import Path
from typing import Callable

from iaiso_integrations.gauge import AdapterReading, label_for, strict_input
from iaiso_integrations.gauge.linux import find_hwmon, read_decimal, thermal_zones

__all__ = ["BITS", "parse_throttled", "throttled_signals", "gencmd", "SocAdapter", "MailboxError"]

GENCMD_TAG = 0x00030080
VCIO_MAGIC = 100
MAX_STRING = 4096
DEVICES = ("/dev/vcio_gencmd", "/dev/vcio")
# (bit, signal id, value of the "active" state): B4-SOC-D02
BITS = ((0, "soc.undervoltage", 1.0), (1, "soc.freq_capped", 0.5), (2, "soc.throttled", 0.7), (3, "soc.soft_temp_limit", 0.5))
HISTORY_BITS = {16: "undervoltage", 17: "freq_capped", 18: "throttled", 19: "soft_temp_limit"}
_THROTTLED = re.compile(r"throttled=0x([0-9a-fA-F]{1,8})\s*")
_fstat = os.fstat   # module hook so tests can present a non-root-owned device without patching os


class MailboxError(OSError):
    """The firmware mailbox could not be used (no device, not a root-owned char device, permission, firmware error)."""


def _iowr(magic: int, nr: int, size: int) -> int:
    return (3 << 30) | (size << 16) | (magic << 8) | nr


IOCTL_MBOX_PROPERTY = _iowr(VCIO_MAGIC, 0, struct.calcsize("P"))   # _IOWR(100, 0, char *)


@strict_input
def parse_throttled(text: str) -> int:
    """'throttled=0x50005' -> 0x50005. Strict: anything else raises ValueError."""
    m = _THROTTLED.fullmatch(text)
    if not m:
        raise ValueError(f"not a get_throttled answer: {text[:40]!r}")
    return int(m.group(1), 16)


def throttled_signals(bits: int, ts: float, provenance: str, source: str) -> list[dict]:
    """The four state signals and the history metadata for one get_throttled value (B4-SOC-D02)."""
    if not 0 <= bits < 2 ** 32:
        raise ValueError("get_throttled is a 32-bit value")
    out = []
    for bit, sid, active in BITS:
        out.append({"id": sid, "class": "state", "provenance": provenance, "ts": ts,
                    "value": "active" if bits >> bit & 1 else "ok", "states": {"ok": 0.0, "active": active},
                    "source": source, "layer": "soc"})
    history = sorted(name for bit, name in HISTORY_BITS.items() if bits >> bit & 1)
    out.append({"id": "soc.throttle_history", "class": "metadata", "provenance": provenance, "ts": ts,
                "value": {"raw": f"0x{bits:x}", "since_boot": history}, "source": source, "layer": "soc"})
    return out


def gencmd(command: str, devices=DEVICES, ioctl: Callable | None = None, require_root_owned: bool = True) -> str:
    """Send one GENCMD command to the VideoCore firmware and return its text answer (vcgencmd's message layout).
    ioctl defaults to fcntl.ioctl; where there is none (Windows) the mailbox is reported unavailable (MailboxError)."""
    cmd = command.encode("ascii")
    if len(cmd) + 1 >= MAX_STRING or b"\x00" in cmd:
        raise ValueError("command too long or contains NUL")
    if ioctl is None:
        if fcntl is None:
            raise MailboxError(errno.ENOSYS, "the VideoCore mailbox needs Linux (no fcntl on this platform)")
        ioctl = fcntl.ioctl
    last = "no device"
    fd = -1
    for dev in devices:
        try:
            fd = os.open(dev, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
        except OSError as e:
            last = f"{dev}: {os.strerror(e.errno)}"
            continue
        st = _fstat(fd)
        if not stat.S_ISCHR(st.st_mode) or (require_root_owned and st.st_uid != 0):
            os.close(fd)
            fd = -1
            last = f"{dev}: not a root-owned character device"
            continue
        break
    if fd < 0:
        raise MailboxError(errno.ENODEV, last)
    try:
        words = (MAX_STRING >> 2) + 7
        buf = bytearray(4 * words)
        i = 6 + (MAX_STRING >> 2)                       # end tag index (vcgencmd: i after the string area)
        struct.pack_into("<6I", buf, 0, (i + 1) * 4, 0, GENCMD_TAG, MAX_STRING + 4, 0, 0)
        buf[24:24 + len(cmd)] = cmd
        struct.pack_into("<I", buf, 4 * i, 0)
        try:
            ioctl(fd, IOCTL_MBOX_PROPERTY, buf, True)
        except OSError as e:
            raise MailboxError(e.errno, f"mailbox ioctl failed: {os.strerror(e.errno)}") from e
        code = struct.unpack_from("<I", buf, 20)[0]
        if code != 0:
            raise MailboxError(errno.EIO, f"firmware error {code} for {command!r}")
        answer = bytes(buf[24:24 + MAX_STRING]).split(b"\x00", 1)[0]
        return answer.decode("ascii", errors="replace")
    finally:
        os.close(fd)


class SocAdapter:
    """One reading of a Broadcom SoC: firmware throttled state (mailbox, else hwmon under-voltage) + thermal metadata.

    devices / ioctl / sys_root are for tests and labs; any non-default value labels the reading "simulated"."""

    def __init__(self, devices=DEVICES, ioctl: Callable | None = None, sys_root: str = "/sys"):
        self.devices, self.ioctl, self.sys_root = tuple(devices), ioctl, sys_root
        self.default = self.devices == DEVICES and ioctl is None and sys_root == "/sys"

    def read(self, now: float | None = None) -> AdapterReading:
        out = AdapterReading()
        ts = time.time() if now is None else now
        label = label_for(self.default)
        try:
            answer = gencmd("get_throttled", self.devices, self.ioctl, require_root_owned=self.default)
            bits = parse_throttled(answer)
            out.signals.extend(throttled_signals(bits, ts, label, "mailbox:get_throttled"))
        except (MailboxError, ValueError) as e:
            out.unavailable["soc.mailbox"] = str(e)
            out.extend(self._hwmon_fallback(ts))
        out.extend(thermal_zones(self.sys_root, now=ts))
        return out

    def _hwmon_fallback(self, ts: float) -> AdapterReading:
        out = AdapterReading()
        d = find_hwmon("rpi_volt", self.sys_root)
        alarm = read_decimal(d / "in0_lcrit_alarm") if d else None
        if alarm in (0, 1):
            out.signals.append({"id": "soc.undervoltage", "class": "state", "provenance": label_for(self.sys_root == "/sys"),
                                "ts": ts, "value": "active" if alarm else "ok", "states": {"ok": 0.0, "active": 1.0},
                                "source": str(d / "in0_lcrit_alarm"), "layer": "soc"})
        else:
            out.unavailable["soc.undervoltage"] = "no mailbox and no rpi_volt hwmon alarm"
        for _, sid, _ in BITS[1:]:
            out.unavailable[sid] = "needs the firmware mailbox"
        return out


def replay(text: str, ts: float, source: str = "capture") -> AdapterReading:
    """Signals from a captured `vcgencmd get_throttled` answer, labelled replayed."""
    return AdapterReading(signals=throttled_signals(parse_throttled(text), ts, "replayed", source))


def _main() -> None:  # pragma: no cover - live use on a board: python -m iaiso_integrations.gauge.broadcom.soc
    import json
    r = SocAdapter().read()
    now = time.time()
    print(json.dumps({"signals": r.signals, "unavailable": r.unavailable,
                      "result": r.evaluate(now, required=["soc.undervoltage"])}, indent=1))


if __name__ == "__main__":  # pragma: no cover
    _main()
