# Fleet lab: iaiso-arm on your own machines

Your own Windows and Ubuntu PCs validate what CI cannot: EMI, NVML on real boards, AMD SMI, RAPL on Intel and AMD,
and wincycles under load. They do it through the SmartTasks Control Center's fleet lab (harness `docs/FLEET_LAB.md`,
node agent 1.3.0), using the jobs `iaiso-arm-windows-kit`, `iaiso-arm-probe`, `iaiso-arm-gates`,
`iaiso-gpu-probe` and `iaiso-energy-calibration`.

What iaiso-arm provides for it:

- `make windows-kit`: the Windows kit with `SHA256SUMS` and `Run-IaisoArmTests.ps1` (one JSON result per run).
- `tools/probe.c`: provider labels plus the CPU vendor and brand.
- `tools/calibrate.c` (`make build/host/calibrate`, `calibrate.exe` in the kit) measures idle watts, load watts and
  dynamic joules per gigacycle for each energy source. These are the numbers needed to replace the placeholder
  `c_cycles` / `c_energy` weights (ARM-R07).

A provider counts as validated on a platform only when a verified fleet result for it exists. Results enter
`evidence/fleet/` through a STAPP; CI never writes them.
