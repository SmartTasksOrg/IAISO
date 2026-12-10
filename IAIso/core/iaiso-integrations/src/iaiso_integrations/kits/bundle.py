"""Package a kit results folder to send back as evidence, with redaction (battle 2 round 6).

  python -m iaiso_integrations.kits.bundle iaiso-ot-kit-results [--host plc-hall-3 --host tnc7-cell2 ...] [--redact-audit]

- Text files (UTF-8 or UTF-16) and file names: every IPv4 address except 127.0.0.1 and 0.0.0.0 (a four-part version
  number is redacted too), IPv6 addresses (and MAC addresses, which look alike), the given host names, this machine's
  host name and user name, user names in home paths and e-mail addresses are replaced with stable placeholders
  (host-1, ip-1, ip6-1, /home/<user>, mail-1@example.invalid). Credentials in URLs (anything before '@' in
  scheme://...@host), values of settings whose name contains pass, pwd, secret, token, key, credential, auth, cookie,
  session, private, signing, pw, pin, hmac, response or nonce (quoted, escaped or not), XML elements with such names,
  command-line '-p <x>' and '--password' values, .netrc-style 'password x', bearer tokens, JWTs and AWS-style access
  keys become <redacted> (KIT-D01, KIT-D02, KIT-D03). It over-redacts rather than under-redacts. Symbolic links are refused.
- Host names you do not pass with --host and that are not this machine's are NOT found: pass every one.
- audit.jsonl is hash-chained: editing it breaks verification. By default it is copied unchanged and
  REDACTION_REPORT.txt lists what in it would have been redacted, so you decide. --redact-audit writes a redacted copy
  instead and records the original chain head and record count (the copy then no longer verifies, by design).
- Refused outright: PEM, OpenSSH, PGP and PuTTY private keys, .der/.ppk/.jks/.keystore/.p12/.pfx/.key files (a DER
  file may hold a private key; send certificates separately if needed), .env files, files over 50 MB, and binary files
  unless --include-binary is given (they cannot be redacted).
- Writes <folder>.zip with SHA256SUMS inside. Nothing is uploaded anywhere."""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import re
import socket
import sys
import zipfile
from pathlib import Path

from ..core import verify_chain

MAX_FILE = 50 * 1024 * 1024
_OCT = r"0*(?:25[0-5]|2[0-4]\d|1?\d?\d)"            # KIT-D02: zero-padded octets too (010.020.004.017)
_IPV4 = re.compile(rf"(?<![\d.])({_OCT}(?:\.{_OCT}){{3}})(?!\d|\.\d)")
_IPV6 = re.compile(r"(?<![\w:.])[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?:%\w+)?(?![\w:])")
_URL_CRED = re.compile(r"\b([A-Za-z][A-Za-z0-9+.-]*://)([^@\s\"'<>]*)@(?=[A-Za-z0-9.\-\[\]%]+(?::\d+)?(?![A-Za-z0-9.\-\[\]%@]))")
_SECRET_NAME = (r"[A-Za-z0-9_.-]*(?:pass|pwd|pw|pin|hmac|secret|token|key|credential|auth|cookie|session|private|signing|"
                r"response|nonce)[A-Za-z0-9_.-]*")
_KV_SECRET = re.compile(r"(?i)(?<![A-Za-z0-9])([\"']?" + _SECRET_NAME + r"[\"']?)(\s*[:=]\s*)"
                        r"(\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|[^\s,;}\]\n]+(?:[ \t]+(?![A-Za-z0-9_.-]+\s*[:=])[^\s,;}\]\n#]+)*)")
_NETRC = re.compile(r"(?i)\b(password|passwd|passphrase|secret)(\s+)(?![:=])(\S+)")
_XML_SECRET = re.compile(r"(?i)<(" + _SECRET_NAME + r")(\s[^>]*)?>([^<]*)</\1>")
_CLI_SECRET = re.compile(r"(?i)(\s-p\s*|\s--password[= ]\s*|\s-P\s+)(?=\S)(\S+)")
_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}")
_AWS = re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")
# KIT-D04: vendor tokens recognisable without a setting name (GitHub, Slack, OpenAI/Anthropic-style, GitLab, Google)
_VENDOR = re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[abposr]-[A-Za-z0-9-]{10,}|"
                     r"sk-[A-Za-z0-9_-]{20,}|glpat-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,})")
