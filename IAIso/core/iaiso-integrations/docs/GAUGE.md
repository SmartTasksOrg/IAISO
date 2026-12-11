# Pressure Gauge adapters (battle 4, experimental)

The **IAIso Pressure Gauge** ([spec](../../spec/gauge/README.md), IPG 1.0) turns telemetry from any layer of a computing
stack into one number in `[0, 1]`, with the same arithmetic in every implementation (`iaiso.gauge` in Python,
`iaiso_gauge_evaluate_json` in C). This package's `gauge/` modules are the **adapters**: they read a layer and produce
gauge signals. The gauge is read-only governance. It never throttles, caps or resets hardware: firmware, PFC, AVS
and operating-system schedulers keep doing that.

## What each adapter reads

| Layer | Module | Contributing signals | Carried, not contributing | Read from |
|---|---|---|---|---|
| Broadcom SoCs (Raspberry Pi BCM2837/2711/2712) | `gauge.broadcom.soc` | under-voltage, throttled, frequency capped, soft temperature limit (firmware, current bits) | since-boot bits, raw value; thermal zones | VideoCore GENCMD mailbox ioctl (`/dev/vcio_gencmd`, `/dev/vcio`); fallback `rpi_volt` hwmon |
| Broadband / set-top SoCs (b53, bcm_sf2, brcmstb) | `gauge.linux` | per-interface drops and errors (rates) | thermal zones | `/sys/class/net/*/statistics`, `/sys/class/thermal` |
| Any Linux (Arm, x86) | `gauge.linux.psi` | CPU, memory and I/O stall pressure (PSI `avg10`) | | `/proc/pressure/{cpu,memory,io}` |
| Data-centre switches (Tomahawk, Trident, Jericho) | `gauge.broadcom.switch` | buffer pool / queue / PG watermarks against real capacity, PG headroom, drops, discards, PFC pause frames, ECN marks (weight 0.5), PFC watchdog storm | ASIC temperature | SAI stat names; builder from SONiC COUNTERS_DB / CONFIG_DB / STATE_DB dumps |
| NICs, PCIe (bnxt and others) | `gauge.broadcom.io` | PCIe AER correctable (weight 0.5) / non-fatal / fatal rates, also at the upstream port; devlink health reporter state and error rate | PCI-device hwmon temperature | `/sys/bus/pci/devices/*/aer_dev_*`; `devlink -j health show` |
| Storage (MegaRAID, Emulex) | `gauge.broadcom.io` | controller status, virtual drives (`Optl` or not), CacheVault; FC link state | BBU status code | `storcli /call show all J`; `/sys/class/scsi_host/*/link_state` |
| AI accelerators (custom XPUs, NPUs, GPUs) | `gauge.accelerator` | memory, utilisation (weight 0.5), thermal state, power cap, link congestion | energy (work), temperature | the **accelerator report** contract; NVIDIA/AMD `GpuSample` is the first implementer |
| VMware vSphere | `gauge.vmware` | CPU ready, CPU usage, memory ballooning, disk max latency, dropped packets | | govmomi `EntityMetric` JSON (`govc metric.sample -json`) |

Rates need two samples: the first sample primes and is reported as unavailable ("priming"). A 64-bit counter going
backwards is a **reset** (contributes 0 for that interval and is listed), never a spike. Every threshold, scale and
weight above is a placeholder until it is calibrated on real traces (B4-IPG-Q01).

## Provenance and trust

- `measured` only from the host's own `/sys`, `/proc`, devices and trusted tools; any root, device or tool override is
  `simulated`; parsing captured text or JSON is `replayed`. An accelerator report can only lower its own provenance.
- The gauge takes the least trusted provenance of its contributing signals and says so.
- Tools (`devlink`, `storcli`) run only from a root-owned regular file at an absolute path that nobody else can
  write, with a fixed argument list, no shell, a minimal environment and a timeout. The Pi firmware is read through the
  kernel's mailbox device, so an impostor `vcgencmd` on PATH cannot answer.
- Adapters never raise for a missing source and never invent a value: what they could not read is in `unavailable`.
  List the signals that matter for a node in the profile's `required`; under the default `fail_closed` policy a
  missing required signal drives the gauge to 1.
