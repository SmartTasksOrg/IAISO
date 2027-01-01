# Changelog

## Unreleased (battle 4)

Pressure Gauge adapters, experimental ([docs/GAUGE.md](docs/GAUGE.md)): `gauge` (contract, provenance rule), `gauge.linux`
(PSI, netdev drop/error rates, thermal, hwmon), `gauge.broadcom.soc` (Raspberry Pi firmware state through the mailbox),
`gauge.broadcom.switch` (SAI / SONiC), `gauge.broadcom.io` (PCIe AER, devlink health, MegaRAID, Emulex), `gauge.accelerator`
(accelerator report contract; GPUs as first implementer), `gauge.vmware` (vSphere), `gauge.fleet` (node gauge, roll-up,
tighten-only gauge profiles); `tools/gauge_live_check.py`. Tests run with the in-tree `iaiso` (it has `iaiso.gauge`).

Independent-verifier fixes (battle 4): parsers raise only `ValueError` and readers never raise on hostile input; parts
of storcli, lpfc and vSphere data that cannot be read are listed in `unavailable`; **behaviour change:** an adapter
that raises now counts as a missing required signal, so under `fail_closed` the node reads 1 (it was left out), and
roll-ups count unavailable signals and adapter failures; `run_trusted` checks the resolved file and every directory
above it and bounds a tool's output (8 MiB); SONiC pool names are sanitised and `[BUFFER_POOL|x]` references resolve;
devlink counts that are not integers keep the reporter's state.

Recheck fixes (battle 4): SONiC binding keys are bounded (indices 0-63, 512 ports a key, 65,536 objects a table);
`run_trusted` stops the tool's whole process group at its deadline, also when a child keeps stdout open; a storcli
`Command Status` that is not an object is a failure; unreadable lpfc hosts and refused interface names are listed;
a signal can no longer stand in for a failed adapter's id; ids the gauge will refuse are named in `unavailable`.

## 0.3.0 (experimental)

GPU code by vendor, to match the hardware layer (`iaiso-hw` 0.4.0). Layout only; every public name is unchanged.
- `gpu/nvidia/` (`nvml.py`, `backend.py` with `NvmlBackend`) and `gpu/amd/` (`amdsmi.py` with `AmdSmiBackend`);
  `backends.py`, `monitor.py`, `actuator.py` and `cli.py` stay in `gpu/` because they work with any vendor.
- Old paths still work: `iaiso_integrations.gpu.nvml` is the same module object as `gpu.nvidia.nvml` (patching one
  patches the other), `gpu.amd` exports `AmdSmiBackend`, and `gpu.backends.NvmlBackend` is re-exported.
  `tests/test_gpu_layout.py` pins all of this.

## 0.2.0 (experimental)

PR #65 follow-up:
- `containment.drm_clients` read fdinfo in directory order and kept the first fd of a client. On ext4 (GitHub runners)
  a stale duplicate fd came first and `engine_busy_share` returned 0.0 instead of 0.5. Fds are now read in numeric
  order and duplicates of one client keep the highest reading per counter, so the order no longer matters.
- `cnc.program`: the G28/G30 zero-return pattern could backtrack exponentially on a non-matching line (CodeQL
  `py/redos`). Rewritten with one parse per match; same language, checked on every string up to length 7.

Battle 3, round 3 (decision GPU-D01). Every change a governed STAPP.

- `gpu`: NVML binding over ctypes (no pynvml dependency). It loads `libnvidia-ml.so.1`, or `nvml.dll` from System32
  only. An explicit library path must be absolute. Readings are `measured` only from a root-owned library (Linux) or
  one in System32 / `DriverStore\FileRepository` (Windows, same rule as iaiso-arm WIN-D03). A stub library is
  always `simulated`.
- Backends: `NvmlBackend`, plus `SimulatedBackend` (RTX 8000, A4500, RTX 3090 and GTX 1080 Ti presets) and the
  strict `ReplayBackend`, both labelled. `GpuMonitor` reports energy quality as `counter`, or as `estimated`
  (a trapezoid over power samples) on GPUs without the energy counter. Per-process energy is split by SM
  utilisation and labelled an estimate. A failed poll leaves the GPU's signal stale, which locks watched actions.
