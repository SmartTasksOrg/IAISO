# Compatibility wrapper: iaiso-arm was renamed iaiso-hw in 0.4.0. Runs Run-IaisoHwTests.ps1 from the same kit
# folder with the same arguments (results are named iaiso-hw-windows-<time>.json).
& (Join-Path $PSScriptRoot "Run-IaisoHwTests.ps1") @args
exit $LASTEXITCODE
