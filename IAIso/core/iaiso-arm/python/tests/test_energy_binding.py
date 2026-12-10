"""Energy providers through the C API and the Python binding (battle 2 round 2, gate HW1)."""
import os
import tempfile

import pytest

from iaiso_arm import Governor

LIBDIR = os.path.dirname(os.environ.get("IAISO_ARM_LIB", ""))
FAKE = os.path.join(LIBDIR, "fake_nvml.so")
pytestmark = pytest.mark.skipif(not os.path.exists(FAKE), reason="build/host/fake_nvml.so not built (make test-python builds it)")


def _trace(d):
    p = os.path.join(d, "t.csv")
    with open(p, "w") as f:
        f.write("# 8th column: cumulative microjoules\n")
        for i in range(60):
            f.write(f"{i * 10_000_000},{i * 30_000_000},{i * 60_000_000},{i * 3_000_000},0,0,71,{i * 2_000_000}\n")
    return p


def test_combo_replay_plus_fake_nvml_is_labelled_and_named(monkeypatch):
    monkeypatch.setenv("IAISO_NVML_LIB", FAKE)
    with tempfile.TemporaryDirectory() as d:
        g = Governor(physical={}, provider=f"combo:replay:{_trace(d)},nvml")
        assert g.provider_name == "combo(replay+nvml)"
        assert g.provider_kind == "replayed"          # the least trusted child labels the whole reading
        g.step(tokens=1)
        g.step(tokens=1)


def test_nvml_alone_is_simulated_with_the_fake_library(monkeypatch):
    monkeypatch.setenv("IAISO_NVML_LIB", FAKE)
    g = Governor(physical={}, provider="nvml")
    assert g.provider_name == "nvml" and g.provider_kind == "simulated"


def test_replay_energy_column_adds_physical_pressure():
    with tempfile.TemporaryDirectory() as d:
        g = Governor(logical={}, physical={"token_coefficient": 0.001, "dissipation_per_step": 0.0}, provider=f"replay:{_trace(d)}")
        outs = [g.step(tokens=0) for _ in range(20)]
        assert any(o != "ok" for o in outs) or g.physical_pressure > 0


def test_unknown_and_bad_specs_fail_with_a_reason():
    for spec, needle in (("nvml:999", "expects"), ("combo:", "no provider"), ("combo:perf,perf,perf,perf,perf", "")):
        with pytest.raises(Exception) as e:
            Governor(physical={}, provider=spec)
        assert needle in str(e.value)


def test_rapl_with_a_fixture_root_is_simulated():
    with tempfile.TemporaryDirectory() as d:
        z = os.path.join(d, "class/powercap/intel-rapl:0")
        os.makedirs(z)
        for name, val in (("name", "package-0"), ("energy_uj", "1000"), ("max_energy_range_uj", "262143328850")):
            with open(os.path.join(z, name), "w") as f:
                f.write(val + "\n")
        g = Governor(physical={}, provider=f"rapl:{d}")
        assert g.provider_name == "rapl" and g.provider_kind == "simulated"
