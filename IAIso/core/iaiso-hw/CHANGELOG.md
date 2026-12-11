# Changelog

## Unreleased (battle 4)

- `iaiso_gauge_evaluate_json` / `iaiso_gauge_aggregate_json`: the IAIso Pressure Gauge 1.0 in C99 (`src/core/gauge.c`); the
  conformance runner gains a `gauge` section: 190/190 locally on x86_64, aarch64 QEMU and under ASan/UBSan; not yet run in CI (CI runs on pull requests, so the first run comes with this branch's PR).
- Independent-verifier fixes (battle 4): `required` ids are validated, so an id with U+0000 cannot fail open; JSON integer
  counters stop at 2^53 - 1; signal ids are never cut inside a UTF-8 sequence in flags (600-byte buffer); an
  aggregation threshold outside [0, 1] is an error. New `fuzz_gauge` libFuzzer target and a C-vs-Python gauge
  differential test in `make test-python`.
- The JSON reader refuses invalid UTF-8 in strings (overlong forms, encoded surrogates, stray continuation bytes),
  as RFC 8259 requires; an id of 1001 invalid bytes had counted as one code point and was cut in flags (battle 4
  recheck F1). `fuzz_gauge` now also checks that every output is well-formed UTF-8.
- Fix (B4-SEC-D01): re-serialised JSON strings stopped at an embedded U+0000, so consent metadata came back, and was
  signed at issue, shorter than given. Strings are now written by length.
- `fabric.fingerprint(..., gauge=...)`: the node's gauge summary in `iaiso.gauge` (descriptive; never attestation).

## 0.4.0 (experimental)

Renamed from `iaiso-arm` to `iaiso-hw`, with sources arranged by architecture. Layout only: no behaviour, wire format
or ABI change; all 107 vectors, the unit tests, the Python binding, QEMU, CMake and the Windows cross-build pass.
- `src/core` (engine, policy, consent, crypto, Layer 0 core), `src/arch/arm`, `src/arch/x86`, `src/os/linux`,
  `src/os/windows`, `src/gpu/nvidia`, `src/gpu/amd`. Code moved verbatim; the joins are `iaiso_hw_cpu_info`
  dispatching to `iaiso_x86_cpu_info` / `iaiso_arm_cpu_info`, the Arm timer registers exported from `arch/arm`,
  `iaiso_hw_platform_kind` shared by the timer, perf and resctrl, and Windows providers timing through
  `iaiso_mono_ns` (same formula as the old local copy, and a failed QueryPerformanceCounter now returns 0).
- New names: `include/iaiso_hw.h`, `libiaiso_hw`, `iaiso_hw.dll`, Python `iaiso_hw`, `IAISO_HW_LIB`,
  `IAISO_HW_VERSION`, `tools/windows/Run-IaisoHwTests.ps1`, results `iaiso-hw-windows-<time>.json` (their `suite` field is now `iaiso-hw-windows`). The old names
  keep working for one release: `iaiso_arm.h` includes the new header, `import iaiso_arm` is the same module,
  `IAISO_ARM_LIB` is read after `IAISO_HW_LIB`, and the kit ships `Run-IaisoArmTests.ps1` as a wrapper.
- Unchanged on purpose: the CCA challenge string `iaiso-arm/config/1` (a wire format) and everything under
  `evidence/` (recorded runs keep the names they ran under).
- Docs: `docs/platforms/` (ARM, X86, WINDOWS, NVIDIA, AMD) with code, tests and measurements per platform;
  `evidence/manual/2026-12-10-threadripper-3970x/` records the first Windows run (manual, unsigned).

## 0.3.0 (experimental)

- PR #65 follow-up (first CI run on Windows MSVC, first real Windows host).
  - Consent tokens issued by an MSVC build could not be verified ("payload is not a JSON object"; 2 of 107 vectors and
    `test_core`). The payload writer chained `jw_*` calls with `|`, whose operand order C leaves unspecified, and
    every call advances the same position, so MSVC /O2 wrote the JSON out of order. Policy serialisation had the
    same chains (latent). All are now `||` (sequenced), and `make test` fails on any `) | jw_`/`) | iaiso_` chain.
  - `iaiso_hw_hypervisor`: a Windows host running Hyper-V, WSL2 or VBS is the Hyper-V root partition and reported
    "Microsoft Hv" (read as a VM on a Threadripper 3970X). The root partition's CreatePartitions privilege (leaf
    0x40000003 EBX bit 0) now marks it bare metal, named `hyperv-root`; the probe adds `"hyperv_root"`. The decision
    is `iaiso_hw_hypervisor_from_cpuid` (pure, tested with synthetic Hyper-V root/guest and KVM values).
  - `test_win` printed the EMI provider name after `p.close` and after reusing `p` for NVML; it now copies the name.
