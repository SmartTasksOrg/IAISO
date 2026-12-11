# Windows

**Status:** built and tested in CI (Visual Studio and a cross-built kit); one manual run on a real workstation
measured CPU and GPU energy. Not yet validated by a signed fleet result. Experimental, `iaiso-hw 0.4.0`.
Setup and the kit: [../WINDOWS.md](../WINDOWS.md).

## Code

| What | Where |
|---|---|
| Timer (QueryPerformanceCounter) | [`src/core/hw_core.c`](../../src/core/hw_core.c) (`iaiso_mono_ns`) |
| `wincycles`: CPU cycles charged to the process (QueryProcessCycleTime) | [`src/os/windows/wincycles.c`](../../src/os/windows/wincycles.c) |
| `emi`: package energy through the Energy Meter Interface | [`src/os/windows/emi.c`](../../src/os/windows/emi.c), parser [`emi_parse.c`](../../src/os/windows/emi_parse.c) |
| Trust rule for vendor DLLs (System32 or DriverStore only) | [`src/os/windows/win_trust.c`](../../src/os/windows/win_trust.c) |
| NVIDIA energy through `nvml.dll` | [NVIDIA.md](NVIDIA.md) |
| Kit runner | [`tools/windows/Run-IaisoHwTests.ps1`](../../tools/windows/Run-IaisoHwTests.ps1) (`Run-IaisoArmTests.ps1` still works) |

## Tested in CI

| Job | What runs |
|---|---|
| `iaiso-hw (Windows, MSVC)` | CMake + Visual Studio build; every spec vector (107 at 0.4.0; 190 since battle 4, rerun on this branch); test_core, test_win, test_amd (test_profile needs `dirent.h`, which Visual Studio lacks; the Python binding step runs but does not gate the job) |
| `iaiso-hw Windows kit (cross-built)` | the kit built with `-Werror` and checksummed (`SHA256SUMS` over every file) |

The EMI parser also runs on Linux against synthetic version 1 and 2 buffers, and the DLL trust rule has the same
12 cases in C and Python.

## Measured on real hardware

AMD Ryzen Threadripper 3970X with an NVIDIA GPU, 2026-12-10. Evidence: [manual run](../../evidence/manual/2026-12-10-threadripper-3970x/README.md).

| Reading | Value |
|---|---|
| Conformance | 107/107; test_core, test_profile, test_win, test_amd all pass |
| `emi(v2,1 channel)` | measured: 33,561,510 µJ over 0.201 s = 167.0 W |
| `nvml` | measured: 24,801,000 µJ over 0.215 s = 115.1 W |
| `wincycles` | measured |
| Hypervisor | `hyperv-root` (VBS host recognised as the physical machine) |

## Not proven yet

- A signed fleet result (the run above was manual).
- An Intel Windows machine, and EMI access rights on other boards.
- AMD Radeon on Windows (ADLX is not built).
