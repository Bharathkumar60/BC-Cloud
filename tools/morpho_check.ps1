# Read only: shows which Morpho programs and services run and whether Windows sees the device. Changes nothing.
"--- $(Get-Date -f 'dd-MM HH:mm:ss')"
Get-Process RDServiceL1,IdemiaInteractive*,IdemiaL1RD*,MorphoAgent*,MorphoInter*,06.04* -EA 0 | Select-Object Name,Id,StartTime | Format-Table -Auto
Get-Service *Idemia*,*Morpho*,MSO_* -EA 0 | Select-Object Name,Status,StartType | Format-Table -Auto
Get-PnpDevice -EA 0 | Where-Object { $_.InstanceId -match 'VID_(079B|225D)' } | Select-Object FriendlyName,Status,Present,Problem | Format-Table -Auto
"--- RD service answer"
[Net.ServicePointManager]::SecurityProtocol = 'Tls12'
Get-NetTCPConnection -State Listen -EA 0 | Where-Object { $_.LocalPort -in 11100..11120 -or $_.LocalPort -eq 21100 } | Sort-Object LocalPort | ForEach-Object {
  $n = $_.LocalPort; "port $n : $((Get-Process -Id $_.OwningProcess -EA 0).Name)"
  if ($n -le 11120) { try { $q = [Net.WebRequest]::Create("https://localhost:$n/"); $q.Method = 'RDSERVICE'; $q.Timeout = 5000
    ([IO.StreamReader]$q.GetResponse().GetResponseStream()).ReadToEnd() -split "`n" | Select-Object -First 3 } catch { "   $($_.Exception.Message)" } } }
"--- end"
