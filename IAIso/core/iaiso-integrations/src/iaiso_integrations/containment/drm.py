"""Per-process GPU engine time from Linux DRM fdinfo (K8S-D01). Keys: Documentation/gpu/drm-usage-stats.rst (pinned):
drm-driver, drm-pdev, drm-client-id, drm-engine-<name>: <uint> ns, drm-cycles-<name>, drm-total-<region>.

One DRM client can appear under several file descriptors (dup, fork): clients are de-duplicated by
(drm-pdev, drm-client-id), as the document requires. Unreadable processes (other users) are skipped and counted."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

_ENGINE = re.compile(r"^drm-engine-([a-zA-Z0-9_-]+):\s+([0-9]{1,20})\s+ns$")
_CYCLES = re.compile(r"^drm-cycles-([a-zA-Z0-9_-]+):\s+([0-9]{1,20})$")
_MEM = re.compile(r"^drm-total-([a-zA-Z0-9_-]+):\s+([0-9]{1,20})\s*(KiB|MiB)?$")


@dataclass
class DrmClient:
    pid: int
    driver: str
    pdev: str
    client_id: str
    engine_ns: dict[str, int] = field(default_factory=dict)
    cycles: dict[str, int] = field(default_factory=dict)
    memory_bytes: dict[str, int] = field(default_factory=dict)


def parse_fdinfo(text: str) -> dict | None:
    """One fdinfo file -> fields, or None when it is not a DRM client."""
    d: dict = {"engine_ns": {}, "cycles": {}, "memory_bytes": {}}
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("drm-driver:"):
            d["driver"] = line.split(":", 1)[1].strip()
        elif line.startswith("drm-pdev:"):
            d["pdev"] = line.split(":", 1)[1].strip()
        elif line.startswith("drm-client-id:"):
            d["client_id"] = line.split(":", 1)[1].strip()
        elif (m := _ENGINE.match(line)):
            d["engine_ns"][m.group(1)] = int(m.group(2))
        elif (m := _CYCLES.match(line)):
            d["cycles"][m.group(1)] = int(m.group(2))
        elif (m := _MEM.match(line)):
            mult = {"KiB": 1024, "MiB": 1024 * 1024}.get(m.group(3) or "", 1)
            d["memory_bytes"][m.group(1)] = int(m.group(2)) * mult
    return d if "driver" in d and "client_id" in d else None


def drm_clients(pids: list[int] | None = None, proc: str | Path = "/proc") -> tuple[list[DrmClient], int]:
    """(clients, processes skipped for permission). pids None = every process this user may read."""
    proc = Path(proc)
    if pids is None:
        pids = sorted(int(p.name) for p in proc.iterdir() if p.name.isdigit()) if proc.is_dir() else []
    seen: dict[tuple[str, str, str], DrmClient] = {}
    skipped = 0
    for pid in pids:
        fd_dir = proc / str(int(pid)) / "fdinfo"
        try:
            # numeric fd order: directory order differs by filesystem (tmpfs vs ext4 on CI runners)
            entries = sorted(fd_dir.iterdir(), key=lambda x: (not x.name.isdigit(), int(x.name) if x.name.isdigit() else 0, x.name))
        except PermissionError:
            skipped += 1
            continue
        except OSError:
            continue
        for e in entries:
            try:
                d = parse_fdinfo(e.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            if d is None:
                continue
            key = (d["driver"], d.get("pdev", ""), d["client_id"])
            if key in seen:
                # duplicate fds of one client: keep the highest reading per counter (they only grow), so the
                # result never depends on which fd is read first (PR #65 CI: stale dup read first -> share 0)
                c = seen[key]
                for mine, theirs in ((c.engine_ns, d["engine_ns"]), (c.cycles, d["cycles"]), (c.memory_bytes, d["memory_bytes"])):
                    for k, v in theirs.items():
                        mine[k] = max(mine.get(k, v), v)
                continue
            seen[key] = DrmClient(int(pid), d["driver"], d.get("pdev", ""), d["client_id"], d["engine_ns"],
                                  d["cycles"], d["memory_bytes"])
    return list(seen.values()), skipped


def engine_busy_share(before: list[DrmClient], after: list[DrmClient], window_ns: int) -> dict[int, float]:
    """pid -> busiest engine's busy share in the window (0..1 per engine; summed over a pid's clients)."""
    if window_ns <= 0:
        raise ValueError("window must be positive")
    prev = {(c.driver, c.pdev, c.client_id): c for c in before}
    busy: dict[tuple[int, str], int] = {}
    for c in after:
        p = prev.get((c.driver, c.pdev, c.client_id))
        for eng, ns in c.engine_ns.items():
            base = p.engine_ns.get(eng, 0) if p else ns   # a client that appeared mid-window contributes from now on
            if ns >= base:
                busy[(c.pid, eng)] = busy.get((c.pid, eng), 0) + (ns - base)
    out: dict[int, float] = {}
    for (pid, _eng), ns in busy.items():
        out[pid] = max(out.get(pid, 0.0), min(1.0, ns / window_ns))
    return out


__all__ = ["DrmClient", "parse_fdinfo", "drm_clients", "engine_busy_share"]
