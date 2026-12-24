# BC Cloud: Mantra MIS100V2 iris scanner: Mantra's own driver 2.2.0.0, then Mantra's own RD Service 1.2.2. No window.
# Mantra's signature is checked when this package is built (mantra-iris-test.yml); BC Cloud checks the SHA-256 of the zip.
$ErrorActionPreference = 'Stop'
foreach ($f in 'MIS100V2_Driver_2.2.0.0.exe', 'MantraRDServiceIris_1.2.2.exe') {
    $p = Start-Process -FilePath (Join-Path $PSScriptRoot $f) -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-' -PassThru -Wait
    Write-Output "$f exit code: $($p.ExitCode)"
    if ($p.ExitCode -notin 0, 3010) { exit $p.ExitCode }
}
exit 0
