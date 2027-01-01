"""Battle 4, independent verifier M6: every pure adapter entry point gets random hostile structures (wrong types,
huge integers, NaN, deep nesting, unsafe names). Parsers may raise ValueError and nothing else; readers and samplers
that document "never raises" raise nothing. The same generator, run for 2000 seeds, is the evidence in
pow/b4/verifier_fixes (committed code: 9235 violations; after the fix: 0)."""
from __future__ import annotations

import json
import random

import pytest

from iaiso_integrations.gauge import accelerator, fleet, linux, vmware
from iaiso_integrations.gauge.broadcom import io, soc, switch

ATOMS = [None, True, 0, -1, 2 ** 64, 10 ** 400, 1.5, float("nan"), float("inf"), "", "..", "/x", "a\x00b", "Optl", "Optimal",
         "healthy", "unlimited", "x" * 300, "18446744073709551615", "-5", [], {}, "[BUFFER_POOL|p]"]
KEYS = ["health", "Controllers", "Response Data", "Basics", "Status", "Controller Status", "VD LIST", "DG/VD", "State",
        "Cachevault_Info", "Command Status", "reporter", "state", "error", "recover", "pci/0000:01:00.0", "p", "..",
        "BUFFER_POOL|p", "BUFFER_PROFILE|pr", "BUFFER_QUEUE|Ethernet0|3", "BUFFER_PG|Ethernet0|3-4", "COUNTERS_QUEUE_NAME_MAP",
        "COUNTERS_PG_NAME_MAP", "COUNTERS_PORT_NAME_MAP", "COUNTERS_BUFFER_POOL_NAME_MAP", "COUNTERS:oid", "size", "pool",
        "profile", "dynamic_th", "static_th", "xoff", "PERIODIC_WATERMARKS:oid", "Ethernet0:3", "Ethernet0", "pools", "queues",
        "pgs", "ports", "asic", "ts", "counters", "watermark", "threshold", "bound", "SAI_QUEUE_STAT_DROPPED_PACKETS",
        "SAI_PORT_STAT_PFC_3_RX_PKTS", "maximum_temperature", "ASIC_TEMPERATURE_INFO", "entity", "value", "sampleInfo",
        "id", "counterId", "instance", "interval", "sample", "gpus", "memory", "utilization", "provenance", 7, None]


def junk(rng: random.Random, depth: int = 0):
    r = rng.random()
    if depth > 3 or r < 0.45:
        return rng.choice(ATOMS)
    if r < 0.7:
        return [junk(rng, depth + 1) for _ in range(rng.randrange(0, 4))]
    return {rng.choice(KEYS): junk(rng, depth + 1) for _ in range(rng.randrange(0, 5))}


def entry_points(rng: random.Random):
    """(name, call, may raise ValueError)."""
    j = lambda: junk(rng)  # noqa: E731
    dump = lambda: json.dumps(j(), default=str)  # noqa: E731
    yield "parse_devlink_health", lambda: io.parse_devlink_health(dump() if rng.random() < .9 else "[" * 100000), True
    yield "storcli_signals", lambda: io.storcli_signals(j(), 1.0, "replayed"), False
    yield "read_storcli", lambda: io.read_storcli("/x", 1.0, runner=lambda p, a: dump()), False
    yield "DevlinkHealthSampler", lambda: io.DevlinkHealthSampler(source=dump).sample(1.0), False
    yield "parse_aer", lambda: io.parse_aer(str(j()), "TOTAL_ERR_COR"), True
    yield "from_sonic", lambda: switch.from_sonic(j(), j(), j(), 1.0), True
    yield "SwitchSampler", lambda: switch.SwitchSampler().sample(j(), now=1.0), True
    yield "parse_throttled", lambda: soc.parse_throttled(str(j())), True
    yield "replay", lambda: soc.replay(str(j()), 1.0), True
    yield "parse_psi", lambda: linux.parse_psi(str(j())), True
    yield "vsphere_signals", lambda: vmware.vsphere_signals(j(), 1.0, j()), True
    yield "report_from_gpu_sample", lambda: accelerator.report_from_gpu_sample(j(), "measured", "gpu", 1.0), True
    yield "AcceleratorSampler", lambda: accelerator.AcceleratorSampler().sample(j()), True
    yield "GaugeProfile.from_json", lambda: fleet.GaugeProfile.from_json(j()), True
    yield "GaugeProfile.overlay_from_json", lambda: fleet.GaugeProfile.overlay_from_json(j()), True


@pytest.mark.parametrize("seed", range(0, 300, 30))
def test_hostile_input_meets_the_adapter_contract(seed: int) -> None:
    for s in range(seed, seed + 30):
        rng = random.Random(s)
        for name, call, value_error_ok in entry_points(rng):
            try:
                call()
            except ValueError:
                assert value_error_ok, f"{name} raised ValueError but documents never raising (seed {s})"
