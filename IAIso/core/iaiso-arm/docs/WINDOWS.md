# iaiso-arm on Windows (0.3.0)

Battle 3, round 2 (decision WIN-D01). This page covers building, testing and what each Windows reading means.

## What runs

| Part | Windows status |
|---|---|
| Pressure engine, consent (HS256), policy, profiles, audit events | Same C code as Linux; the spec vectors run in `conformance.exe` |
| Monotonic clock, wall clock, CSPRNG | QueryPerformanceCounter, GetSystemTimePreciseAsFileTime, BCryptGenRandom |
| Layer 0 work counter | `wincycles` (QueryProcessCycleTime) |
| CPU package energy | `emi` (Energy Meter Interface) |
| NVIDIA GPU energy | `nvml` (nvml.dll from System32) |
| resctrl, perf, RAPL powercap, hwmon thermal, AMD SMI | Linux only; they report "unavailable" with a reason |
| AMD Radeon on Windows (ADLX) | Not built. The pinned ADLX files lack `ADLX.h` and the initialisation helper, so the C vtable calls could not be compile-checked. Building it untested risked a wrong vtable offset crashing the governed process |
| CCA attestation | Linux realm guests only |
| Python binding | Loads `iaiso_arm.dll` from `IAISO_ARM_LIB` (absolute path), the package folder or `build/windows` |

Windows 8 or later is required (GetSystemTimePreciseAsFileTime). The builds are x86_64; Windows on Arm is not built
yet.

## Option A: the kit (no compiler on the Windows machine)

On Linux, or in CI (job `arm-port-windows-kit`):

```bash
make windows-kit WINCC="python -m ziglang cc -target x86_64-windows-gnu"   # or WINCC=x86_64-w64-mingw32-gcc
```

Copy `build/windows/kit` to the Windows machine and run (PowerShell):

```powershell
& { $ErrorActionPreference = "Stop"
    & "C:\iaiso\kit\Run-IaisoArmTests.ps1" -OutDir "C:\iaiso\results" }
```

The runner checks every file against `SHA256SUMS`, runs the vectors, `test_core`, `test_profile`, `test_win` and
`probe`, and writes `iaiso-arm-windows-<UTC>.json`. That JSON holds the CPU, the GPUs and drivers (read-only
CIM queries), whether the shell was elevated, each test's exit code, the cycle and energy deltas, and the reason
for any provider that is missing. The fleet lab collects these files into the hardware matrix.

## Option B: build on the machine (Visual Studio 2019+ or MinGW-w64, CMake 3.16+)

```powershell
& { $ErrorActionPreference = "Stop"
    Set-Location "J:\backup\developerfolder\IAISO\IAIso\core\iaiso-arm"
    cmake -S . -B build-cmake -A x64
    cmake --build build-cmake --config Release
    ctest --test-dir build-cmake -C Release --output-on-failure }
```

With Visual Studio, `test_profile` is skipped (no `dirent.h`); the kit and MinGW builds run it.

## Readings and labels

- **wincycles** counts CPU clock cycles charged to every thread of the governing process, in user and kernel
  mode. It is per process (a neighbour's work does not count), cycles only: there is no instruction or stall
  counter on Windows without a kernel driver, so IPC and stall share stay empty.
- **emi** reads the Energy Meter Interface devices that Windows exposes (on many Intel and some AMD systems the
  platform driver publishes RAPL-style channels). Energy is host-wide (threat AT15). Default channels are those
  whose name contains `PKG`, and a v1 meter is held to the same rule (its metered-hardware name). Use `emi:*` for
  every channel, or `emi:pkg+dram` to choose; `,` also works, except inside a `combo:` list, whose own separator is
  `,`. A device with no `PKG` channel is refused by default rather than summing channels that may overlap.
  Microsoft's documentation does not say which accounts may open the meter. The provider tries, and on failure
  returns the Windows error number (access denied is called out). Record whether an elevated prompt is needed per
  machine. Do not change device ACLs to make it work.
- **nvml** is loaded only from System32, so the DLL search order cannot be hijacked from the working directory.
  A library outside System32 (for example an `IAISO_NVML_LIB` pointing elsewhere) is labelled `simulated`, the same
  rule as root ownership on Linux (AT14). Total energy needs a Volta or later GPU. A GTX 1080 Ti (Pascal) reports
  "does not report total energy" and is not used by the energy provider.

## Not proven

- Nothing in 0.3.0 ran on a physical Windows machine during the battle. Wine could not start in the build sandbox.
  The hosted CI job runs on a Windows VM without an energy meter or GPU.
- EMI availability and access rights, NVML on Windows, and wincycles behaviour under heavy load are open until the
  fleet lab has results from the maintainers' machines.
