# BC Cloud: TVS Speed 40 Plus (Compuprint SP40Plus) passbook printer driver, silent install.
# Adds the signed driver to Windows and registers it, so the printer is set up
# automatically when its USB cable is plugged in.
$ErrorActionPreference = 'Stop'
$inf = Join-Path $PSScriptRoot 'driver\Sp40Plus10_64.INF'
& pnputil.exe /add-driver "$inf" /install | Out-Null
$rc = $LASTEXITCODE
if ($rc -ne 0 -and $rc -ne 3010 -and $rc -ne 259) { exit $rc }   # 259 = already installed
foreach ($name in 'Compuprint SP40Plus', 'Compuprint SP40') {
    if (-not (Get-PrinterDriver -Name $name -ErrorAction SilentlyContinue)) {
        Add-PrinterDriver -Name $name
    }
}
# If the printer is already connected, make Windows pick up the new driver now.
& pnputil.exe /scan-devices | Out-Null
exit 0
