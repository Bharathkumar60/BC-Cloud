# BC Cloud: Ingenico MOVE2500 Micro ATM: Ingenico's own signed USB driver 3.40, no window.
# It names the port "Ingenico Move2500", the name SBI PeriServices looks for. /leave_usbser keeps the Windows USB serial
# driver (usbser), which the TVS Speed 40+ passbook printer needs: without it the setup removes that driver.
# Ingenico's signature is checked when this package is built (move2500-test.yml); BC Cloud checks the SHA-256 of the zip.
$ErrorActionPreference = 'Stop'
$p = Start-Process -FilePath (Join-Path $PSScriptRoot 'IngenicoUSBDrivers_3.40_setup_SIGNED.exe') -ArgumentList '/S','/leave_usbser' -PassThru
$null = $p.Handle
if (-not $p.WaitForExit(600000)) { $p.Kill(); Write-Output 'Setup took more than 10 minutes and was stopped'; exit 1 }
Write-Output "Ingenico setup exit code: $($p.ExitCode)"
if ($p.ExitCode -eq 1) { Write-Output 'Installed. Restart the PC to finish.'; exit 3010 }
if ($p.ExitCode -eq 2) { Write-Output 'The old Ingenico driver was removed. Restart the PC, then install again.'; exit 1 }
exit $p.ExitCode
