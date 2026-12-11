"""SmartFabric (IFP) node fingerprint for an iaiso-hw node.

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


def platform_posture(probe: dict | None = None, gpu_probe: dict | None = None, facts: dict | None = None) -> dict:
    """K8S-D02 (battle 3 round 6): where this node runs, for placement.l3_compute. Built from the iaiso-hw probe, the
    iaiso-gpu probe and iaiso_integrations.containment.platform_facts() output. Descriptive only: fingerprint() never
    lets it set confidential_compute or Layer 0 (a CCA realm is a VM too, so virtualisation does not lower them)."""
    probe, gpu_probe, facts = probe or {}, gpu_probe or {}, facts or {}
    accels = []
    for d in gpu_probe.get("devices") or []:
        accels.append({"vendor": "nvidia", "name": d.get("name"), "energy": d.get("energy_quality"),
                       "label": gpu_probe.get("label")})
    for d in (gpu_probe.get("amd") or {}).get("devices") or []:
        accels.append({"vendor": "amd", "name": f"AMD GPU {d.get('index')}", "energy": d.get("energy_quality"),
                       "label": (gpu_probe.get("amd") or {}).get("label"), "validated": False})
    hv = probe.get("hypervisor")
    vm = facts.get("virtual_machine")
    measured_energy = sorted({p.get("provider") for p in probe.get("providers") or []
                              if p.get("kind") == "measured" and "energy_delta_uj" in p})
    return {"accelerator": "gpu" if accels else "cpu", "accelerators": accels,
            "cpu": probe.get("cpu_brand"), "virtualized": bool(hv) or bool(vm), "hypervisor": hv or vm,
            "container": facts.get("container"), "kubernetes": bool(facts.get("kubernetes")),
            "measured_energy_sources": measured_energy}


_GAUGE_BANDS = ("nominal", "elevated", "high")
_GAUGE_PROVENANCE = ("measured", "simulated", "replayed", "emulated", None)


def gauge_posture(result: dict) -> dict:
    """B4-X-D05 (battle 4 round 6): the node's IAIso Pressure Gauge result (spec/gauge, iaiso.gauge.evaluate) reduced to
    what other fabric nodes need: value, band, provenance, dominant signal. Descriptive only: never attestation."""
    g, band, prov, dom = result.get("gauge"), result.get("band"), result.get("provenance"), result.get("dominant")
    if not (isinstance(g, (int, float)) and not isinstance(g, bool) and 0 <= g <= 1) or band not in _GAUGE_BANDS \
            or prov not in _GAUGE_PROVENANCE or not (dom is None or (isinstance(dom, str) and len(dom) <= 128)):
        raise ValueError("not an IAIso Pressure Gauge result")
    return {"spec": "IPG/1.0", "value": float(g), "band": band, "provenance": prov, "dominant": dom}


def fingerprint(*, governor, node_id: str, address: str, nonce: bytes = b"", token_challenge: bytes | None = None,
                token_sha256: str = "", profile_id: str | None = None, jurisdiction: dict | None = None,
                timeout_ms: int = 30000, platform: dict | None = None, gauge: dict | None = None) -> dict:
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
    if platform:   # descriptive facts only; attestation fields stay the governor's (K8S-D02)
        fp["placement"]["l3_compute"].update({k: v for k, v in platform.items() if k != "confidential_compute"})
        fp["placement"]["l3_compute"]["confidential_compute"] = bool(attested)
    if jurisdiction:
        fp["placement"]["l8_jurisdiction"] = jurisdiction
    pz = fp["iaiso"]["pressure"]
    for k in ("escalation_threshold", "release_threshold", "dissipation_per_step", "dissipation_per_second",
              "token_coefficient", "tool_coefficient", "depth_coefficient", "post_release_lock"):
        if k in logical:
            pz[k] = logical[k]
    for k in ("entropy_floor", "backprop_magnification"):   # template fields iaiso-hw does not implement
        pz.pop(k, None)
    layers = [x for x in fp["iaiso"]["enforced_layers"] if x != 0]
    fp["iaiso"]["enforced_layers"] = ([0] if attested else []) + layers
    fp["iaiso"]["layer0_caps"] = {"timeout_ms": timeout_ms, "hardware_attested": bool(attested)}
    fp["iaiso"]["consent"] = {"issuer": "iaiso", "algo": "HS256", "scope_required": True}
    if gauge is not None:   # B4-X-D05: a gauge result or its posture; cannot touch attestation, set above
        fp["iaiso"]["gauge"] = gauge_posture(gauge) if "gauge" in gauge else gauge_posture(
            {"gauge": gauge.get("value"), "band": gauge.get("band"), "provenance": gauge.get("provenance"), "dominant": gauge.get("dominant")})
    return fp