- Windows Layer 0 (battle 3, round 2, decision WIN-D01). The library, the conformance runner, `test_core`,
  `test_profile`, `test_win` and the probe build for x86_64 Windows. Providers on Windows: `timer` is
  QueryPerformanceCounter (`qpc-timer`); `wincycles` (QueryProcessCycleTime, CPU cycles charged to this process,
  user + kernel) is the work counter that `auto` and `auto+energy` use; `emi` / `emi:<channels>` reads package
  energy from the Windows Energy Meter Interface (v1 and v2 devices, picowatt-hours converted to microjoules,
  default channels are those named `*PKG*` so core and package channels are not double counted); `nvml` loads
  `nvml.dll` from System32 only (LOAD_LIBRARY_SEARCH_SYSTEM32) and labels it `measured` only when it lives directly in
  the system directory. HS256 secrets come from BCryptGenRandom; the wall clock from GetSystemTimePreciseAsFileTime.
- The EMI documentation does not say which callers may open the meter. The provider tries and reports the Windows
  error (for example access denied) instead of guessing; the fleet lab records the answer per machine.
- Build: `make windows` / `make windows-kit` (MinGW-w64 or `zig cc`, warnings are errors, static executables, a
  DLL exporting the flat C API) and a `CMakeLists.txt` for native Visual Studio or MinGW builds. The kit carries
  `SHA256SUMS` and `Run-IaisoArmTests.ps1`, which checks the hashes, runs every test and writes one JSON result.
- Tests: `test_win` (EMI buffer parser against synthetic v1/v2 buffers, unit conversion, channel selection,
  malformed input; on Windows the QPC timer, wincycles, CSPRNG, `auto`, EMI and NVML) runs in `make test` and
  `make sanitize`; compile-time asserts pin the parser's offsets to the SDK `emi.h`. Python: the binding looks for
  `iaiso_arm.dll` on Windows and skips a relative `IAISO_ARM_LIB` (it would resolve against the current directory);
  `test_windows_loader.py`.
- CI: `arm-port-windows` builds with Visual Studio on a hosted Windows runner and runs the vectors and `test_win`;
  `arm-port-windows-kit` keeps the cross-built kit as an artifact.