- Checks: `thermal_power_check` adds risk, and escalates at the temperature limit; `energy_budget_check` denies
  once a budget is spent.
- `PowerLimitActuator`: off until an operator enables it. Scope is `gpu.power_limit.<node>.gpu<i>`. The limit
  must be inside the board's range, and raising it above the default needs a person's approval. The limit is read
  back after setting, and `restore(operator)` undoes changes. Probing with out-of-scope tokens locks the agent.
- `iaiso-gpu probe|watch` (read-only, JSON for the fleet lab).
- `inference`: vLLM and llama.cpp Prometheus metrics. The parser is strict (malformed lines raise) and the fetch
  is LAN-only with no redirects. `InferenceMonitor` re-baselines its token deltas when the server restarts.
  `backpressure_check` adds risk from the waiting queue and escalates when the KV cache is full.
- Tests: `test_gpu.py` and `test_inference.py`. They use a C stub NVML built at test time and a real local HTTP
  server.
- `gpu.AmdSmiBackend` (round 4, GPU-D02): AMD GPUs through `libamd_smi.so` (ctypes, Linux bare metal). It reads
  the energy counter only; power, temperature and board names stay `None` until they are checked on a real board.
  The same trust labels apply, and the test stub is always `simulated`. The actuator refuses AMD GPUs (no power
  limits exposed). `iaiso-gpu probe` adds an `amd` section with `validated_on_hardware: false`. Tests in
  `test_amd.py` run against `tests/stubs/fake_amdsmi.c`.
- `containment` (round 6, K8S-D01/D02), read-only:
  - cgroup v2 reader with strict parsing and `cgroup_check` (throttling, memory and pids risk; a new OOM kill
    escalates); cgroup v1 is refused.
  - DRM fdinfo per-process GPU engine time (`drm-usage-stats`), with clients de-duplicated.
  - Windows Job Object accounting and CPU rate decoding.
  - `platform_facts` (container, VM, WSL, Kubernetes).
  - `DcgmMonitor`: dcgm-exporter, both metric generations and units; per-pod energy only for GPUs with one pod;
    re-baselines after a driver reload.
  - `gpu_allocations` from `kubectl get pods -A -o json` (init-container rule).
  - `inference.fetch_text` returns the raw metrics under the same fetch rules.
  - Tests: `test_containment.py`. Docs: `docs/CONTAINERS.md`.
- Independent verifier (round 7), each with a test that failed first (`test_r7_verifier_b3.py`):
  - F05: the actuator refuses a governor without a consent verifier, and GPU.md now builds one.
  - F09: native sidecars count in pod GPU allocations.
  - F10: the KV-cache gauge is the busiest engine's, not the sum over engines.
  - F11: two actuators on one governor no longer refuse each other's GPUs.
  - F13: `iaiso-gpu probe` records `platform_facts()`.
  - F14: the Job Object structure sizes are asserted.
  - F15: `__version__` and the README say 0.2.0.
