# BC Cloud: MorphoAgent 1.11.23.616, fully silent.
# The vendor setup is silent itself, but its Install.bat starts the "Biometric Common SDK" (InnaITAPI.exe,
# an NSIS installer) with /passive, which NSIS does not know, so its wizard with a "Next" button opens on the
# CSP's screen. This script runs the setup silently, closes that wizard as soon as it appears (it has not
# installed anything yet at that point) and installs the same SDK silently with /S instead.
$ErrorActionPreference = 'Continue'
$setup = Join-Path $PSScriptRoot 'MorphoAgentSetupUpdater.exe'
function Say($t) { Write-Output ("{0:HH:mm:ss} {1}" -f (Get-Date), $t) }

$mine = @{}
$sdkPaths = @()
function Catch-Wizards {
    foreach ($p in @(Get-Process -Name 'InnaITAPI' -ErrorAction SilentlyContinue)) {
        if ($mine.ContainsKey($p.Id)) { continue }
        $path = $null
        try { $path = $p.Path } catch { }
        if (-not $path) { $path = 'C:\MorphoAgent\InnaITAPI.exe' }
        Say "closing the SDK wizard (pid $($p.Id), $path)"
        try { Stop-Process -Id $p.Id -Force -ErrorAction Stop } catch { Say "could not close it: $_" }
        if ($script:sdkPaths -notcontains $path) { $script:sdkPaths += $path }
    }
}

Say "running MorphoAgent setup"
$s = Start-Process -FilePath $setup -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/SP-' -PassThru
while (-not $s.HasExited) { Catch-Wizards; Start-Sleep -Milliseconds 200 }
$s.WaitForExit()
$rc = $s.ExitCode
Say "setup exit $rc"
# Install.bat starts the SDK with "start", so it can appear a moment after the setup has finished.
$until = (Get-Date).AddSeconds(45)
while ((Get-Date) -lt $until) { Catch-Wizards; Start-Sleep -Milliseconds 200 }

if (-not $sdkPaths -and (Test-Path 'C:\MorphoAgent\InnaITAPI.exe')) { $sdkPaths = @('C:\MorphoAgent\InnaITAPI.exe') }
foreach ($path in $sdkPaths) {
    if (-not (Test-Path $path)) { Say "SDK installer not found: $path"; continue }
    Say "installing Biometric Common SDK silently"
    $k = Start-Process -FilePath $path -ArgumentList '/S' -WorkingDirectory (Split-Path $path) -PassThru
    $mine[$k.Id] = $true
    if (-not $k.WaitForExit(300000)) { Say "SDK install still running after 5 minutes"; try { $k.Kill() } catch { } }
    else { Say "SDK exit $($k.ExitCode)" }
}
Catch-Wizards
exit $rc
