### iaiso-arm: x86_64 native

CPU implementer `None` part `None` · virtualization `docker` · Ubuntu 24.04.5 LTS

| gate | result |
|---|---|
| build | pass |
| build_tests | pass |
| conformance | pass |
| test_core | pass |
| test_hw | pass |
| test_profile | pass |
| test_win | pass |
| test_energy | pass |
| test_amd | pass |
| python_diff | pass |
| sanitize | pass |
| tsan | pass |
| fuzz | pass |

Conformance: **107/107** · gate failures: **0**

Providers: `monotonic-clock` measured · unavailable: perf, resctrl, rapl, nvml, wincycles, emi, amdsmi
Governor `provider="auto"`: `refused: provider 'auto': no hardware work counter available (perf denied or absent); choose 'timer', 'simulated', 'replay:<csv>' or 'resctrl:<dir>' explicitly`
Bench (one run, this runner only): engine step 1.58 µs · governor step 3.34 µs · HS256 verify 2.99 µs
