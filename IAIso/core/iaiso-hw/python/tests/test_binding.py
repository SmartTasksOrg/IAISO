"""Python binding tests: differential against the iaiso Python reference, hostile inputs, AuditEvent bridge,
Layer 0 through the binding, and the SmartFabric fingerprint (FAB-I-006 cannot be passed by a flag)."""
import json
import random
import subprocess
import sys

import pytest

from iaiso_hw import Governor, library_version
from iaiso_hw import fabric


def _reference(cfg: dict, steps, clock):
    from iaiso.audit import MemorySink
    from iaiso.core.engine import PressureConfig, PressureEngine, StepInput
    it = iter(clock)
    eng = PressureEngine(PressureConfig(**cfg), execution_id="diff", audit_sink=MemorySink(), clock=lambda: next(it))
    out = []
    for s in steps:
        o = eng.step(StepInput(**s))
        out.append((o.value, eng.pressure, eng.lifecycle.value))
    return out


@pytest.mark.parametrize("seed", range(60))
def test_differential_against_python_reference(seed):
    rnd = random.Random(seed)
    cfg = {"escalation_threshold": rnd.uniform(0.3, 0.8), "dissipation_per_step": rnd.uniform(0, 0.05),
           "dissipation_per_second": rnd.choice([0.0, 0.01]), "token_coefficient": rnd.uniform(0, 0.05),
           "tool_coefficient": rnd.uniform(0, 0.2), "depth_coefficient": rnd.uniform(0, 0.1),
           "post_release_lock": rnd.random() < 0.5, "max_total_steps": rnd.choice([0, 0, 25])}
    cfg["release_threshold"] = min(1.0, cfg["escalation_threshold"] + rnd.uniform(0.05, 0.3))
    steps = [{"tokens": rnd.choice([0, rnd.randrange(0, 5000)]), "tool_calls": rnd.randrange(0, 3),
              "depth": rnd.randrange(0, 3)} for _ in range(40)]
    clock = [0.0] + [round(0.1 * (i + 1) + rnd.random() * 0.05, 6) for i in range(len(steps))]
    ref = _reference(cfg, steps, clock)
    g = Governor(logical=cfg, manual_clock=True, execution_id="diff")   # manual clock starts at 0.0 == clock[0]
    got = []
    for i, s in enumerate(steps):
        g.set_time(clock[i + 1])
        o = g.step(**s)
        got.append((o, g.pressure, g.lifecycle))
    for i, (a, b) in enumerate(zip(ref, got)):
        assert a[0] == b[0] and a[2] == b[2] and abs(a[1] - b[1]) <= 1e-9, f"step {i + 1}: python {a} vs c {b}"


@pytest.mark.parametrize("bad", [-1, 1.5, True, "10", None, 2**53])
def test_hostile_inputs_refused(bad):
    g = Governor()
    with pytest.raises(ValueError):
        g.step(tokens=bad)


