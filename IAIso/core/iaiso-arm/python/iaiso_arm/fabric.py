"""SmartFabric (IFP) node fingerprint for an iaiso-arm node.

`layer0_caps.hardware_attested` is True only when a CCA token is supplied AND its challenge recomputes from this
governor's canonical config and the nonce (design R1 section 5). Layer 0 (0) is listed in `enforced_layers` only
then, so FAB-I-006 cannot be passed by a flag. A simulated, replayed or emulated provider never yields Layer 0.
Token signature verification is not implemented: the fingerprint's `attestation` string says "bound", not
"verified".
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path


def challenge(canonical_config: str, nonce: bytes) -> bytes:
    return hashlib.sha256(canonical_config.encode()).digest() + hashlib.sha256(nonce).digest()


def token_binds(token_challenge: bytes | None, canonical_config: str, nonce: bytes) -> bool:
    """True when the challenge carried by a token equals the one this config and nonce produce. The caller extracts
    the realm challenge claim from the token (CCA claim 'cca-realm-challenge'); this module does not parse CBOR."""
    return bool(token_challenge) and token_challenge == challenge(canonical_config, nonce)


def _template() -> dict:
    import sf_smartfabric
    p = Path(sf_smartfabric.__file__).parent / "data" / "schema" / "example.fingerprint.json"
    return json.loads(p.read_text(encoding="utf-8"))


def fingerprint(*, governor, node_id: str, address: str, nonce: bytes = b"", token_challenge: bytes | None = None,
                token_sha256: str = "", profile_id: str | None = None, jurisdiction: dict | None = None,
                timeout_ms: int = 30000) -> dict:
    """Everything that decides attestation comes from the Governor itself (ARM-D10): its provider kind, its config
    in force and its canonical text. Nothing the caller asserts can raise hardware_attested."""
    logical = governor.config
    provider_kind = governor.provider_kind
    canonical_config = governor.canonical_config(profile_id)
    fp = copy.deepcopy(_template())
    attested = provider_kind == "measured" and token_binds(token_challenge, canonical_config, nonce)
    fp["identity"]["id"] = node_id
    fp["identity"]["address"] = address
    fp["identity"]["attestation"] = (f"cca:bound:sha256:{token_sha256}" if attested else "none")
    fp["placement"]["l3_compute"] = {"accelerator": "cpu", "confidential_compute": bool(attested)}
    if jurisdiction:
        fp["placement"]["l8_jurisdiction"] = jurisdiction
    pz = fp["iaiso"]["pressure"]
    for k in ("escalation_threshold", "release_threshold", "dissipation_per_step", "dissipation_per_second",
              "token_coefficient", "tool_coefficient", "depth_coefficient", "post_release_lock"):
        if k in logical:
            pz[k] = logical[k]
    for k in ("entropy_floor", "backprop_magnification"):   # template fields iaiso-arm does not implement
        pz.pop(k, None)
    layers = [x for x in fp["iaiso"]["enforced_layers"] if x != 0]
    fp["iaiso"]["enforced_layers"] = ([0] if attested else []) + layers
    fp["iaiso"]["layer0_caps"] = {"timeout_ms": timeout_ms, "hardware_attested": bool(attested)}
    fp["iaiso"]["consent"] = {"issuer": "iaiso", "algo": "HS256", "scope_required": True}
    return fp