- Round 2 review (battle 3): WIN-D02 the work counter is QueryProcessCycleTime (every thread of the governing
  process), not QueryThreadCycleTime as the round 1 note said: the governor's thread is not the thread doing the work.
  WIN-D03 an NVML DLL is also trusted under `System32\DriverStore\FileRepository\` (where DCH display drivers keep
  it); writable System32 subfolders, `..`, `/`, device and UNC paths are refused; the rule is portable and unit-tested.
  WIN-D04 the PowerShell runner no longer aborts on a test's stderr under Windows PowerShell 5.1 and tolerates
  missing CIM facts. WIN-D05 the `fleet:` line escapes JSON. WIN-D06 libFuzzer target `fuzz_emi` (EMI parser and the
  trust rule) in `make fuzz`; `stddef.h` included for MSVC.
- AMD and CPU identification (battle 3, round 4, GPU-D02): provider `amdsmi` / `amdsmi:<gpu-index>` reads AMD
  Radeon and Instinct energy through `libamd_smi.so`, loaded at run time on Linux bare metal. Energy is the
  accumulator times the counter resolution, in microjoules, with fractions carried between reads. The provider is
  `measured` only from a root-owned library, and the test stub is always `simulated`. `auto+energy` adds it when
  present. `iaiso_hw_cpu_info` reports the CPUID vendor and brand on x86 (Intel, AMD), or the MIDR implementer on
  Arm Linux; the probe prints both. Tests: `test_amd` against `tests/stubs/fake_amdsmi.c`, in `make test`,
  `make sanitize` and the Windows kit. Windows Radeon through ADLX is not built: the pinned SDK files lack `ADLX.h`
  and the init helper, so it could not even be compile-checked.
- Fleet lab (battle 3, round 5, FLT-D01): `tools/calibrate.c` (`make build/host/calibrate`; `calibrate.exe` in the
  Windows kit) measures idle and load watts and dynamic joules per gigacycle for each energy source, with labels.
  It is run by the Control Center fleet job `iaiso-energy-calibration`. See `docs/FLEET_LAB.md`.
- Containers and VMs (battle 3, round 6, K8S-D02): `iaiso_hw_hypervisor` reads CPUID's hypervisor bit and
  signature (KVM, Hyper-V, VMware, Xen, QEMU TCG). The probe and `calibrate` print it, so a `measured` reading in a VM
  is visibly the hypervisor's. Python `fabric.platform_posture()` and `fingerprint(..., platform=...)` describe CPU,
  accelerators, virtualisation, container and measured energy sources in `placement.l3_compute`. They never set
  `confidential_compute` or Layer 0. Tests: `test_amd` (hypervisor), `python/tests/test_platform_posture.py`.
- Independent verifier (battle 3, round 7), all with tests that failed first:
  - F02: `tools/ci_run.sh` changes `kernel.perf_event_paranoid` only with `IAISO_CI_TUNE_PERF=1` (set by the CI
    job) and restores it on exit. The fleet job never changes it.
  - F03: the Windows kit's `SHA256SUMS` covers every file (the spec vectors and profiles too), and
    `Run-IaisoArmTests.ps1` refuses files that are not listed.
  - F04: the runner writes its JSON without a BOM.
  - F06: no `strtok` in `capi.c` or the EMI channel filter (a nested walk dropped combo children). EMI channel lists
    also accept `+`.
  - F07: `amdsmi` reads every GPU before committing, so a failed read loses no energy.
  - F08: a v1 EMI meter is held to the same `PKG` default as v2 channels.
  - Evidence of the sandbox fleet run is in `evidence/fleet/`.
- Not yet proven: nothing in this release has run on a physical Windows machine inside the battle (Wine could not
  start in the build sandbox). EMI and NVML on Windows, and `amdsmi` on any Radeon, are unvalidated until a fleet
  result exists.

## 0.2.0 (experimental)

- Round 6 hardening (battle 2): HW-D04 replay traces and sysfs/resctrl counters accept only strict decimals (signs,
  spaces, junk, overflow and extra columns were accepted, and "-1" read as 2^64-1); a comment line of any length is
  skipped. New libFuzzer target `fuzz_replay` in `make fuzz`. HW-D05: the CRLF case is now written by the test,
  because `.gitattributes` normalised the fixture to LF.
- Round 7 verifier: HW-D06 replay traces refuse a valid_mask outside the 7 defined bits (it was masked) and NUL
  bytes; sysfs and resctrl counters must be digits plus at most one newline ("123\0junk" and trailing spaces were
  accepted); hwmon temperatures use the same strict reader. HW-D07: a 7-column line claiming energy is refused (it was
  cleared), and the reader keeps at most 512 bytes of a line, so a comment of any length is skipped in bounded memory.
- Round 7: REL-D01 `IAISO_ARM_VERSION` / `iaiso_capi_version()` report 0.2.0 (they still said 0.1.0 after the ABI
  grew); `test_binding` checks it.
- 0.2.0 Layer 0 beyond Arm (battle 2, round 2): energy counter (`IAISO_HW_ENERGY`, microjoules) and `c_energy`
  weight in the physical work unit; providers `rapl` (powercap, wraparound, no double counting of sub-zones, MMIO
  and psys), `nvml` (dlopen, all GPUs or one), `combo` (up to 4) and `auto+energy`; hwmon temperature as metadata
  (`IAISO_HW_TEMP`); signature adds watts and instructions per joule; replay traces take an optional energy column;
  the probe reports RAPL, NVML and the hottest sensor with the reason each is missing. ABI: `iaiso_hw_snapshot`,
  `iaiso_hw_weights` and `iaiso_hw_signature` grew fields at their ends; rebuild bindings. Links with `-ldl`.
  Tests: `test_energy` (fixture sysfs trees, stub NVML, rerun as `nobody` to cover the permission-denied path) and
  5 binding tests.
- Round 2 review fixes: HW-D01 an NVML library is labelled `measured` only if root-owned and not writable by others
  (impostor-library test); HW-D02 and HW-D03 documented as threats AT16 (multiple RAPL wraps) and AT15 (host-wide
  energy, noisy neighbour).
- CI: `tools/ci_run.sh` runs every gate (conformance, unit tests, Python differential, ASan/UBSan, TSan, fuzzing)
  plus the probe, the `provider="auto"` check and the benchmark, and writes `results.json` and a run summary. The
  new `arm-port` job in `.github/workflows/ci.yml` runs it on x86_64, aarch64 under QEMU and a native GitHub Arm
  runner, keeping the results as a 90-day artifact. CI never commits; results enter `evidence/` through a STAPP.
- Evidence: operator-run validation on Raspberry Pi 3, 4 and 5 (Cortex-A53, A72, A76, 64-bit Raspberry Pi OS):
  107/107 spec vectors natively, all test gates pass, `linux-perf` read as `measured`. Report kept as received with
  a review (`evidence/silicon/2026-12-07-raspberry-pi/`); release gates and README updated. No code change.
- Evidence: per-board results, logs, bench output, package versions and the runner added. Arm benchmarks recorded.
- Fix ARM-D14 (found from the Pi logs): `iaiso_profile_tighten` cut the composed profile id at 30 bytes per side and
  dropped profile names; it now names every profile whole or refuses. `test_profile` sorts the profile files so the
  order no longer depends on the filesystem. `test_hw` prints the timer's kind by name.

## 0.1.0 (experimental)

Built in a five-round governed sprint battle; every change landed as a STAPP (see the proof-of-work package).

- Core: pressure engine (1.x and 2.0), consent HS256, events, policy; 107/107 spec vectors on x86_64 and aarch64
  (QEMU). Round 2 fixes ARM-D01..D05 (tag cap, saturating totals, wall-clock timestamps, reentrant verify,
  freestanding scope).
- Layer 0: timer, perf, resctrl, simulated and replay providers with labels; dual-channel governor; fail-closed
  provider loss; CCA challenge binding and configfs-tsm fetch. Round 3 fixes ARM-D06..D08.
- Upper layers: flat C API, Python binding (differential test against the Python reference), SmartFabric fingerprint
  bound to attestation, tighten-only profiles. Round 4 fixes ARM-D09, D10, D12.
- Round 5 fix ARM-D13: the governor refuses providers without work counters (the timer); README example corrected.
- Independent verifier fixes: HS256 keys under 256 bits refused, `alg` and object keys with embedded NUL rejected,
  leeway bounded, CSPRNG secret generator added, fuzz target extended to the signed-claims path, sanitize target runs
  test_profile, release gates restated with run times and per-machine bench ranges.
- Hardening: libFuzzer, ASan/UBSan, TSan, micro-benchmark, threat model, quickstart.
