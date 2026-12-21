# BC Cloud: CH341 USB-serial (GPS device) driver 3.8.2023.02, silent install.
# Adds the signed WCH driver to Windows; the GPS device picks it up when plugged in.
$inf = Join-Path $PSScriptRoot 'driver\CH341SER.INF'
& pnputil.exe /add-driver "$inf" /install | Out-Null
$rc = $LASTEXITCODE
if ($rc -ne 0 -and $rc -ne 3010 -and $rc -ne 259) { exit $rc }   # 259 = already up to date
& pnputil.exe /scan-devices | Out-Null
exit 0
