# BC Cloud: Epson PLQ-22CS / PLQ-22CSM passbook printer (SBI), Epson's driver 1.12d from the SBI field installation manual.
# The kiosk's own PLQ-22 files (PLQ20W32.dll, settings.ini) come with SBI PeriServices, so nothing is copied to C:\TCSKioskPinpad.
# Epson's signature is checked when this package is built (plq22-test.yml); BC Cloud checks the SHA-256 of the zip.
$ErrorActionPreference = 'Stop'
$src = Join-Path $PSScriptRoot 'epson'
$setup = Join-Path $src 'Setup.exe'
function Run-Setup($exe, $arguments, $dir) {
    $p = Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory $dir -PassThru
    $null = $p.Handle
    if (-not $p.WaitForExit(300000)) { $p.Kill(); Write-Output "$arguments took more than 5 minutes and was stopped"; exit 1 }
    Write-Output "Setup.exe $arguments exit code: $($p.ExitCode)"
    # the setup can hand over to a second process: wait for it as well (max 5 minutes)
    $end = (Get-Date).AddMinutes(5)
    do { Start-Sleep -Seconds 2 } while ((Get-Process -Name 'Setup','_ISDel','sures' -ErrorAction SilentlyContinue) -and (Get-Date) -lt $end)
}
# The PLQ-50CSK driver is the same Epson program with a higher number. Over it, the setup asks a question nobody sees: remove it first.
$keys = 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'
$old = Get-ItemProperty $keys -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -like 'EPSON PLQ-50CSK*' }
$oldSetup = "${env:ProgramFiles(x86)}\EPSON\EPSON Scan for Business\PLQ-22\setup\setup.exe"
if ($old -and (Test-Path $oldSetup)) { Run-Setup $oldSetup '/r /NODISP' (Split-Path $oldSetup) }
Run-Setup $setup '/NODISP' $src
$api = Get-ChildItem "${env:ProgramFiles(x86)}\EPSON\PLQ-Driver" -Recurse -Filter PLQStatusApi.dll -ErrorAction SilentlyContinue
if (-not $api) { Write-Output 'Epson PLQ-Driver files are missing after setup'; exit 1 }
Write-Output "Found $($api[0].FullName)"
$ini = 'C:\TCSKioskPinpad\bin\settings.ini'
if (-not ((Test-Path $ini) -and (Select-String -Path $ini -Pattern '^PLQ22:' -Quiet))) { Write-Output 'Note: SBI PeriServices is needed too, it has the PLQ-22 files of the kiosk' }
Write-Output 'Epson PLQ-22 driver installed'
exit 0