def test_events_bridge_to_iaiso_sdk(tmp_path):
    from iaiso.audit import JsonlFileSink
    g = Governor(logical={"tool_coefficient": 0.45, "dissipation_per_step": 0.0}, execution_id="bridge")   # 0.45, 0.90: escalates
    g.step(tool_calls=1)
    g.step(tool_calls=1)
    sink = JsonlFileSink(tmp_path / "audit.jsonl")
    for ev in g.to_iaiso_events():
        sink.emit(ev)
    kinds = [json.loads(line)["kind"] for line in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert kinds[:2] == ["engine.init", "engine.step"] and "engine.escalation" in kinds


def test_layer0_through_binding(tmp_path):
    g = Governor(physical={"token_coefficient": 0.5}, provider="simulated", execution_id="l0")
    assert g.provider_kind == "simulated"
    for _ in range(20):
        g.step(tokens=10)
    phys = [d for k, _, _, d in g.events if d.get("channel") == "physical"]
    assert phys and all(d["provider_kind"] == "simulated" for d in phys)
    assert library_version() == "0.4.0"     # REL-D01; 0.4.0 renames iaiso-arm to iaiso-hw (layout only), snapshot ABI unchanged


class _Measured:
    """Stands in for a Governor on real silicon (provider kind 'measured'); this machine has no measured provider."""
    def __init__(self, g):
        self._g, self.provider_kind, self.config = g, "measured", g.config

    def canonical_config(self, profile_id=None):
        return self._g.canonical_config(profile_id)


def _measured():
    return _Measured(Governor(logical={"escalation_threshold": 0.75}))


def test_fingerprint_without_token_does_not_claim_layer0(tmp_path):
    fp = fabric.fingerprint(governor=_measured(), node_id="01J9ZARM00000000000000000A",
                            address="iaiso://arm-node-1@eu.fr.az1/l3:cpu/text.generate")
    assert fp["iaiso"]["layer0_caps"]["hardware_attested"] is False and 0 not in fp["iaiso"]["enforced_layers"]
    p = tmp_path / "fp.json"
    p.write_text(json.dumps(fp))
    assert subprocess.run([sys.executable, "-m", "sf_smartfabric", "validate", str(p)], capture_output=True).returncode == 0
    r = subprocess.run([sys.executable, "-m", "sf_smartfabric", "conformance", "--json", str(p)], capture_output=True, text=True)
    rep = json.loads(r.stdout)
    i006 = [c for c in rep.get("checks", rep.get("results", [])) if c.get("id") == "FAB-I-006"]
    assert i006 and i006[0].get("result", i006[0].get("status", "")).lower() in ("pass", "skip"), i006


def test_fingerprint_flag_alone_fails_fab_i006(tmp_path):
    fp = fabric.fingerprint(governor=_measured(), node_id="01J9ZARM00000000000000000B",
                            address="iaiso://arm-node-2@eu.fr.az1/l3:cpu/text.generate")
    fp["iaiso"]["enforced_layers"] = [0] + fp["iaiso"]["enforced_layers"]       # claim Layer 0 without a token
    p = tmp_path / "fp.json"
    p.write_text(json.dumps(fp))
    r = subprocess.run([sys.executable, "-m", "sf_smartfabric", "conformance", "--json", str(p)], capture_output=True, text=True)
    rep = json.loads(r.stdout)
    i006 = [c for c in rep.get("checks", rep.get("results", [])) if c.get("id") == "FAB-I-006"]
    assert i006 and i006[0].get("result", i006[0].get("status", "")).lower() == "fail", i006


def test_gauge_posture_rides_in_the_fingerprint_without_attestation(tmp_path):
    """B4-X-D05: the gauge summary is descriptive; it validates and never raises hardware_attested."""
    gauge = {"gauge": 0.92, "band": "high", "provenance": "measured", "dominant": "soc.undervoltage",
             "contributions": {}, "stale": [], "invalid": [], "missing": [], "resets": [], "flags": [], "observed": []}
    fp = fabric.fingerprint(governor=_measured(), node_id="01J9ZARM00000000000000000A",
                            address="iaiso://arm-node-1@eu.fr.az1/l3:cpu/text.generate", gauge=gauge)
    assert fp["iaiso"]["gauge"] == {"spec": "IPG/1.0", "value": 0.92, "band": "high", "provenance": "measured",
                                    "dominant": "soc.undervoltage"}
    assert fp["iaiso"]["layer0_caps"]["hardware_attested"] is False and fp["identity"]["attestation"] == "none"
    p = tmp_path / "fp.json"
    p.write_text(json.dumps(fp))
    assert subprocess.run([sys.executable, "-m", "sf_smartfabric", "validate", str(p)], capture_output=True).returncode == 0


@pytest.mark.parametrize("bad", [{"gauge": 1.5, "band": "high", "provenance": None, "dominant": None},
                                 {"gauge": 0.1, "band": "red", "provenance": None, "dominant": None},
                                 {"gauge": 0.1, "band": "nominal", "provenance": "guessed", "dominant": None}])
def test_gauge_posture_refuses_non_results(bad):
    with pytest.raises(ValueError):
        fabric.gauge_posture(bad)


def test_bound_token_sets_attested_only_for_measured():
    m, nonce = _measured(), b"n" * 32
    ch = fabric.challenge(m.canonical_config(), nonce)
    ok = fabric.fingerprint(governor=m, node_id="x" * 26, address="iaiso://a@eu.fr.az1/l3:cpu/text.generate",
                            nonce=nonce, token_challenge=ch, token_sha256="ab" * 32)
    assert ok["iaiso"]["layer0_caps"]["hardware_attested"] is True and ok["iaiso"]["enforced_layers"][0] == 0
    sim = Governor(physical={}, provider="simulated")
    chs = fabric.challenge(sim.canonical_config(), nonce)
    s = fabric.fingerprint(governor=sim, node_id="x" * 26, address="iaiso://a@eu.fr.az1/l3:cpu/text.generate",
                           nonce=nonce, token_challenge=chs)
    assert s["iaiso"]["layer0_caps"]["hardware_attested"] is False
    other = fabric.fingerprint(governor=m, node_id="x" * 26, address="iaiso://a@eu.fr.az1/l3:cpu/text.generate",
                               nonce=nonce, token_challenge=ch, profile_id="tampered")
    assert other["iaiso"]["layer0_caps"]["hardware_attested"] is False