- On malformed or hostile input, parsers (`parse_*`, `from_sonic`, `GaugeProfile.from_json`, `report_from_gpu_sample`)
  raise `ValueError` and nothing else; readers and samplers list what they could not use in `unavailable`. Two
  samplers raise `ValueError` when the call itself is unusable: `SwitchSampler.sample` (a snapshot that is not an
  object, or no timestamp) and `vsphere_signals` (a `vcpus` that is not a mapping). An adapter
  that raises anyway is reported by `NodeGauge` as `adapter.<n>.<name>` and treated as a missing required signal:
  under `fail_closed` the node reads 1, under `exclude` it is listed in `missing`. Roll-ups count both per group.

## Nodes, fleets, jurisdictions

```python
from iaiso_integrations.gauge.fleet import GaugeProfile, NodeGauge, rollup
from iaiso_integrations.gauge.broadcom.soc import SocAdapter
from iaiso_integrations.gauge.linux import psi

profile = GaugeProfile.compose(GaugeProfile.from_json({"required": ["soc.undervoltage"]}),
                               GaugeProfile.overlay_from_json({"escalation_threshold": 0.8, "statistic": {"jurisdiction": "p95"}}))
node = NodeGauge("pi5-lab-1", [lambda now: SocAdapter().read(now), lambda now: psi(now=now)], profile,
                 groups={"fleet": "lab", "organisation": "acme", "jurisdiction": "EU"})
tree = rollup([node.read()], profile)          # per fleet / organisation / jurisdiction: max, p95, mean, count, provenance
```

Profiles compose **tighten-only**: thresholds and `max_age` take the minimum, `fail_closed` beats `exclude`, required
ids are united, the governing statistic takes the stricter of `max` > `p95` > `mean`. Build overlays with
`overlay_from_json`, which leaves untouched what the overlay does not name. The jurisdiction profiles shipped in
`iaiso-hw/profiles` carry **no** gauge values: those are operator choices, not law. The node's gauge summary can ride in
its SmartFabric fingerprint (`iaiso_hw.fabric.fingerprint(..., gauge=result)`, `iaiso.gauge`): descriptive, never
attestation.

## Live check on your own machines

```bash
PYTHONPATH=IAIso/core/iaiso-python:IAIso/core/iaiso-integrations/src \
  python3 IAIso/core/iaiso-integrations/tools/gauge_live_check.py --out gauge-$(hostname).json [--gpu]
```

Read-only. It runs every adapter that applies to the host, writes one JSON report (host facts, every adapter's
signals and unavailable list, the node gauge) and prints a one-line summary. On a Raspberry Pi the firmware mailbox needs read access
to `/dev/vcio_gencmd` or `/dev/vcio` (check with `ls -l /dev/vcio*`); without it the under-voltage alarm comes from hwmon
and the other three firmware signals are reported unavailable.

## Not validated

- No adapter has read a real Broadcom switch, Broadcom NIC, MegaRAID controller, Emulex HBA, custom XPU or vCenter.
  They are tested on public sample data (sonic-utilities mock tables, a storcli exporter's fixtures; both Apache-2.0
  and attributed in `tests/fixtures/gauge/`), kernel ABI formats and fake device trees.
- The Raspberry Pi path is tested with an injected mailbox and fake trees; the first real reads come from the live
  check on the operator's Pi 3/4/5.
- Windows CPU pressure has no adapter (GPUs on Windows go through the accelerator contract and NVML).
- No live SONiC/SDKLT reader, vCenter reader or gNMI client; no C ABI for the accelerator contract; the gauge is not
  yet in the Go, Rust, Node, Java, C#, PHP, Ruby or Swift SDKs.

## Sources

Public, pinned by commit in the battle's proof of work (`corpus_pins.txt`): OpenBCM/SDKLT, SAI, SONiC design documents
and sonic-utilities, sonic-buildimage, the Linux kernel (bnxt, PCIe AER, lpfc, megaraid, Broadcom thermal, Raspberry Pi
firmware and hwmon, PSI, sysfs ABI), the Raspberry Pi documentation, firmware wiki and `utils/vcgencmd`, raspberrypi/linux,
iproute2 (`devlink`), govmomi, and the Prometheus textfile collector scripts. No NDA material; no Broadcom code is
copied into IAIso.
