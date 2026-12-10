"""Hash-chained JSONL audit (CISA AI-in-OT principle 4: timestamps, inputs, outputs, the AI's own identity).

Each line: {"seq", "ts", "kind", "subject", "data", "prev", "hash"} where hash = SHA-256 over the line without
"hash", and prev = the previous line's hash. `iaiso-audit verify <file>` re-checks a chain offline."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from typing import Any, Callable

from .actions import canonical

GENESIS = "0" * 64


class AuditChain:
    def __init__(self, path: str | None = None, clock: Callable[[], float] = time.time, max_field: int = 4000,
                 on_event: Callable[[dict], None] | None = None):
        self.path, self.clock, self.max_field, self.on_event = path, clock, max_field, on_event
        self.events: list[dict] = []
        self._lock = threading.Lock()
        self._prev, self._seq = GENESIS, 0
        if path and os.path.exists(path):          # continue an existing chain after a restart
            ok, n, head = verify_chain(path)
            if not ok:
                raise ValueError(f"refusing to append to a broken audit chain: {path}")
            self._prev, self._seq = head, n

    def _clip(self, v: Any) -> Any:
        if isinstance(v, str) and len(v) > self.max_field:
            return v[: self.max_field] + f"...[{len(v) - self.max_field} more chars]"
        if isinstance(v, dict):
            return {k: self._clip(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [self._clip(x) for x in v]
        return v

    def append(self, kind: str, subject: str, data: dict) -> dict:
        with self._lock:
            rec = {"seq": self._seq + 1, "ts": round(self.clock(), 6), "kind": kind, "subject": subject,
                   "data": self._clip(json.loads(canonical(data))), "prev": self._prev}
            rec["hash"] = hashlib.sha256(canonical(rec).encode()).hexdigest()
            self._prev, self._seq = rec["hash"], rec["seq"]
            self.events.append(rec)
            if self.path:
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(canonical(rec) + "\n")
        if self.on_event:
            self.on_event(rec)
        return rec

    @property
    def head(self) -> str:
        return self._prev


def verify_chain(path: str) -> tuple[bool, int, str]:
    prev, n = GENESIS, 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            h = rec.pop("hash", None)
            if rec.get("prev") != prev or rec.get("seq") != n + 1:
                return False, n, prev
            if hashlib.sha256(canonical(rec).encode()).hexdigest() != h:
                return False, n, prev
            prev, n = h, n + 1
    return True, n, prev


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] != "verify":
        print("usage: iaiso-audit verify <audit.jsonl>")
        return 2
    ok, n, head = verify_chain(argv[1])
    print(json.dumps({"ok": ok, "events": n, "head": head}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
