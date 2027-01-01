# SPDX-License-Identifier: GPL-3.0-only
# TB321FU Kubuntu 26.04 + Android 16 Green-Lock Dual-Boot — Windows 9008 Reference Script
#
# Safety defaults:
#   - DRY-RUN by default! Pass -Apply to actually talk to Qualcomm 9008.
#   - NEVER touches sda1..sda15 or slot B (boot_b).
#   - Requires user-supplied Sahara/Firehose tools (QSaharaServer.exe, fh_loader.exe)
#     and SM8650 Firehose programmer (.melf) — NOT bundled in this repository.
#   - Mandatory SHA-256 readback verification of Primary GPT & boot_a BEFORE --reset!
param(
  [Parameter(Mandatory = $true)]
  [string]$StageDir,

  [Parameter(Mandatory = $true)]
  [string]$ToolsDir,

  [Parameter(Mandatory = $true)]
  [string]$Programmer,

  [ValidateSet("SmokeBootOnly", "FullLinux", "RestoreBoot")]
  [string]$Mode = "SmokeBootOnly",

  [string]$ComPort = "",

  [switch]$Apply
)

$ErrorActionPreference = "Stop"

function Assert-PureAscii([string]$PathValue, [string]$Label) {
  if ($PathValue -match '[^\x00-\x7F]') {
    throw "$Label must be a pure-ASCII path for fh_loader.exe: $PathValue"
  }
}

$stage = (Resolve-Path $StageDir).Path
$tools = (Resolve-Path $ToolsDir).Path
$progSrc = (Resolve-Path $Programmer).Path
Assert-PureAscii $stage "StageDir"

$manifestPath = Join-Path $stage "stage_manifest.json"
if (-not (Test-Path $manifestPath)) {
  throw "Missing stage_manifest.json in $stage. Run dualboot/stage_9008.py first."
}
$manifest = Get-Content $manifestPath -Raw | ConvertFrom-Json

$saharaSrc = Join-Path $tools "QSaharaServer.exe"
$fhSrc = Join-Path $tools "fh_loader.exe"
if (-not (Test-Path $saharaSrc) -or -not (Test-Path $fhSrc)) {
  throw "ToolsDir must contain both QSaharaServer.exe and fh_loader.exe: $tools"
}

# Verify staged files match stage_manifest.json before touching any port
$expectedFiles = @("boot_a_linux_db.img")
if ($Mode -eq "FullLinux") {
  $expectedFiles += @("gpt-primary.linux.bin", "gpt-backup.linux.bin", "grub_linux_esp.img")
} elseif ($Mode -eq "RestoreBoot") {
  $expectedFiles = @("boot_a_restore.img")
}
foreach ($f in $expectedFiles) {
  $fp = Join-Path $stage $f
  if (-not (Test-Path $fp)) { throw "Missing staged file: $fp" }
  $exp = $manifest.sha256.$f
  if (-not $exp) { throw "Missing SHA-256 entry in stage_manifest.json for $f" }
  $got = (Get-FileHash $fp -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($got -ne $exp.ToLowerInvariant()) {
    throw "Pre-flash SHA-256 mismatch on ${f}: expected=$exp got=$got"
  }
}

Write-Output "=== Pre-flight checks PASSED ==="
Write-Output "Mode       : $Mode"
Write-Output "StageDir   : $stage"
Write-Output "Programmer : $progSrc"

if (-not $Apply) {
  Write-Output ""
  Write-Output "[DRY-RUN] No data was sent to any device."
  Write-Output "Review the XML files in $stage, put the tablet into Qualcomm 9008 mode,"
  Write-Output "and re-run with -Apply when ready."
  exit 0
}

# Stage pure-ASCII local copies of Sahara/Firehose & programmer
Copy-Item $saharaSrc (Join-Path $stage "QSaharaServer.exe") -Force
Copy-Item $fhSrc (Join-Path $stage "fh_loader.exe") -Force
Copy-Item $progSrc (Join-Path $stage "prog_tb321fu.melf") -Force

# Auto-detect Qualcomm HS-USB QDLoader 9008 COM port without opening the port
if (-not $ComPort) {
  $dev = Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match 'QDLoader 9008.*\(COM(\d+)\)' } | Select-Object -First 1
  if (-not $dev) {
    throw "No Qualcomm HS-USB QDLoader 9008 COM port detected. Enter 9008 mode first."
  }
  $ComPort = "COM$($Matches[1])"
}
Write-Output "=== Detected 9008 Port: $ComPort ==="

