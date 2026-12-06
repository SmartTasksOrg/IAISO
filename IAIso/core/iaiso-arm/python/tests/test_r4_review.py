"""Round 4 review defects (each fails on STAPP-IAISO-ARM-UPPER and passes after the fix)."""
import json
from pathlib import Path

import pytest

from iaiso_arm import Governor, IaisoArmError, fabric

PROFILES = Path(__file__).resolve().parents[2] / "profiles"


def test_d09_auto_provider_never_silently_degrades_to_timer_only():
    """ARM-D09: provider='auto' fell back from perf to the timer, which has no work counters, so Layer 0 looked
    active while it could never add pressure. auto must refuse a provider without work counters."""
    try:
        g = Governor(physical={}, provider="auto")
    except IaisoArmError as e:
        assert "work counter" in str(e)
        with pytest.raises(IaisoArmError):
            Governor(physical={}, provider="timer")   # ARM-D13: the timer cannot drive the physical channel
        return
    # auto succeeded: that is only acceptable when the provider really has work counters (perf)
    assert g.provider_name == "linux-perf", f"auto chose {getattr(g, 'provider_name', '?')} without work counters"


def test_d10_fingerprint_takes_provider_kind_from_the_governor():
    """ARM-D10: fabric.fingerprint trusted a provider_kind string from the caller, so a simulated node could claim
    'measured'. It must read the kind from the Governor."""
    g = Governor(physical={}, provider="simulated")
    canon, nonce = g.canonical_config("p"), b"n" * 32
    fp = fabric.fingerprint(governor=g, node_id="x" * 26, address="iaiso://a@eu.fr.az1/l3:cpu/text.generate",
                            nonce=nonce, token_challenge=fabric.challenge(canon, nonce), profile_id="p")
    with pytest.raises(TypeError):
        fabric.fingerprint(node_id="x" * 26, address="a", provider_kind="measured", canonical_config=canon)
    assert fp["iaiso"]["layer0_caps"]["hardware_attested"] is False


def test_d12_profiles_reach_the_binding_and_the_attestation_binding():
    """ARM-D12: profiles were only composed in tests; the binding could not apply them and their ids never reached
    the canonical config that the attestation challenge binds."""
    g = Governor(profiles=[PROFILES / "eu-ai-act-high-risk.json", PROFILES / "nis2.json"])
    assert abs(g.config["escalation_threshold"] - 0.75) < 1e-12 and g.config["post_release_lock"] is True
    assert "eu-ai-act-high-risk" in g.canonical_config() and "nis2" in g.canonical_config()
    loose = PROFILES.parent / "build" / "loose.json"
    loose.parent.mkdir(exist_ok=True)
    loose.write_text(json.dumps({"id": "loose", "retention_days": 0, "disclaimer": "test",
                                 "tighten": {"escalation_threshold": 0.99, "release_threshold": 1.0}}))
    g2 = Governor(profiles=[loose])
    assert g2.config["escalation_threshold"] == 0.85, "a profile must not loosen the base"
