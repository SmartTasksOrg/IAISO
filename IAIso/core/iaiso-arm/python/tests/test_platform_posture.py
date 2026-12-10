"""Battle 3 round 6 (K8S-D02): platform posture in the SmartFabric fingerprint is descriptive only."""
import json
import subprocess
import sys

from iaiso_arm import fabric
from test_binding import _measured

PROBE = {"cpu_brand": "AMD Ryzen Threadripper PRO 5975WX", "hypervisor": None,
         "providers": [{"provider": "linux-perf", "kind": "measured"},
                       {"provider": "rapl", "kind": "measured", "energy_delta_uj": 1200},
                       {"provider": "nvml", "kind": "simulated", "energy_delta_uj": 5}]}
GPU = {"label": "measured", "devices": [{"name": "NVIDIA RTX A4500", "energy_quality": "counter"}],
       "amd": {"label": "simulated", "devices": [{"index": 0, "energy_quality": "counter"}]}}


def test_posture_lists_only_measured_energy_and_flags_amd_unvalidated():
    p = fabric.platform_posture(PROBE, GPU, {"container": "docker", "virtual_machine": None})
    assert p["accelerator"] == "gpu" and p["measured_energy_sources"] == ["rapl"]
    assert p["accelerators"][1]["vendor"] == "amd" and p["accelerators"][1]["validated"] is False
    assert p["container"] == "docker" and p["virtualized"] is False


def test_posture_cannot_raise_attestation(tmp_path):
    plat = {**fabric.platform_posture(dict(PROBE, hypervisor="KVMKVMKVM"), GPU), "confidential_compute": True}
    fp = fabric.fingerprint(governor=_measured(), node_id="01J9ZARM00000000000000000C",
                            address="iaiso://ws@eu.fr.az1/l3:gpu/text.generate", platform=plat)
    l3 = fp["placement"]["l3_compute"]
    assert l3["confidential_compute"] is False and l3["virtualized"] is True and l3["hypervisor"] == "KVMKVMKVM"
    assert fp["iaiso"]["layer0_caps"]["hardware_attested"] is False and 0 not in fp["iaiso"]["enforced_layers"]
    p = tmp_path / "fp.json"
    p.write_text(json.dumps(fp))
    assert subprocess.run([sys.executable, "-m", "sf_smartfabric", "validate", str(p)], capture_output=True).returncode == 0
