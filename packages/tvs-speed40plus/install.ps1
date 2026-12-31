# BC Cloud: TVS Speed 40 Plus (Compuprint SP40PlusT) passbook printer - the same steps as the
# installation video, done silently:
#   1. Compuprint USB virtual COM port driver (USB\VID_3509&PID_C170 -> "COMx")
#   2. Compuprint SP40Plus printer driver (Sp40Plus10_64.inf)
#   3. Printer "Compuprint SP40PlusT" on the printer's COM port (COM1 when the printer is not plugged in), shared
#   4. Compuprint USB driver (Compuscn.inf, USB\VID_3509&PID_8B0D&MI_01), what "SP40Plus MFN" adds in Compuprint's own setup.
#      SBI PeriServices finds the printer only through this one; without it the passbook page shows PERI_INIT_FAILED.
# PeriServices is not touched. Log: C:\ProgramData\BC Cloud\logs\tvs-printer.log
$log = Join-Path $env:ProgramData 'BC Cloud\logs\tvs-printer.log'
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
Start-Transcript -Path $log -Force | Out-Null
$code = 0
try {
    $ErrorActionPreference = 'Stop'

    # The video's "Would you like to install this device software? Publisher: Compuprint" prompt,
    # answered in advance: trust the publisher certificates of both driver catalogs.
    foreach ($cat in (Join-Path $PSScriptRoot 'portdriver\mdcommvirt_64.cat'), (Join-Path $PSScriptRoot 'driver\sp40plus10_64.cat')) {
        try {
            $sig = Get-AuthenticodeSignature -FilePath $cat
            if ($sig.SignerCertificate) {
                $st = New-Object System.Security.Cryptography.X509Certificates.X509Store 'TrustedPublisher', 'LocalMachine'
                $st.Open('ReadWrite'); $st.Add($sig.SignerCertificate); $st.Close()
                Write-Output "Trusted publisher: $($sig.SignerCertificate.Subject) ($($sig.Status))"
            } else { Write-Output "No signer certificate in $cat ($($sig.Status))" }
        } catch { Write-Output "Trust step for $cat : $_" }
    }

    function AddDriver($inf) {
        $out = & pnputil.exe /add-driver "$inf" /install 2>&1
        $rc = $LASTEXITCODE
        Write-Host "pnputil $inf -> $rc"; $out | ForEach-Object { Write-Host "  $_" }   # Write-Output would become part of the answer
        return ($rc -eq 0 -or $rc -eq 3010 -or $rc -eq 259)
    }
    $portOk = AddDriver (Join-Path $PSScriptRoot 'portdriver\MdComVirt.inf')
    $drvOk = AddDriver (Join-Path $PSScriptRoot 'driver\Sp40Plus10_64.INF')

    $name = 'Compuprint SP40PlusT'
    if (-not (Get-PrinterDriver -Name $name -ErrorAction SilentlyContinue)) {
        Add-PrinterDriver -Name $name -InfPath (Join-Path $PSScriptRoot 'driver\Sp40Plus10_64.INF') -ErrorAction SilentlyContinue
    }
    if (-not (Get-PrinterDriver -Name $name -ErrorAction SilentlyContinue)) { Add-PrinterDriver -Name $name }
    # Signed by Microsoft (WHQL). A PC that has it already keeps its own copy: nothing changes on a printer that works.
    if ((& pnputil.exe /enum-drivers) -match 'compuscn\.inf') { $usbOk = $true; Write-Output 'USB driver is already there' }
    else { $usbOk = AddDriver (Join-Path $PSScriptRoot 'usbdriver\Compuscn.inf') }
    & pnputil.exe /scan-devices | Out-Null
    Start-Sleep -Seconds 3

    # COM port of the plugged-in printer, e.g. "... (COM3)"; COM1 otherwise (as in the video)
    $port = 'COM1:'
    $dev = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
           Where-Object { $_.InstanceId -like 'USB\VID_3509&PID_C170*' -and $_.FriendlyName -match '\((COM\d+)\)' } |
           Select-Object -First 1
    if ($dev -and $dev.FriendlyName -match '\((COM\d+)\)') { $port = $Matches[1] + ':'; Write-Output "Printer found: $($dev.FriendlyName)" }
    else { Write-Output 'Printer not plugged in (or no COM port yet): using COM1' }

    if (-not (Get-PrinterPort -Name $port -ErrorAction SilentlyContinue)) { Add-PrinterPort -Name $port }
    $p = Get-Printer -Name $name -ErrorAction SilentlyContinue
    if ($p) { if ($p.PortName -ne $port) { Set-Printer -Name $name -PortName $port } }
    else { Add-Printer -Name $name -DriverName $name -PortName $port }
    try { Set-Printer -Name $name -Shared $true -ShareName $name } catch { Write-Output "Share skipped: $_" }
    Write-Output "Printer '$name' on $port (port driver ok: $portOk, printer driver ok: $drvOk, USB driver ok: $usbOk)"
    if (-not $usbOk) { Write-Output 'FAILED: the USB driver could not be added'; $code = 1 }
} catch {
    Write-Output "FAILED: $_"
    Write-Output $_.ScriptStackTrace
    $code = 1
}
Stop-Transcript | Out-Null
exit $code
