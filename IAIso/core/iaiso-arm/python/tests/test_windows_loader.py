"""Battle 3 round 2 (WIN-D01): the binding looks for iaiso_arm.dll on Windows and never loads from PATH or the CWD."""
from pathlib import Path

import iaiso_arm


def test_windows_candidates_name_the_dll(monkeypatch):
    monkeypatch.delenv("IAISO_ARM_LIB", raising=False)
    cands = [c for c in iaiso_arm._lib_candidates("win32") if c]
    assert cands and all(c.endswith("iaiso_arm.dll") for c in cands)
    assert any(Path(c).parent.name == "windows" for c in cands)
    assert all(Path(c).is_absolute() for c in cands)


def test_linux_candidates_unchanged(monkeypatch):
    monkeypatch.delenv("IAISO_ARM_LIB", raising=False)
    cands = [c for c in iaiso_arm._lib_candidates("linux") if c]
    assert cands and all(c.endswith("libiaiso_arm.so") for c in cands)


def test_relative_override_is_not_loaded(monkeypatch, tmp_path):
    """A relative IAISO_ARM_LIB would resolve against the current directory: it is skipped, not loaded."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "libiaiso_arm.so").write_bytes(b"not a library")
    monkeypatch.setenv("IAISO_ARM_LIB", "libiaiso_arm.so")
    cands = iaiso_arm._lib_candidates("linux")
    assert cands[0] == "libiaiso_arm.so" and not Path(cands[0]).is_absolute()
    lib = iaiso_arm._load()   # falls through to the absolute candidates (build/host), never the planted file
    assert lib.iaiso_capi_version().decode() == "0.3.0"
