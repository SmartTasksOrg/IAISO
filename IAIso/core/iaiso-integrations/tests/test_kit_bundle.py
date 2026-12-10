"""Kit results bundler (battle 2 round 6): redaction, refusal of secrets, audit chain left verifiable by default."""
import json
import zipfile

from iaiso_integrations.core import AuditChain, verify_chain
from iaiso_integrations.kits.bundle import bundle


# Dummy key blocks are assembled at run time so secret scanners (gitleaks, push protection) do not flag this file.
_PK = "-----BEGIN " + "PRIVATE KEY-----"
_PK_END = "-----END " + "PRIVATE KEY-----"
_RSA = "-----BEGIN RSA " + "PRIVATE KEY-----"


def _make(tmp_path):
    d = tmp_path / "iaiso-ot-kit-results"
    d.mkdir()
    (d / "results.json").write_text(json.dumps({"url": "opc.tcp://plc-hall-3.corp.example:4840", "peer": "10.20.4.17",
                                                "log": "/home/jsmith/kit/run.log", "contact": "j.smith@corp.example",
                                                "local": "127.0.0.1"}))
    a = AuditChain(str(d / "audit.jsonl"))
    a.append("kit.sample", "kit", {"url": "opc.tcp://10.20.4.17:4840"})
    (d / "client.key").write_text(f"{_PK}\nAAAA\n{_PK_END}\n")
    (d / ".env").write_text("OPC_PASSWORD=hunter2\n")
    (d / "notes.txt").write_text(f"cert below\n{_RSA}\nxx\n")
    return d


def _read(zpath):
    with zipfile.ZipFile(zpath) as z:
        return {n.split("/", 1)[1]: z.read(n) for n in z.namelist()}


def test_bundle_redacts_and_refuses_secrets(tmp_path):
    d = _make(tmp_path)
    r = bundle(str(d), ["plc-hall-3.corp.example"])
    files = _read(r["zip"])
    assert set(files) == {"results.json", "audit.jsonl", "REDACTION_REPORT.txt", "SHA256SUMS"}
    res = files["results.json"].decode()
    for secret in ("plc-hall-3", "10.20.4.17", "jsmith", "j.smith@corp.example"):
        assert secret not in res
    assert "127.0.0.1" in res and "/home/<user>/kit" in res
    rep = files["REDACTION_REPORT.txt"].decode()
    assert "client.key" in rep and ".env" in rep and "notes.txt" in rep
    assert b"hunter2" not in b"".join(files.values()) and b"PRIVATE KEY" not in b"".join(files.values())
    import hashlib
    for line in files["SHA256SUMS"].decode().splitlines():
        h, name = line.split("  ", 1)
        assert hashlib.sha256(files[name]).hexdigest() == h


def test_audit_left_verifiable_unless_asked(tmp_path):
    d = _make(tmp_path)
    files = _read(bundle(str(d), [])["zip"])
    (tmp_path / "copy.jsonl").write_bytes(files["audit.jsonl"])
    assert verify_chain(str(tmp_path / "copy.jsonl"))[0]
    assert "would be redacted" in files["REDACTION_REPORT.txt"].decode()
    files = _read(bundle(str(d), [], redact_audit=True, out=str(tmp_path / "r.zip"))["zip"])
    assert b"10.20.4.17" not in files["audit.jsonl"]
    assert "REDACTED COPY; original chain verified=True" in files["REDACTION_REPORT.txt"].decode()
