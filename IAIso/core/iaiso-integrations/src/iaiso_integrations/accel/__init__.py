"""Non-NVIDIA/AMD accelerator signals for the governor (in-session composer build, not a governed battle).

Covers Intel GPUs (xpu-smi), Apple Silicon GPUs (powermetrics), Google TPUs (tpu-info) and AWS Trainium/Inferentia
(neuron-monitor). Unlike gpu/, this module is **read-only**: these platforms do not expose an NVIDIA-style settable
power limit, so there is no actuator here - only telemetry turned into governor signals (utilisation, temperature and,
where the tool reports it, power and energy).

Design, matching gpu/:
  * Every backend labels its readings "measured" or "simulated"; nothing pretends to be a measurement.
  * A value the tool does not report is None - never a guess.
  * A failed sample is raised to the caller and the device's signal goes stale, so a SignalWatch locks governed
    actions until readings return (fail closed).
  * Energy is counter-based when the platform exposes a cumulative counter, otherwise a trapezoid estimate from power
    samples; an estimate is never integrated across a gap longer than max_estimate_gap_s (quality "gap", 0 J).

The vendor backends take the tool's raw output through an injected `run` callable so they are testable offline; the
default runs the real CLI. The exact columns/keys a tool emits drift across versions - confirm a backend against your
tool's output once (the parsers read by header/key name, not by position, to be robust to column order).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Protocol

from ..core.actions import Action, CheckResult
from ..core.governor import SignalWatch


class AccelError(RuntimeError):
    pass


@dataclass(frozen=True)
class AccelDevice:
    index: int
    dev_id: str
    name: str
    vendor: str                       # intel | apple | google | aws | simulated
    mem_total_bytes: int | None
    has_energy_counter: bool


@dataclass(frozen=True)
class AccelSample:
    index: int
    t: float                          # monotonic seconds
    util: float | None                # 0..100 %, None if not reported
    power_w: float | None
    energy_j: float | None            # cumulative joules, only when has_energy_counter
    temp_c: float | None
    mem_used_bytes: int | None


class AccelBackend(Protocol):
    label: str
    signal_prefix: str

    def devices(self) -> list[AccelDevice]: ...
    def sample(self, index: int) -> AccelSample: ...
    def close(self) -> None: ...


# ----------------------------------------------------------------------------- simulated (tests, demos, CI)
@dataclass
class _SimAccel:
    dev: AccelDevice
    idle_w: float
    max_w: float
    energy_j: float = 0.0
    last_t: float | None = None
    load: float = 0.0


class SimulatedAccelBackend:
    """Deterministic simulated accelerators. Readings are labelled "simulated". set_load(index, 0..1) drives
    utilisation, power (idle..max) and temperature; energy integrates power over wall time."""

    label = "simulated"
    signal_prefix = "accel"
    PRESETS = {   # name: (vendor, mem bytes, has energy counter, idle W, max W) - rounded public board figures
        "Intel Data Center GPU Max 1550": ("intel", 128 << 30, True, 100.0, 600.0),
        "Apple M3 Max GPU": ("apple", 0, False, 8.0, 55.0),
        "Google TPU v5e": ("google", 16 << 30, False, 40.0, 200.0),
        "AWS Trainium2": ("aws", 96 << 30, False, 150.0, 500.0),
    }

    def __init__(self, names: list[str] | None = None, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        names = names or ["Intel Data Center GPU Max 1550"]
        self._d: list[_SimAccel] = []
        for i, n in enumerate(names):
            vendor, mem, ec, idle, mx = self.PRESETS[n]
            self._d.append(_SimAccel(AccelDevice(i, f"{vendor}-sim-{i:04d}", n, vendor, mem or None, ec), idle, mx))

    def devices(self) -> list[AccelDevice]:
        return [d.dev for d in self._d]

    def set_load(self, index: int, load: float) -> None:
        d = self._d[index]
        self._advance(d, self.clock())
        d.load = max(0.0, min(1.0, load))

    def _power(self, d: _SimAccel) -> float:
        return d.idle_w + (d.max_w - d.idle_w) * d.load

    def _advance(self, d: _SimAccel, t: float) -> None:
        if d.last_t is not None and t > d.last_t:
            d.energy_j += self._power(d) * (t - d.last_t)
        d.last_t = t

    def sample(self, index: int) -> AccelSample:
        d = self._d[index]
        t = self.clock()
        self._advance(d, t)
        mem = int(0.5 * d.dev.mem_total_bytes * d.load) if d.dev.mem_total_bytes else None
        return AccelSample(index, t, 100.0 * d.load, self._power(d),
                           d.energy_j if d.dev.has_energy_counter else None,
                           35.0 + 50.0 * d.load, mem)

    def close(self) -> None:
        pass


# ----------------------------------------------------------------------------- vendor parsers (read-only)
def _num(s: str) -> float | None:
    s = s.strip()
    if s in ("", "N/A", "NA", "-"):
        return None
    try:
        v = float(s.split()[0])
    except (ValueError, IndexError):
        return None
    return v


class _CliBackend:
    """Common shape: one device, output parsed from an injected `run()` -> str (default runs the real CLI once)."""
    label = "measured"
    vendor = "?"
    signal_prefix = "accel"
    _cmd: list[str] = []

    def __init__(self, *, run: Callable[[], str] | None = None, name: str | None = None):
        self._run = run or self._default_run
        self._name = name or self.vendor
        self._dev = AccelDevice(0, f"{self.vendor}-0", self._name, self.vendor, None, False)

    def _default_run(self) -> str:
        exe = self._cmd[0]
        if shutil.which(exe) is None:
            raise AccelError(f"{exe} is not installed (needed for the {self.vendor} accelerator backend)")
        try:
            return subprocess.run(self._cmd, capture_output=True, text=True, timeout=5, check=True).stdout
        except (subprocess.SubprocessError, OSError) as e:
            raise AccelError(f"{exe} failed: {type(e).__name__}: {e}") from None

    def devices(self) -> list[AccelDevice]:
        return [self._dev]

    def close(self) -> None:
        pass


class IntelXpuBackend(_CliBackend):
    """Intel GPUs via `xpu-smi dump` CSV (header row + one data row per device). Reads by column header, so column
    order does not matter: 'GPU Utilization (%)', 'GPU Power (W)', 'GPU Core Temperature (Celsius)',
    'GPU Memory Used (MiB)'. Missing columns read as None."""
    vendor = "intel"
    signal_prefix = "xpu"
    _cmd = ["xpu-smi", "dump", "-d", "-1", "-m", "0,1,3,5", "-i", "1", "-n", "1"]

    def sample(self, index: int) -> AccelSample:
        text = self._run()
        rows = [ln for ln in text.splitlines() if ln.strip()]
        if len(rows) < 2:
            raise AccelError("xpu-smi dump produced no data row")
        head = [h.strip() for h in rows[0].split(",")]
        want = next((r for r in rows[1:] if r.split(",")[1].strip() in (str(index), f"{index}")), rows[1])
        cells = [c.strip() for c in want.split(",")]
        col = {h: (cells[i] if i < len(cells) else "") for i, h in enumerate(head)}
        mem_mib = _num(col.get("GPU Memory Used (MiB)", ""))
        return AccelSample(index, time.monotonic(), _num(col.get("GPU Utilization (%)", "")),
                           _num(col.get("GPU Power (W)", "")), None,
                           _num(col.get("GPU Core Temperature (Celsius)", "")),
                           int(mem_mib * (1 << 20)) if mem_mib is not None else None)


class AppleMetalBackend(_CliBackend):
    """Apple Silicon integrated GPU via `powermetrics --samplers gpu_power`. Reads 'GPU HW active residency' as
    utilisation and 'GPU Power' (mW) as power. Temperature and memory are not reported by this sampler (None).
    Note: powermetrics needs root; run it with the privileges your deployment allows and inject the text here."""
    vendor = "apple"
    signal_prefix = "metal"
    _cmd = ["powermetrics", "--samplers", "gpu_power", "-n", "1", "-i", "200"]

    _RESIDENCY = re.compile(r"GPU HW active residency:\s*([0-9.]+)\s*%")
    _POWER = re.compile(r"GPU Power:\s*([0-9.]+)\s*mW")

    def sample(self, index: int) -> AccelSample:
        text = self._run()
        util = self._RESIDENCY.search(text)
        power = self._POWER.search(text)
        if util is None and power is None:
            raise AccelError("powermetrics gpu_power output had neither residency nor power")
        return AccelSample(index, time.monotonic(),
                           float(util.group(1)) if util else None,
                           float(power.group(1)) / 1000.0 if power else None,
                           None, None, None)


class GoogleTpuBackend(_CliBackend):
    """Google TPUs via `tpu-info`. Reads the duty-cycle column as utilisation and the HBM-usage column as memory
    (used / total GiB). Power and temperature are not reported by tpu-info (None). Parsed by header; one row per chip."""
    vendor = "google"
    signal_prefix = "tpu"
    _cmd = ["tpu-info"]
    _HBM = re.compile(r"([0-9.]+)\s*/\s*([0-9.]+)")

    def __init__(self, *, run: Callable[[], str] | None = None, name: str | None = None):
        super().__init__(run=run, name=name)
        self._mem_total: int | None = None

    def sample(self, index: int) -> AccelSample:
        text = self._run()
        rows = [ln for ln in text.splitlines() if ln.strip() and not set(ln.strip()) <= set("-+| =")]
        if len(rows) < 2:
            raise AccelError("tpu-info produced no chip rows")
        head = [h.strip().lower() for h in re.split(r"\s{2,}|\|", rows[0]) if h.strip()]
        util = mem_used = None
        for row in rows[1:]:
            cells = [c.strip() for c in re.split(r"\s{2,}|\|", row) if c.strip()]
            rec = {head[i]: cells[i] for i in range(min(len(head), len(cells)))}
            if not any(k.startswith(("chip", "device", "core")) for k in rec):
                continue
            cid = next((v for k, v in rec.items() if k.startswith(("chip", "device", "core"))), None)
            if cid not in (str(index), f"{index}"):
                continue
            duty = next((v for k, v in rec.items() if "duty" in k or "util" in k), "")
            util = _num(duty)
            hbm = next((v for k, v in rec.items() if "hbm" in k or "memory" in k), "")
            m = self._HBM.search(hbm)
            if m:
                mem_used = int(float(m.group(1)) * (1 << 30))
                self._mem_total = int(float(m.group(2)) * (1 << 30))
            break
        else:
            raise AccelError(f"tpu-info has no row for chip {index}")
        return AccelSample(index, time.monotonic(), util, None, None, None, mem_used)


class AwsNeuronBackend(_CliBackend):
    """AWS Trainium/Inferentia via `neuron-monitor` (one JSON object per line). Reads the mean NeuronCore utilisation
    and the used device memory for the given NeuronCore index. Power/temperature come from neuron_hardware when the
    report includes them, else None. Parsed from the documented JSON shape; inject a line for tests."""
    vendor = "aws"
    signal_prefix = "neuron"
    _cmd = ["neuron-monitor", "-c", "1"]

    def sample(self, index: int) -> AccelSample:
        text = self._run()
        line = next((ln for ln in text.splitlines() if ln.strip().startswith("{")), None)
        if line is None:
            raise AccelError("neuron-monitor produced no JSON report")
        try:
            doc = json.loads(line)
        except json.JSONDecodeError as e:
            raise AccelError(f"neuron-monitor JSON is malformed: {e}") from None
        rt = (doc.get("neuron_runtime_data") or [{}])[0].get("report", {})
        cores = rt.get("neuroncore_counters", {}).get("neuroncores_in_use", {})
        core = cores.get(str(index)) or cores.get(index)
        if core is None:
            raise AccelError(f"neuron-monitor report has no NeuronCore {index}")
        uobj = core.get("neuroncore_utilization", {})
        util = uobj.get("neuroncore_utilization") if isinstance(uobj, dict) else uobj
        mem = rt.get("memory_used", {}).get("neuron_runtime_used_bytes", {})
        mem_used = mem.get("device") if isinstance(mem, dict) else None
        hw = doc.get("neuron_hardware_info", {})
        power = hw.get("power_watts")
        temp = hw.get("temperature_c")
        return AccelSample(index, time.monotonic(),
                           float(util) if isinstance(util, (int, float)) else None,
                           float(power) if isinstance(power, (int, float)) else None, None,
                           float(temp) if isinstance(temp, (int, float)) else None,
                           int(mem_used) if isinstance(mem_used, (int, float)) else None)


# ----------------------------------------------------------------------------- monitor + governor checks
@dataclass(frozen=True)
class AccelReading:
    index: int
    dev_id: str
    vendor: str
    label: str
    energy_quality: str               # counter | estimated | gap | none
    window_s: float
    delta_j: float
    total_j: float
    util: float | None
    power_w: float | None
    temp_c: float | None
    mem_used_bytes: int | None


class AccelMonitor:
    """Polls one AccelBackend. Energy is counter-based when the device exposes a counter, otherwise estimated from
    power; a device that reports neither power nor energy still reports utilisation and temperature (energy quality
    "none"). A failed poll is raised and the device's signal goes stale (fail closed)."""

    def __init__(self, backend: AccelBackend, signals: SignalWatch | None = None, signal_prefix: str | None = None,
                 max_estimate_gap_s: float = 10.0):
        self.backend, self.signals = backend, signals
        self.prefix = signal_prefix or getattr(backend, "signal_prefix", None) or "accel"
        self.max_gap, self.gaps = max_estimate_gap_s, 0
        self.devices: dict[int, AccelDevice] = {d.index: d for d in backend.devices()}
        self._last: dict[int, AccelSample] = {}
        self._total_j: dict[int, float] = {i: 0.0 for i in self.devices}
        self.latest: dict[int, AccelReading] = {}
        self._lock = threading.Lock()
        if signals is not None:
            names = [self.signal_name(i) for i in self.devices]
            taken = [n for n in names if signals.watching(n)]
            if taken:
                raise ValueError(f"signals {taken} are already watched; give this monitor its own signal_prefix")
            signals.watch(*names)

    def signal_name(self, index: int) -> str:
        return f"{self.prefix}.{index}"

    def poll(self) -> list[AccelReading]:
        out, errors = [], []
        with self._lock:
            for i, dev in self.devices.items():
                try:
                    out.append(self._poll_one(i, dev))
                except Exception as e:
                    errors.append(e)
        if errors:
            raise errors[0]
        return out

    def _poll_one(self, i: int, dev: AccelDevice) -> AccelReading:
        s = self.backend.sample(i)
        prev = self._last.get(i)
        quality, delta, window = "none", 0.0, 0.0
        if prev is not None:
            dt = s.t - prev.t
            if dt < 0:
                raise ValueError(f"accel {i}: sample time went backwards")
            window = dt
            if s.energy_j is not None and prev.energy_j is not None:
                if s.energy_j < prev.energy_j:
                    raise ValueError(f"accel {i}: energy counter went backwards")
                delta, quality = s.energy_j - prev.energy_j, "counter"
            elif s.power_w is not None and prev.power_w is not None:
                if dt > self.max_gap:
                    quality, self.gaps = "gap", self.gaps + 1
                else:
                    delta, quality = (s.power_w + prev.power_w) / 2.0 * dt, "estimated"
        self._last[i] = s
        self._total_j[i] += delta
        r = AccelReading(i, dev.dev_id, dev.vendor, self.backend.label, quality, window, delta,
                         self._total_j[i], s.util, s.power_w, s.temp_c, s.mem_used_bytes)
        self.latest[i] = r
        if self.signals is not None:
            self.signals.touch(self.signal_name(i))
        return r

    def total_j(self, index: int | None = None) -> float:
        with self._lock:
            return sum(self._total_j.values()) if index is None else self._total_j[index]

    def label(self) -> str:
        return self.backend.label


