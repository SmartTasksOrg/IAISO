"""cgroup v2 reader and governor check (K8S-D01). Files and keys: Documentation/admin-guide/cgroup-v2.rst (pinned).

Strict parsing: a file that exists but does not parse raises (a corrupted reading is not "no pressure"). A file that
does not exist (controller not enabled) is None. cgroup v1 is not supported and is reported as such."""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from pathlib import Path

from ..core.actions import Action, CheckResult
from ..core.governor import SignalWatch

_INT = re.compile(r"^(0|[1-9][0-9]{0,19})$")


class CgroupError(RuntimeError):
    pass


def _flat_keyed(text: str, path: str) -> dict[str, int]:
    out = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 2 or not _INT.match(parts[1]):
            raise CgroupError(f"{path}: malformed line {line[:60]!r}")
        out[parts[0]] = int(parts[1])
    return out


def _single(text: str, path: str) -> int | None:
    """One value: an integer, or 'max' (no limit) -> None."""
    v = text.strip()
    if v == "max":
        return None
    if not _INT.match(v):
        raise CgroupError(f"{path}: malformed value {v[:40]!r}")
    return int(v)


@dataclass(frozen=True)
class CgroupReading:
    path: str
    cpu_quota_cores: float | None      # cpu.max quota/period, None = no limit
    usage_usec: int | None
    throttled_usec: int | None
    nr_periods: int | None
    nr_throttled: int | None
    memory_current: int | None
    memory_max: int | None             # None = no limit
    oom_kill: int | None
    pids_current: int | None
    pids_max: int | None


class CgroupV2:
    def __init__(self, cgroup_dir: str | Path | None = None, *, root: str | Path = "/sys/fs/cgroup",
                 proc_self_cgroup: str | Path = "/proc/self/cgroup", signals: SignalWatch | None = None,
                 signal: str = "cgroup"):
        root = Path(root)
        if cgroup_dir is None:
            try:
                lines = Path(proc_self_cgroup).read_text(encoding="utf-8").splitlines()
            except OSError as e:
                raise CgroupError(f"cannot read {proc_self_cgroup}: {e}") from None
            v2 = [l for l in lines if l.startswith("0::")]
            if not v2:
                raise CgroupError("this process is not in a cgroup v2 hierarchy (cgroup v1 is not supported)")
            rel = v2[0][3:].strip().lstrip("/")
            if ".." in rel.split("/"):
                raise CgroupError("refusing a cgroup path with '..'")
            cgroup_dir = root / rel
            if not (cgroup_dir / "cgroup.controllers").is_file() and (root / "unified" / rel / "cgroup.controllers").is_file():
                cgroup_dir = root / "unified" / rel   # K8S-D03: hybrid hosts mount v2 here; v1 controllers stay v1
        self.dir = Path(cgroup_dir)
        if not (self.dir / "cgroup.controllers").is_file():
            raise CgroupError(f"{self.dir} is not a cgroup v2 directory")
        self.signals, self.signal = signals, signal
        self.latest: CgroupReading | None = None
        self._prev: CgroupReading | None = None
        self._lock = threading.Lock()
        if signals is not None:
            signals.watch(signal)

    def _read(self, name: str) -> str | None:
        try:
            return (self.dir / name).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def read(self) -> CgroupReading:
        quota = None
        cm = self._read("cpu.max")
        if cm is not None:
            parts = cm.split()
            if len(parts) != 2 or not _INT.match(parts[1]) or (parts[0] != "max" and not _INT.match(parts[0])):
                raise CgroupError(f"{self.dir}/cpu.max: malformed {cm.strip()[:40]!r}")
            quota = None if parts[0] == "max" else int(parts[0]) / int(parts[1])
        cs = self._read("cpu.stat")
        stat = _flat_keyed(cs, "cpu.stat") if cs is not None else {}
        me = self._read("memory.events")
        events = _flat_keyed(me, "memory.events") if me is not None else {}
        mc, mm, pc, pm = (self._read(n) for n in ("memory.current", "memory.max", "pids.current", "pids.max"))
        r = CgroupReading(str(self.dir), quota, stat.get("usage_usec"), stat.get("throttled_usec"), stat.get("nr_periods"),
                          stat.get("nr_throttled"), None if mc is None else _single(mc, "memory.current"),
                          None if mm is None else _single(mm, "memory.max"), events.get("oom_kill") if me is not None else None,
                          None if pc is None else _single(pc, "pids.current"), None if pm is None else _single(pm, "pids.max"))
        with self._lock:
            self._prev, self.latest = self.latest, r
        if self.signals is not None:
            self.signals.touch(self.signal)
        return r

    def window(self) -> tuple[CgroupReading | None, CgroupReading | None]:
        with self._lock:
            return self._prev, self.latest


def cgroup_check(cg: CgroupV2, *, throttle_risk_at: float = 0.25, memory_risk_at: float = 0.8):
    """Risk from CPU throttling in the last window (share of periods throttled), memory use against memory.max and
    pids against pids.max; a new OOM kill since the previous reading is an intervention point."""

    def cgroup_pressure(action: Action) -> CheckResult:
        prev, cur = cg.window()
        if cur is None:
            return CheckResult()
        risk, why, esc = 0.0, [], False
        if prev is not None and None not in (prev.nr_periods, cur.nr_periods, prev.nr_throttled, cur.nr_throttled):
            dp = cur.nr_periods - prev.nr_periods
            if dp > 0:
                share = (cur.nr_throttled - prev.nr_throttled) / dp
                risk = max(risk, min(1.0, share / throttle_risk_at) if throttle_risk_at > 0 else 0.0)
                if share >= throttle_risk_at:
                    why.append(f"CPU throttled in {share:.0%} of periods")
        if cur.memory_current is not None and cur.memory_max:
            frac = cur.memory_current / cur.memory_max
            risk = max(risk, max(0.0, (frac - memory_risk_at) / (1 - memory_risk_at)))
            if frac >= memory_risk_at:
                why.append(f"memory at {frac:.0%} of its limit")
        if cur.pids_current is not None and cur.pids_max:
            risk = max(risk, max(0.0, (cur.pids_current / cur.pids_max - 0.8) / 0.2))
        if prev is not None and prev.oom_kill is not None and cur.oom_kill is not None and cur.oom_kill > prev.oom_kill:
            esc = True
            why.append(f"{cur.oom_kill - prev.oom_kill} OOM kill(s) in this cgroup")
        return CheckResult(False, "; ".join(why), min(1.0, risk), esc)
    return cgroup_pressure