_TOKEN_WORD = re.compile(r"(?i)\b(token|bearer|apikey|api_key)(\s+)(?![:=])([A-Za-z0-9._~+/=-]{16,})")
_HOME = re.compile(r"(/home/|/Users/|[A-Za-z]:\\\\Users\\\\|[A-Za-z]:\\Users\\)([^/\\\s\"']+)")
_MAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SECRET_MARKERS = (b"PRIVATE KEY-----", b"BEGIN OPENSSH PRIVATE KEY", b"BEGIN PGP PRIVATE KEY", b"PuTTY-User-Key-File")
_SECRET_NAMES = re.compile(r"(^\.env(\..*)?$|\.(key|p12|pfx|der|ppk|jks|keystore|kdb)$|id_rsa|id_ed25519|id_ecdsa)", re.I)
_KEEP_IPS = {"127.0.0.1", "0.0.0.0"}


class Redactor:
    def __init__(self, hosts: list[str]):
        names = set()
        for h in hosts:
            if h and len(h) > 2:
                names.add(h)
                if "." in h and len(h.split(".")[0]) > 3:      # KIT-D01: the short name of an FQDN too
                    names.add(h.split(".")[0])
        self.hosts = sorted(names, key=len, reverse=True)
        self.map: dict[str, str] = {}
        self.found: dict[str, int] = {}

    def _ph(self, kind: str, value: str) -> str:
        if value not in self.map:
            self.map[value] = f"{kind}-{sum(1 for v in self.map.values() if v.startswith(kind + '-')) + 1}"
        self.found[value] = self.found.get(value, 0) + 1
        return self.map[value]

    def text(self, s: str) -> str:
        for h in self.hosts:
            s = re.sub(rf"(?<![A-Za-z0-9.]){re.escape(h)}(?![A-Za-z0-9])", lambda m: self._ph("host", m.group(0)), s, flags=re.I)

        def ip(m):
            v = m.group(1)
            if v in _KEEP_IPS:
                return v
            return self._ph("ip", v)
        s = _URL_CRED.sub(lambda m: m.group(1) + "<redacted>@", s)
        s = _KV_SECRET.sub(lambda m: m.group(1) + m.group(2) + "<redacted>", s)
        s = _NETRC.sub(lambda m: m.group(1) + m.group(2) + "<redacted>", s)
        s = _XML_SECRET.sub(lambda m: f"<{m.group(1)}{m.group(2) or ''}><redacted></{m.group(1)}>", s)
        s = _CLI_SECRET.sub(lambda m: m.group(1) + "<redacted>", s)
        s = _BEARER.sub(lambda m: m.group(1) + " <redacted>", s)
        s = _JWT.sub("<redacted-jwt>", s)
        s = _AWS.sub("<redacted-key>", s)
        s = _VENDOR.sub("<redacted-token>", s)
        s = _TOKEN_WORD.sub(lambda m: m.group(1) + m.group(2) + "<redacted>", s)
        s = _IPV4.sub(ip, s)
        s = _IPV6.sub(lambda m: m.group(0) if m.group(0) in ("::1", "::") or (m.group(0).count(":") < 3 and "::" not in m.group(0))
                      or not re.search(r"[0-9A-Fa-f]", m.group(0)) else self._ph("ip6", m.group(0)), s)
        s = _HOME.sub(lambda m: m.group(0) if m.group(2) == "<user>" else (self._ph("user", m.group(2)), m.group(1) + "<user>")[1], s)
        s = _MAIL.sub(lambda m: self._ph("mail", m.group(0)) + "@example.invalid", s)
        return s