- Round 6 review: K8S-D03 hybrid hosts (Ubuntu 20.04, and this battle's KVM sandbox) mount cgroup v2 at
  `/sys/fs/cgroup/unified`; the reader looks there, and fields of controllers still on v1 stay `None`. The test
  failed before the fix; the live test now reads this sandbox's real cgroup.
- Round 4 review: GPU-D06 an NVIDIA and an AMD monitor in one process both watched `gpu.<i>`, so a healthy AMD GPU kept
  a dead NVIDIA GPU looking fresh. AMD now uses `amdgpu.<i>`, and a monitor refuses signal names that are already
  watched (`SignalWatch.watching`). The test failed before the fix.
- Round 3 review: GPU-D04 a power estimate is not integrated across a gap longer than `max_estimate_gap_s` (default
  10 s); the window reports quality `gap` and 0 J. GPU-D05 one failing GPU no longer stops the others being read and
  kept fresh; the first error is still raised. Both have tests that failed before the fix.
- Not proven: no physical GPU, driver or model server was used. MIG, vGPU and NVML process utilisation on
  Windows (WDDM) are unvalidated until fleet results exist.

## 0.1.0 (experimental)

First release, built in battle 2 (rounds 1-7, every change a governed STAPP). See `docs/RELEASE_GATES.md` for the
release decision per package, the gates and the not-proven list.

- `core`: `ActionGovernor` over the `iaiso` engine; approvals (digest-bound, single use, expiring), hash-chained
  audit with `iaiso-audit verify`, tighten-only profiles.
- `ot`: `ConduitGateway` with OPC UA and Modbus adapters, one-way publisher, simulated plant and demo; four draft
  profiles. Review fixes OT-D01..D09.
- `cnc`: MTConnect and umati readers, NC program checks (ISO and a Klartext subset), governed upload over a DNC share
  or OPC UA FileSystem, HEIDENHAIN mapping template (unverified), EU Machinery Regulation draft profile. Review
  fixes CNC-D01..D07.
- `agents`: `ToolGate` and adapters for MCP, LangGraph, CrewAI, AutoGen, AG2, OpenAI Agents SDK, Claude Agent SDK and
  the SmartTasks family. Review fixes AG-D01..D05.
- `kits`: read-only OT and CNC kits; `bundle` for sending results back with redaction.
- Independent verification (round 7) found 12 defects, all fixed with tests that failed first: CNC-D08 (dialect
  chosen from a comment skipped every ISO check; arcs, transforms, offsets, modes, macros, Q parameters escalate),
  CNC-D09 (non-UTF-8 XML), OT-D10 (Modbus rounding past max and max_step), OT-D11 (rejected approval still
  valid; second approver overwrote the first), OT-D12 (NaN policy limits; a faulty tag did not block its site),
  AG-D06 (Claude hook failed open on a malformed approval), AG-D07 (escalation wording), AG-D08 (MCP name
  collisions), AG-D09 (dict schemas, injectable argument), KIT-D01 (bundler leaks), CI-D01 (test step could not fail).
- The verifier's re-check: CNC-D10 (I/J-only full circles, G90.1, G16, G12/G13, G59.x, G92.x, threading, codes from
  variables, arcs after G28; Klartext CC/C/CR/APPR/DEP arcs and unknown blocks; cycle 200-299 parameters checked
  instead of escalating every Q line; `G28 G91 Z0`; `ProgramRules.semicolon`), AG-D10 (one-to-one tool scopes: a
  token for `read_file` could run `read.file`), OT-D13 (empty or agent rejection), KIT-D02 (quoted and unknown
  secret settings, .netrc, URL credentials, zero-padded IPs, symbolic links).
- Third check: AG-D11 (hashed scopes of long names could be forged by a short name), CNC-D11 (incremental arcs after
  `G28 G91 Z0`, Klartext circles outside XY, radii and lengths from Q, SEL/CALL SELECTED PGM, FUNCTION blocks, S on
  any block, cycle 200-299 XY centre/size, Z planes and every feed checked, other cycle parameters escalate;
  `ProgramRules.machine` so G76 is fine boring on a mill), KIT-D03 (URL credentials before punctuation, a regression
  of KIT-D02; command-line, XML, escaped and pw/pin/hmac/response secrets).
- Final check: CNC-D12 (`CYCL CALL POS` coordinates checked against the envelope), KIT-D04 (GitHub, Slack, GitLab,
  Google and `sk-` style tokens, and `token <value>`, redacted without a setting name).
- **Scopes changed (AG-D10, AG-D11):** consent tokens for tool names containing `-` or any character other than
  letters, digits and `_` must be reissued with the scopes `tool_scope(name)` returns (`get-weather` ->
  `tool.get--weather`).
- Hardening: hypothesis fuzzing, concurrency and secret-leak tests, threat model, pinned constraints, CI job
  `integrations`, SC-D01 (install lines).
