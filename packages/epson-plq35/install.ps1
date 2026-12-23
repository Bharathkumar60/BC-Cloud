# BC Cloud: Epson PLQ-35 passbook printer (Bank of Baroda), silent install of Epson's own signed driver.
# Epson's setup program always opens its window, so the driver goes in through Windows itself: it is added to the
# driver store and registered. Windows then sets the printer up when its USB cable is plugged in.
$ErrorActionPreference = 'Stop'
$name = 'EPSON PLQ-35 ESC/P2'
if (-not [Environment]::Is64BitOperatingSystem) { Write-Output 'This package is for 64-bit Windows'; exit 1 }
$inf = Join-Path $PSScriptRoot 'WINX64\EBSD165B.INF'
$sig = Get-AuthenticodeSignature (Join-Path $PSScriptRoot 'WINX64\ebsd165b.cat')
if ($sig.Status -ne 'Valid') { Write-Output "Driver signature: $($sig.Status)"; exit 1 }
& pnputil.exe /add-driver "$inf" /install
$rc = $LASTEXITCODE
if ($rc -ne 0 -and $rc -ne 3010 -and $rc -ne 259) { exit $rc }        # 259 = already there
if (-not (Get-PrinterDriver -Name $name -ErrorAction SilentlyContinue)) { Add-PrinterDriver -Name $name }
& pnputil.exe /scan-devices                                           # a printer that is already plugged in
if (-not (Get-PrinterDriver -Name $name -ErrorAction SilentlyContinue)) { Write-Output 'Driver is not registered'; exit 1 }
exit 0