Push-Location $stage
try {
  Write-Output "=== [1/4] Sahara v3: Uploading SM8650 Firehose Programmer ==="
  & ".\QSaharaServer.exe" -p "\\.\$ComPort" -s "13:prog_tb321fu.melf"
  if ($LASTEXITCODE -ne 0) { throw "QSaharaServer failed with exit code $LASTEXITCODE" }
  Start-Sleep -Seconds 2

  if ($Mode -eq "FullLinux") {
    Write-Output "=== [2/4] Firehose: Flashing LUN0 (BackupGPT + PrimaryGPT + linux_esp + linxroot chunks) ==="
    & ".\fh_loader.exe" --port="\\.\$ComPort" --memoryname=ufs --sendxml="rawprogram0_linux_all.xml" --search_path="$stage" --noprompt --showpercentagecomplete --zlpawarehost=1
    if ($LASTEXITCODE -ne 0) { throw "LUN0 flash failed with exit code $LASTEXITCODE" }

    Write-Output "=== [3/4] Firehose: Flashing LUN4 boot_a (96 MiB Green-Lock Dual-Boot) ==="
    & ".\fh_loader.exe" --port="\\.\$ComPort" --memoryname=ufs --sendxml="rawprogram4_boot_a.xml" --search_path="$stage" --noprompt --showpercentagecomplete --zlpawarehost=1
    if ($LASTEXITCODE -ne 0) { throw "LUN4 boot_a flash failed with exit code $LASTEXITCODE" }

    Write-Output "=== [4/4] Readback SHA-256 Verification: Primary GPT & boot_a ==="
    & ".\fh_loader.exe" --port="\\.\$ComPort" --memoryname=ufs --sendxml="readback_verify.xml" --search_path="$stage" --noprompt --zlpawarehost=1
    if ($LASTEXITCODE -ne 0) { throw "Readback failed with exit code $LASTEXITCODE" }

    $hGptExp = $manifest.sha256."gpt-primary.linux.bin".ToLowerInvariant()
    $hGptGot = (Get-FileHash ".\readback_gpt_pri.bin" -Algorithm SHA256).Hash.ToLowerInvariant()
    $hBootExp = $manifest.sha256."boot_a_linux_db.img".ToLowerInvariant()
    $hBootGot = (Get-FileHash ".\readback_boot_a.img" -Algorithm SHA256).Hash.ToLowerInvariant()
    Write-Output "Primary GPT SHA256: exp=$hGptExp got=$hGptGot"
    Write-Output "boot_a      SHA256: exp=$hBootExp got=$hBootGot"
    if ($hGptExp -ne $hGptGot) { throw "CRITICAL: Primary GPT readback SHA-256 MISMATCH! Do NOT reboot yet." }
    if ($hBootExp -ne $hBootGot) { throw "CRITICAL: boot_a readback SHA-256 MISMATCH! Do NOT reboot yet." }
  } elseif ($Mode -eq "SmokeBootOnly") {
    Write-Output "=== [2/4] Firehose: Flashing LUN4 boot_a ONLY (zero GPT/userdata touch) ==="
    & ".\fh_loader.exe" --port="\\.\$ComPort" --memoryname=ufs --sendxml="rawprogram4_boot_a.xml" --search_path="$stage" --noprompt --showpercentagecomplete --zlpawarehost=1
    if ($LASTEXITCODE -ne 0) { throw "LUN4 boot_a smoke flash failed with exit code $LASTEXITCODE" }

    Write-Output "=== [3/4] Readback SHA-256 Verification: boot_a ==="
    & ".\fh_loader.exe" --port="\\.\$ComPort" --memoryname=ufs --sendxml="readback_boot_only.xml" --search_path="$stage" --noprompt --zlpawarehost=1
    if ($LASTEXITCODE -ne 0) { throw "Readback failed with exit code $LASTEXITCODE" }

    $hBootExp = $manifest.sha256."boot_a_linux_db.img".ToLowerInvariant()
    $hBootGot = (Get-FileHash ".\readback_boot_a.img" -Algorithm SHA256).Hash.ToLowerInvariant()
    Write-Output "boot_a SHA256: exp=$hBootExp got=$hBootGot"
    if ($hBootExp -ne $hBootGot) { throw "CRITICAL: boot_a readback SHA-256 MISMATCH! Flash boot_a_restore.img before rebooting." }
  } elseif ($Mode -eq "RestoreBoot") {
    Write-Output "=== [2/4] Firehose: Restoring original LUN4 boot_a ==="
    & ".\fh_loader.exe" --port="\\.\$ComPort" --memoryname=ufs --sendxml="rawprogram4_boot_a_restore.xml" --search_path="$stage" --noprompt --showpercentagecomplete --zlpawarehost=1
    if ($LASTEXITCODE -ne 0) { throw "LUN4 boot_a restore failed with exit code $LASTEXITCODE" }

    Write-Output "=== [3/4] Readback SHA-256 Verification: restored boot_a ==="
    & ".\fh_loader.exe" --port="\\.\$ComPort" --memoryname=ufs --sendxml="readback_boot_only.xml" --search_path="$stage" --noprompt --zlpawarehost=1
    if ($LASTEXITCODE -ne 0) { throw "Readback failed with exit code $LASTEXITCODE" }

    $hBootExp = $manifest.sha256."boot_a_restore.img".ToLowerInvariant()
    $hBootGot = (Get-FileHash ".\readback_boot_a.img" -Algorithm SHA256).Hash.ToLowerInvariant()
    Write-Output "boot_a SHA256: exp=$hBootExp got=$hBootGot"
    if ($hBootExp -ne $hBootGot) { throw "CRITICAL: restored boot_a SHA-256 MISMATCH!" }
  }

  Write-Output "[PASS] 100% bit-exact readback verified. Resetting tablet..."
  & ".\fh_loader.exe" --port="\\.\$ComPort" --memoryname=ufs --reset --noprompt --zlpawarehost=1
} finally {
  Pop-Location
}
