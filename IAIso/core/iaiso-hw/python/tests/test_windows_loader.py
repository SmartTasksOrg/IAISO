"""Battle 3 round 2 (WIN-D01): the binding looks for iaiso_hw.dll on Windows and never loads from PATH or the CWD."""
from pathlib import Path

import iaiso_hw


def test_windows_candidates_name_the_dll(monkeypatch):
    monkeypatch.delenv("IAISO_HW_LIB", raising=False)
    monkeypatch.delenv("IAISO_ARM_LIB", raising=False)
    cands = [c for c in iaiso_hw._lib_candidates("win32") if c]
    assert cands and all(c.endswith("iaiso_hw.dll") for c in cands)
    assert any(Path(c).parent.name == "windows" for c in cands)
    assert all(Path(c).is_absolute() for c in cands)


def test_linux_candidates_unchanged(monkeypatch):
    monkeypatch.delenv("IAISO_HW_LIB", raising=False)
    monkeypatch.delenv("IAISO_ARM_LIB", raising=False)
    cands = [c for c in iaiso_hw._lib_candidates("linux") if c]
    assert cands and all(c.endswith("libiaiso_hw.so") for c in cands)


def test_relative_override_is_not_loaded(monkeypatch, tmp_path):
    """A relative IAISO_HW_LIB would resolve against the current directory: it is skipped, not loaded."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "libiaiso_hw.so").write_bytes(b"not a library")
    monkeypatch.setenv("IAISO_HW_LIB", "libiaiso_hw.so")
    cands = iaiso_hw._lib_candidates("linux")
    assert cands[0] == "libiaiso_hw.so" and not Path(cands[0]).is_absolute()
    lib = iaiso_hw._load()   # falls through to the absolute candidates (build/host), never the planted file
    assert lib.iaiso_capi_version().decode() == "0.4.0"


def test_old_override_name_is_a_fallback(monkeypatch):
    """0.4.0 rename: IAISO_ARM_LIB (0.3.x) is still read, after IAISO_HW_LIB, under the same absolute-path rule."""
    monkeypatch.setenv("IAISO_HW_LIB", "/opt/new/libiaiso_hw.so")
    monkeypatch.setenv("IAISO_ARM_LIB", "/opt/old/libiaiso_arm.so")
    cands = iaiso_hw._lib_candidates("linux")
    assert cands[:2] == ["/opt/new/libiaiso_hw.so", "/opt/old/libiaiso_arm.so"]


def test_import_iaiso_arm_is_the_same_module():
    """0.4.0 rename: `import iaiso_arm` gives the iaiso_hw module itself (patching either patches both)."""
    import iaiso_arm
    import iaiso_arm.fabric
    assert iaiso_arm is iaiso_hw and iaiso_arm.Governor is iaiso_hw.Governor and iaiso_arm.IaisoArmError is iaiso_hw.IaisoHwError
