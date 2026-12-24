# BC Cloud: Epson PLQ-22CS / PLQ-22CSM passbook printer (SBI), Epson's driver 1.12d from the SBI field installation manual.
# The kiosk's own PLQ-22 files (PLQ20W32.dll, settings.ini) come with SBI PeriServices, so nothing is copied to C:\TCSKioskPinpad.
$ErrorActionPreference = 'Stop'
$src = Join-Path $PSScriptRoot 'epson'
$setup = Join-Path $src 'Setup.exe'
$sig = Get-AuthenticodeSignature $setup
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'EPSON') { Write-Output "Epson signature: $($sig.Status)"; exit 1 }
$p = Start-Process -FilePath $setup -ArgumentList '/NODISP' -WorkingDirectory $src -PassThru -Wait
Write-Output "Setup.exe /NODISP exit code: $($p.ExitCode)"
Start-Sleep -Seconds 2
# the setup can hand over to a second process: wait for it as well (max 10 minutes)
$end = (Get-Date).AddMinutes(10)
while ((Get-Process -Name 'Setup','_ISDel','sures' -ErrorAction SilentlyContinue) -and (Get-Date) -lt $end) { Start-Sleep -Seconds 2 }
if (-not (Test-Path "${env:ProgramFiles(x86)}\EPSON\PLQ-Driver\PLQ-22\bin\PLQStatusApi.dll")) { Write-Output 'Epson PLQ-Driver files are missing after setup'; exit 1 }
$ini = 'C:\TCSKioskPinpad\bin\settings.ini'
if (-not ((Test-Path $ini) -and (Select-String -Path $ini -Pattern '^PLQ22:' -Quiet))) { Write-Output 'Note: SBI PeriServices is needed too, it has the PLQ-22 files of the kiosk' }
Write-Output 'Epson PLQ-22 driver installed'
exit 0
