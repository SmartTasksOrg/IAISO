<#
.SYNOPSIS
  Runs the iaiso-arm Windows test kit (built by `make windows-kit`) and writes one JSON result for the hardware matrix.
.DESCRIPTION
  Checks the kit against SHA256SUMS, then runs: conformance.exe (spec vectors), test_core.exe, test_profile.exe,
  test_win.exe (QPC timer, QueryProcessCycleTime, BCryptGenRandom, EMI and NVML probes) and probe.exe.
  Nothing here changes the machine: no installs, no registry or power settings. Readings are labelled the way the
  library labels them (measured, simulated, replayed, emulated); a missing EMI or NVML device is reported, not hidden.
.PARAMETER OutDir
  Where to write the result JSON and logs. Default: .\results under the kit folder.
.EXAMPLE
  & { $ErrorActionPreference = "Stop"; & "C:\iaiso\kit\Run-IaisoArmTests.ps1" -OutDir "C:\iaiso\results" }
#>
[CmdletBinding()]
param([string]$OutDir = "")

$ErrorActionPreference = "Stop"
$kit = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $OutDir) { $OutDir = Join-Path $kit "results" }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$log = Join-Path $OutDir "iaiso-arm-windows-$stamp.log"

function Write-Log([string]$m) { $m | Tee-Object -FilePath $log -Append | Out-Host }

# 1. integrity: every file listed in SHA256SUMS must match
$sums = Join-Path $kit "SHA256SUMS"
if (-not (Test-Path $sums)) { throw "SHA256SUMS missing in $kit" }
$bad = @()
foreach ($line in Get-Content $sums) {
    if ($line -notmatch '^([0-9a-f]{64})\s+\*?(.+)$') { continue }
    $want = $Matches[1]; $rel = $Matches[2].Trim()
    $path = Join-Path $kit $rel
    if (-not (Test-Path $path)) { $bad += "$rel (missing)"; continue }
    $got = (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLowerInvariant()
    if ($got -ne $want) { $bad += "$rel (hash mismatch)" }
}
if ($bad.Count) { throw "kit integrity check failed: $($bad -join ', ')" }
Write-Log "kit integrity: ok"

# 2. machine facts (read-only WMI/CIM queries)
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$os = Get-CimInstance Win32_OperatingSystem
$gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object { @{ name = $_.Name; driver = $_.DriverVersion } })
$elevated = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

# 3. tests
$bin = Join-Path $kit "bin"
$runs = @(
    @{ name = "conformance"; exe = "conformance.exe"; args = @((Join-Path $kit "spec"), "--json", (Join-Path $OutDir "conformance-$stamp.json")) },
    @{ name = "test_core";   exe = "test_core.exe";   args = @() },
    @{ name = "test_profile"; exe = "test_profile.exe"; args = @((Join-Path $kit "profiles")) },
    @{ name = "test_win";    exe = "test_win.exe";    args = @() },
    @{ name = "probe";       exe = "probe.exe";       args = @() }
)
$results = @()
$fleet = $null; $probe = $null
foreach ($r in $runs) {
    $exe = Join-Path $bin $r.exe
    $out = & $exe @($r.args) 2>&1 | Out-String
    $rc = $LASTEXITCODE
    Write-Log "== $($r.name) (exit $rc)"
    Write-Log $out.TrimEnd()
    $results += @{ name = $r.name; exit = $rc; ok = ($rc -eq 0) }
    if ($r.name -eq "test_win") { foreach ($l in ($out -split "`n")) { if ($l -match '^fleet: (.+)$') { $fleet = $Matches[1] | ConvertFrom-Json } } }
    if ($r.name -eq "probe") { try { $probe = $out.Trim() | ConvertFrom-Json } catch { $probe = $null } }
}

$all = -not ($results | Where-Object { -not $_.ok })
$summary = [ordered]@{
    schema     = "iaiso-fleet-result/1"
    suite      = "iaiso-arm-windows"
    utc        = $stamp
    host       = $env:COMPUTERNAME
    os         = "$($os.Caption) $($os.Version)"
    cpu        = $cpu.Name.Trim()
    cores      = $cpu.NumberOfCores
    gpus       = $gpus
    elevated   = $elevated
    ok         = $all
    runs       = $results
    platform   = $fleet
    probe      = $probe
    label_note = "Readings carry the library's own labels. Nothing here is a safety function."
}
$json = Join-Path $OutDir "iaiso-arm-windows-$stamp.json"
$summary | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 -Path $json
Write-Log "result: $json"
if (-not $all) { exit 1 }
