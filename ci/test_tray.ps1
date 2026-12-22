# CI: build exe behaviour - background start (--tray), single instance, show-window flag, scheduled tasks, desktop icons
$ErrorActionPreference = "Continue"
$dir = "$env:ProgramFiles\BC Cloud"; New-Item -ItemType Directory -Force $dir | Out-Null
Copy-Item "dist\BC Cloud.exe" "$dir\BC Cloud.exe" -Force
$exe = "$dir\BC Cloud.exe"; $desk = "$env:PUBLIC\Desktop"; $root = "$env:ProgramData\BC Cloud"
"[InternetShortcut]`r`nURL=https://fi.sbi.bank.in/unifyapp/login/`r`n" | Set-Content "$desk\SBI Unify.url"
"[InternetShortcut]`r`nURL=https://fi.sbi.bank.in/unifyapp/login/`r`n" | Set-Content "$desk\SBI Kiosk.url"
$ok = $true
function bcprocs { @(Get-Process -Name "BC Cloud" -ErrorAction SilentlyContinue) }
Start-Process $exe -ArgumentList "--tray"
Start-Sleep 45
$n = (bcprocs).Count; "running after --tray: $n process(es)"   # onefile = 2 processes (bootloader + app)
if ($n -lt 1) { $ok = $false }
"desktop: " + ((Get-ChildItem $desk -Name) -join ", ")
foreach ($f in "SBI Kiosk.lnk", "SBI BC Portal.lnk", "BC Cloud Website.lnk", "BC Cloud.lnk") { if (-not (Test-Path "$desk\$f")) { "MISSING $f"; $ok = $false } }
foreach ($f in "SBI Unify.url", "SBI Kiosk.url") { if (Test-Path "$desk\$f") { "LEFTOVER $f"; $ok = $false } }
# second start (agent double-clicks icon) must not start another copy, only show the window
Start-Process $exe; Start-Sleep 25
$n2 = (bcprocs).Count; "after second start: $n2 process(es)"; if ($n2 -ne $n) { $ok = $false }
if (Test-Path "$root\show_window.flag") { "flag NOT consumed"; $ok = $false } else { "show flag consumed" }
# delete a quick link: it comes back at the next check
Remove-Item "$desk\SBI Kiosk.lnk"
foreach ($t in "BC Cloud\Update check at login", "BC Cloud\Check every 10 minutes") {
  $q = schtasks /Query /TN $t /V /FO LIST | Out-String
  "$t :: " + (($q -split "`n" | Select-String "Task To Run|Run As User|Logon Mode") -join " ; ")
  if ($q -notmatch "BC Cloud.exe") { $ok = $false }
}
$x = [xml](schtasks /Query /TN "BC Cloud\Update check at login" /XML | Out-String)
"logon task args: " + $x.Task.Actions.Exec.Arguments + " runlevel: " + $x.Task.Principals.Principal.RunLevel + " trigger: " + $x.Task.Triggers.LogonTrigger.Delay
if ($x.Task.Actions.Exec.Arguments -notmatch "--tray" -or $x.Task.Principals.Principal.RunLevel -ne "HighestAvailable") { $ok = $false }
# like a restart: stop BC Cloud, run the login task, it must start again by itself (no window)
bcprocs | Stop-Process -Force; Start-Sleep 3; Remove-Item "$root\quick_links.json" -ErrorAction SilentlyContinue
schtasks /Run /TN "BC Cloud\Update check at login" | Out-Null
Start-Sleep 45
$n3 = (bcprocs).Count; "after login task: $n3 process(es)"; if ($n3 -lt 1) { $ok = $false }
if (-not (Test-Path "$desk\SBI Kiosk.lnk")) { "deleted SBI Kiosk not back"; $ok = $false } else { "SBI Kiosk back" }
Get-Content "$root\logs\bc_cloud.log" -Tail 15
if ($ok) { "RESULT PASS"; exit 0 } else { "RESULT FAIL"; exit 1 }
