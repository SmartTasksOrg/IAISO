"""Governed NC program upload (design R1 verdict nc-program-upload; gates CNC2).

The action names the machine, the program name and the SHA-256 of the exact bytes; approvals bind that digest. The
bytes the checks read are the bytes sent: the uploader keeps the one immutable bytes object from proposal to send.
Optionally the consent token itself must carry the program hash (metadata program_sha256), so a token issued for
one program cannot upload another. The uploader never selects or starts a program."""
from __future__ import annotations

import asyncio
import hashlib
import os
import re
import tempfile
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Protocol

from ..core import Action, ActionGovernor, CheckResult, Decision, Verdict
from ..core.actions import scope_segment
from .program import ProgramReport, ProgramRules, check_program

_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$")


class ProgramTransport(Protocol):
    async def send(self, name: str, data: bytes) -> str: ...


class LocalDirectoryTransport:
    """Drop folder (a DNC share the control or its DNC software reads). Atomic rename; no overwrite by default."""

    def __init__(self, directory: str, allow_overwrite: bool = False):
        self.directory, self.allow_overwrite = directory, allow_overwrite

    async def send(self, name: str, data: bytes) -> str:
        dst = os.path.join(self.directory, name)
        if os.path.realpath(os.path.dirname(dst)) != os.path.realpath(self.directory):
            raise ValueError("program name escapes the drop folder")
        if os.path.exists(dst) and not self.allow_overwrite:
            raise FileExistsError(f"{name} exists on the machine share; overwriting is disabled")
        fd, tmp = tempfile.mkstemp(dir=self.directory, prefix=".iaiso-")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, dst)
        return dst


@dataclass
class UploadResult:
    verdict: Verdict
    sent: bool
    dry_run: bool
    sha256: str
    report: ProgramReport | None
    location: str | None = None


class GovernedUploader:
    def __init__(self, governor: ActionGovernor, transport: ProgramTransport | None, machine: str,
                 rules: ProgramRules | None = None, *, dialect: str = "auto",
                 state: Callable[[], Awaitable[dict] | dict] | None = None, require_program_hash_in_token: bool = False,
                 allow_send: bool = False):
        self.governor, self.transport, self.machine = governor, transport, scope_segment(machine)
        self.rules, self.dialect, self.state = rules or ProgramRules(), dialect, state
        self.require_hash, self.allow_send = require_program_hash_in_token, allow_send
        self._pending: dict[str, tuple[bytes, ProgramReport, dict, str | None]] = {}
        self._serial = asyncio.Lock()
        governor.checks.append(self._check)

    def _check(self, action: Action) -> CheckResult:
        if action.kind != "cnc.upload" or action.args.get("machine") != self.machine:
            return CheckResult()
        sha = action.args.get("sha256")
        data, rep, st, token = self._pending.get(sha, (None, None, {}, None))
        if data is None:
            return CheckResult(True, "no program bytes for this hash", 1.0)
        if st.get("_state_error"):
            return CheckResult(True, f"machine state unavailable ({st['_state_error']})", 1.0)
        if not _NAME.match(action.args.get("program", "")):
            return CheckResult(True, "program name must match [A-Za-z0-9_][A-Za-z0-9_.-]{0,63} (no paths)", 1.0)
        if self.require_hash:
            md = {}
            try:
                md = self.governor.verifier.verify(token, execution_id=self.governor.execution_id).metadata or {}
            except Exception:
                pass
            if md.get("program_sha256") != sha:
                return CheckResult(True, "consent token is not bound to this program's SHA-256", 1.0)
        if st.get("ActiveProgram") == action.args["program"] and str(st.get("ChannelState", st.get("Execution", ""))).upper() == "ACTIVE":   # umati ChannelState Active / MTConnect Execution ACTIVE
            return CheckResult(True, "refusing to replace the program the machine is running", 1.0)
        if st.get("faults"):
            return CheckResult(False, f"machine reports faults {st['faults']}", 0.5, escalate=True)
        if rep.denials:
            return CheckResult(True, "; ".join(rep.denials[:5]), 1.0)
        if rep.escalations:
            return CheckResult(False, "; ".join(rep.escalations[:5]), rep.risk, escalate=True)
        return CheckResult(False, "", rep.risk)

    async def propose_upload(self, agent_id: str, program: str, data: bytes, *, token: str | None = None,
                             approval: str | None = None) -> UploadResult:
        if not isinstance(data, bytes):
            raise TypeError("program must be bytes (the exact bytes that will be sent)")
        async with self._serial:
            sha = hashlib.sha256(data).hexdigest()
            rep = check_program(data, self.rules, self.dialect)
            st: dict = {}
            if self.state is not None:
                try:              # CNC-D05: a machine whose state cannot be read is not uploaded to (fail closed)
                    s = self.state()
                    st = await s if asyncio.iscoroutine(s) else s
                except Exception as e:
                    st = {"_state_error": f"{type(e).__name__}: {e}"}
            self._pending[sha] = (data, rep, st, token)
            try:
                action = Action("cnc.upload", f"{self.machine}/{program}", f"cnc.upload.{self.machine}", agent_id,
                                {"machine": self.machine, "program": program, "sha256": sha, "bytes": len(data),
                                 "dialect": rep.dialect, "denials": rep.denials[:20], "escalations": rep.escalations[:20]})
                v = self.governor.evaluate(action, token=token, approval=approval)
                if v.decision != Decision.ALLOW:
                    return UploadResult(v, False, not self.allow_send, sha, rep)
                if not self.allow_send or self.transport is None:
                    self.governor.audit.append("cnc.upload.dry_run", agent_id, {"digest": v.action_digest, "sha256": sha})
                    return UploadResult(v, False, True, sha, rep)
                loc = await self.transport.send(program, data)            # the same bytes object that was checked
                self.governor.audit.append("action.executed", agent_id, {"digest": v.action_digest, "sha256": sha, "location": loc})
                return UploadResult(v, True, False, sha, rep, loc)
            finally:
                self._pending.pop(sha, None)