def _decode(b: bytes) -> tuple[str, str] | None:
    """(text, encoding) for UTF-8 or BOM-marked UTF-16 text; None for anything else (KIT-D01: UTF-16 logs were copied
    unredacted as binary)."""
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            return b.decode("utf-16"), "utf-16"
        except UnicodeDecodeError:
            return None
    if b"\x00" in b[:8192]:
        return None
    try:
        return b.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return None


def bundle(folder: str, hosts: list[str], redact_audit: bool = False, out: str | None = None,
           include_binary: bool = False) -> dict:
    src = Path(folder)
    if not src.is_dir():
        raise SystemExit(f"{folder} is not a folder")
    try:
        user = getpass.getuser()
    except Exception:
        user = ""
    red = Redactor(list(hosts) + [socket.gethostname(), socket.getfqdn(), user])
    files, refused, report = {}, [], []
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src).as_posix()
        name = red.text(rel)                       # KIT-D01: host names and IPs in file names
        if p.is_symlink() or any(q.is_symlink() for q in p.relative_to(src).parents if str(q) != "." and (src / q).is_symlink()):
            refused.append(f"{name}: symbolic link; not followed (it could pull in any file, KIT-D02)")
            continue
        if not p.is_file():
            continue
        b = p.read_bytes()
        dec = _decode(b)
        text_bytes = dec[0].encode("utf-8") if dec else b
        if _SECRET_NAMES.search(p.name) or any(m in text_bytes for m in _SECRET_MARKERS):
            refused.append(f"{name}: looks like a secret (key, keystore or .env); not included")
            continue
        if len(b) > MAX_FILE:
            refused.append(f"{name}: larger than {MAX_FILE} bytes; not included")
            continue
        if dec is None:
            if include_binary:
                files[name] = b
                report.append(f"{name}: binary, copied unchanged (NOT redacted; --include-binary)")
            else:
                refused.append(f"{name}: binary, cannot be redacted; not included (use --include-binary to add it unchanged)")
            continue
        t, enc = dec
        if p.name == "audit.jsonl" and not redact_audit:
            before = dict(red.found)
            red.text(t)
            hits = {k: v - before.get(k, 0) for k, v in red.found.items() if v - before.get(k, 0)}
            files[name] = b
            report.append(f"{name}: hash-chained, copied unchanged; contains {len(hits)} value(s) that would be redacted: "
                          + ", ".join(sorted(red.map[k] for k in hits)) + (" (use --redact-audit to redact a copy)" if hits else ""))
            continue
        if p.name == "audit.jsonl":
            ok, n, why = verify_chain(str(p))
            head = json.loads(t.strip().splitlines()[-1]).get("hash") if t.strip() else None
            report.append(f"{name}: REDACTED COPY; original chain verified={ok} records={n} head={head} ({why}). "
                          "The copy does not verify; keep the original to prove it.")
        files[name] = red.text(t).encode(enc)
    report.append("placeholders: " + ", ".join(f"{v}" for v in sorted(set(red.map.values()))))
    files["REDACTION_REPORT.txt"] = ("\n".join(refused + report) + "\n").encode()
    sums = "".join(f"{hashlib.sha256(files[k]).hexdigest()}  {k}\n" for k in sorted(files))
    files["SHA256SUMS"] = sums.encode()
    root = red.text(src.name)
    zpath = Path(out or str(src.resolve().parent / root) + ".zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for k in sorted(files):
            z.writestr(f"{root}/{k}", files[k])
    return {"zip": str(zpath), "files": len(files), "refused": refused, "placeholders": len(set(red.map.values()))}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--host", action="append", default=[], help="a host name to redact (repeatable)")
    ap.add_argument("--redact-audit", action="store_true")
    ap.add_argument("--include-binary", action="store_true", help="add binary files unchanged (they are not redacted)")
    ap.add_argument("--zip")
    a = ap.parse_args(argv)
    r = bundle(a.folder, a.host, a.redact_audit, a.zip, a.include_binary)
    print(json.dumps(r, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
