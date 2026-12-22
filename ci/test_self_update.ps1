# Start an old released BC Cloud and check that it updates itself to the build in the live update list.
# -Cache stale: first put an old update list (1.0.3) in its offline copy, like the CSP PC that failed.
param([string]$Old = "25.9.2", [string]$Cache = "none")
$ErrorActionPreference = "Stop"
$live = (Invoke-WebRequest -UseBasicParsing "https://raw.githubusercontent.com/Bharathkumar60/BC-Cloud/main/config/manifest-v2.json?t=$(Get-Random)").Content | ConvertFrom-Json
Write-Host "live list: $($live.app.display) build $($live.app.version) $($live.app.url)"
$dir = "C:\Program Files\BC Cloud"; New-Item -ItemType Directory -Force $dir | Out-Null
$exe = Join-Path $dir "BC Cloud.exe"
Invoke-WebRequest -UseBasicParsing "https://github.com/Bharathkumar60/BC-Cloud/releases/download/app-v$Old/BC.Cloud.exe" -OutFile $exe
$oldHash = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
Write-Host "old $Old sha $oldHash"
$data = "C:\ProgramData\BC Cloud"; New-Item -ItemType Directory -Force $data | Out-Null
if ($Cache -eq "stale") {
  $s = (Invoke-WebRequest -UseBasicParsing "https://raw.githubusercontent.com/Bharathkumar60/BC-Cloud/00eba11/config/manifest-v2.json").Content
  Set-Content -Path (Join-Path $data "manifest.cache.json") -Value $s -Encoding UTF8
  Write-Host "stale copy written (1.0.3)"
}
Start-Process $exe -ArgumentList "--background"
$log = Join-Path $data "logs\bc_cloud.log"
$deadline = (Get-Date).AddMinutes(6); $ok = $false
while ((Get-Date) -lt $deadline) {
  Start-Sleep 10
  if (Test-Path $log) {
    if (Select-String -Path $log -SimpleMatch "self-update: $($live.app.version) ->" -Quiet) { $ok = $true; break }
  }
}
Start-Sleep 15
if (Test-Path $log) { Get-Content $log -Tail 40 }
$newHash = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
Write-Host "exe sha now $newHash (list wants $($live.app.sha256))"
Get-Process | Where-Object { $_.ProcessName -like "BC Cloud*" } | Select-Object Id, ProcessName, Path | Format-Table | Out-String | Write-Host
if (-not $ok -or $newHash -ne $live.app.sha256) { Write-Host "FAIL"; exit 1 }
Write-Host "PASS: $Old updated itself to $($live.app.display) (build $($live.app.version))"
