"""Generic Linux sources for the Pressure Gauge (battle 4, B4-SOC-D04/D05, B4-X-D01): thermal zones (metadata), hwmon
lookup, network-device error and drop counters (rate signals) for any interface, including b53/bcm_sf2 DSA switch ports
on Broadcom broadband and set-top SoCs, and Pressure Stall Information (PSI), the kernel's own vendor-neutral pressure
measure on Arm and x86 alike.

Sources (public kernel ABI): Documentation/ABI/testing/sysfs-class-thermal, sysfs-class-net-statistics,
sysfs-class-hwmon. `root` defaults to "/sys"; any other root labels readings "simulated" (B4-SOC-D06).
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from iaiso_integrations.gauge import AdapterReading, label_for, strict_input

__all__ = ["read_decimal", "thermal_zones", "find_hwmon", "NetdevSampler", "NETDEV_COUNTERS", "psi", "parse_psi"]

NETDEV_COUNTERS = ("rx_dropped", "tx_dropped", "rx_errors", "tx_errors")
_DECIMAL = re.compile(r"-?[0-9]{1,20}")
_SAFE_RE = re.compile(r"[A-Za-z0-9_.:@-]{1,64}")


class _SafeName:
    """Interface and zone names that become signal ids and path parts: printable, short, never '.' or '..'
    (B4-VER-n2: '..' as an interface name would have read /sys/class/statistics)."""
    @staticmethod
    def fullmatch(name: object) -> bool:
        return isinstance(name, str) and bool(_SAFE_RE.fullmatch(name)) and name not in (".", "..")


_SAFE_NAME = _SafeName()


def read_decimal(path: Path, signed: bool = False) -> int | None:
    """Strict: the whole file is one decimal and optional trailing whitespace, else None (iaiso-hw HW-D04 rule)."""
    try:
        text = path.read_text(encoding="ascii", errors="strict")
    except (OSError, UnicodeDecodeError):
        return None
    t = text.rstrip()
    if not _DECIMAL.fullmatch(t) or (t.startswith("-") and not signed):
        return None
    v = int(t)
    return v if -2 ** 63 <= v < 2 ** 64 else None


def thermal_zones(root: str = "/sys", now: float | None = None) -> AdapterReading:
    """Every thermal zone as a metadata signal in degrees C (never pressure: B4-IPG-D01)."""
    out = AdapterReading()
    base = Path(root) / "class" / "thermal"
    label = label_for(root == "/sys")
    ts = time.time() if now is None else now
    zones = sorted(base.glob("thermal_zone*")) if base.is_dir() else []
    if not zones:
        out.unavailable["thermal"] = f"no thermal zones under {base}"
    for z in zones:
        milli = read_decimal(z / "temp", signed=True)
        try:
            kind = (z / "type").read_text(encoding="ascii").strip()
        except (OSError, UnicodeDecodeError):
            kind = ""
        name = kind if _SAFE_NAME.fullmatch(kind) else z.name
        if milli is None:
            out.unavailable[f"thermal.{name}"] = f"{z / 'temp'} unreadable"
            continue
        out.signals.append({"id": f"thermal.{name}", "class": "metadata", "provenance": label, "ts": ts,
                            "value": milli / 1000.0, "unit": "C", "source": str(z / "temp"), "layer": "soc"})
    return out


def find_hwmon(name: str, root: str = "/sys") -> Path | None:
    """The hwmon directory whose `name` file is exactly `name` (e.g. 'rpi_volt'), or None."""
    base = Path(root) / "class" / "hwmon"
    if not base.is_dir():
        return None
    for d in sorted(base.glob("hwmon*")):
        try:
            if (d / "name").read_text(encoding="ascii").strip() == name:
                return d
        except (OSError, UnicodeDecodeError):
            continue
    return None


class NetdevSampler:
    """Rate signals from /sys/class/net/<if>/statistics. The first sample primes (no rates yet); each later sample
    gives one rate signal per interface and counter, from the previous sample. Width 64: a 32-bit kernel counter
    that wraps shows as a reset (contributes 0, listed), never as a spike (B4-SOC-D05)."""

    def __init__(self, interfaces: list[str] | None = None, root: str = "/sys", counters=NETDEV_COUNTERS,
                 scale: float = 10.0, max_age: float | None = None):
        if scale <= 0:
            raise ValueError("scale must be > 0 (events per second)")
        self.root, self.interfaces, self.counters, self.scale, self.max_age = root, interfaces, tuple(counters), scale, max_age
        self._prev: dict[str, tuple[int, float]] = {}

    def _ifaces(self) -> tuple[list[str], list[str]]:
        """(usable names, names refused by the safe-name rule)."""
        base = Path(self.root) / "class" / "net"
        if self.interfaces is not None:
            names = list(self.interfaces)
        else:
            names = sorted(p.name for p in base.iterdir()) if base.is_dir() else []
        ok = [i for i in names if _SAFE_NAME.fullmatch(i)]
        return ok, [i for i in names if not _SAFE_NAME.fullmatch(i)]

    def sample(self, now: float | None = None) -> AdapterReading:
        out = AdapterReading()
        ts = time.time() if now is None else now
        label = label_for(self.root == "/sys")
        ifaces, refused = self._ifaces()
        if refused:                                                        # battle 4 recheck F8: never silently
            out.unavailable["net.names"] = f"{len(refused)} interface name(s) outside [A-Za-z0-9_.:@-]{{1,64}}: " \
                + ", ".join(repr(str(n))[:40] for n in refused[:5])
        if not ifaces and not refused:
            out.unavailable["net"] = f"no interfaces under {Path(self.root) / 'class' / 'net'}"
        for iface in ifaces:
            for c in self.counters:
                sid = f"net.{iface}.{c}"
                path = Path(self.root) / "class" / "net" / iface / "statistics" / c
                v = read_decimal(path)
                if v is None:
                    out.unavailable[sid] = f"{path} unreadable"
                    self._prev.pop(sid, None)
                    continue
                prev = self._prev.get(sid)
                self._prev[sid] = (v, ts)
                if prev is None:
                    out.unavailable[sid] = "priming: first sample"
                    continue
                sig = {"id": sid, "class": "rate", "provenance": label, "ts": ts, "prev_ts": prev[1],
                       "prev_count": str(prev[0]), "count": str(v), "width": 64, "scale": self.scale,
                       "unit": "events/s", "source": str(path), "layer": "network"}
                if self.max_age is not None:
                    sig["max_age"] = self.max_age
                out.signals.append(sig)
        return out


# (resource, line, low, high): B4-X-D01 placeholders (B4-IPG-Q01). avg10 = percent of the last 10 s stalled.
PSI = (("cpu", "some", 0.2, 0.6), ("memory", "some", 0.2, 0.6), ("memory", "full", 0.05, 0.3),
       ("io", "some", 0.2, 0.6), ("io", "full", 0.05, 0.3))
_PSI_LINE = re.compile(r"(some|full) avg10=([0-9]{1,3}\.[0-9]{2}) avg60=([0-9]{1,3}\.[0-9]{2}) avg300=([0-9]{1,3}\.[0-9]{2}) total=([0-9]{1,20})")


@strict_input
def parse_psi(text: str) -> dict[str, float]:
    """{'some': avg10, 'full': avg10} from one /proc/pressure file. Strict: ValueError on any other line."""
    out: dict[str, float] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        m = _PSI_LINE.fullmatch(line.strip())
        if not m or m.group(1) in out:
            raise ValueError(f"not a PSI line: {line[:60]!r}")
        v = float(m.group(2))
        if v > 100.0:
            raise ValueError("avg10 above 100")
        out[m.group(1)] = v
    return out


def psi(root: str = "/proc", now: float | None = None) -> AdapterReading:
    """PSI occupancy signals (avg10 of 100). A missing line (cpu 'full' on older kernels) is unavailable, not zero."""
    out = AdapterReading()
    ts = time.time() if now is None else now
    label = label_for(root == "/proc")
    cache: dict[str, dict[str, float] | str] = {}
    for res, line, low, high in PSI:
        sid = f"psi.{res}.{line}"
        if res not in cache:
            path = Path(root) / "pressure" / res
            try:
                cache[res] = parse_psi(path.read_text(encoding="ascii"))
            except (OSError, UnicodeDecodeError, ValueError) as e:
                cache[res] = f"{path}: {e}"
        got = cache[res]
        if isinstance(got, str):
            out.unavailable[sid] = got
        elif line not in got:
            out.unavailable[sid] = f"no '{line}' line"
        else:
            out.signals.append({"id": sid, "class": "occupancy", "provenance": label, "ts": ts, "value": got[line],
                                "capacity": 100.0, "low": low, "high": high, "unit": "% stalled (avg10)",
                                "source": f"{root}/pressure/{res}", "layer": "os"})
    return out


def _demo() -> None:  # pragma: no cover - manual use: python -m iaiso_integrations.gauge.linux
    import json
    s = NetdevSampler()
    s.sample()
    time.sleep(1.0)
    r = s.sample().extend(thermal_zones())
    print(json.dumps({"signals": r.signals, "unavailable": r.unavailable, "result": r.evaluate(time.time())}, indent=1))


if __name__ == "__main__":  # pragma: no cover
    if os.name != "posix":
        raise SystemExit("Linux only")
    _demo()