def saturation_check(monitor: AccelMonitor, max_util: float = 95.0, escalate_util: float = 99.0):
    """Risk rises as any accelerator's utilisation nears max_util; at or above escalate_util a person must approve
    (intervention point). Metadata only; never changes the device."""

    def accel_saturation(action: Action) -> CheckResult:
        risk, why, escalate = 0.0, [], False
        for i, r in monitor.latest.items():
            if r.util is None:
                continue
            if r.util >= escalate_util:
                escalate = True
                why.append(f"{r.vendor} accel {i} at {r.util:.0f}% utilisation")
            risk = max(risk, max(0.0, (r.util - (max_util - 15.0)) / 15.0))
        return CheckResult(False, "; ".join(why), min(1.0, risk), escalate)
    return accel_saturation


def thermal_check(monitor: AccelMonitor, max_temp_c: float = 85.0):
    """Risk rises as any accelerator nears max_temp_c; at or above it a person must approve. Devices that do not
    report temperature are skipped."""

    def accel_thermal(action: Action) -> CheckResult:
        risk, why, escalate = 0.0, [], False
        for i, r in monitor.latest.items():
            if r.temp_c is None:
                continue
            if r.temp_c >= max_temp_c:
                escalate = True
                why.append(f"{r.vendor} accel {i} at {r.temp_c:.0f} C (limit {max_temp_c:.0f} C)")
            risk = max(risk, max(0.0, (r.temp_c - (max_temp_c - 15.0)) / 15.0))
        return CheckResult(False, "; ".join(why), min(1.0, risk), escalate)
    return accel_thermal


def energy_budget_check(monitor: AccelMonitor, budget_j: float):
    """Deny once the monitored accelerators have used budget_j joules (only meaningful where power or an energy
    counter is reported). Risk ramps from 80% of the budget."""
    if budget_j <= 0:
        raise ValueError("budget_j must be positive")

    def accel_energy_budget(action: Action) -> CheckResult:
        used = monitor.total_j()
        frac = used / budget_j
        if frac >= 1.0:
            return CheckResult(True, f"accelerator energy budget spent: {used:.1f} J of {budget_j:.1f} J ({monitor.label()})", 1.0)
        return CheckResult(False, "", max(0.0, (frac - 0.8) / 0.2))
    return accel_energy_budget


__all__ = ["AccelError", "AccelDevice", "AccelSample", "AccelBackend", "SimulatedAccelBackend",
           "IntelXpuBackend", "AppleMetalBackend", "GoogleTpuBackend", "AwsNeuronBackend",
           "AccelReading", "AccelMonitor", "saturation_check", "thermal_check", "energy_budget_check"]
