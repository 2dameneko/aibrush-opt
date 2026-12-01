# Sample one process until it exits; report peak working set and private bytes (ASCII only).
#   powershell -File watch_mem.ps1 -ProcId 1234 -Csv mem.csv -Log run.log
param(
    [Parameter(Mandatory = $true)][int]$ProcId,
    [Parameter(Mandatory = $true)][string]$Csv,
    [string]$Log = ''
)

$ErrorActionPreference = 'Stop'
'sec;workingset_mb;private_mb;cpu_s' | Out-File -FilePath $Csv -Encoding ascii
$sw = [Diagnostics.Stopwatch]::StartNew()
$peakWs = 0
$peakPr = 0
$samples = 0
while ($true) {
    $p = Get-Process -Id $ProcId -ErrorAction SilentlyContinue
    if ($null -eq $p) { break }
    $ws = [double]$p.WorkingSet64
    $pr = [double]$p.PrivateMemorySize64
    $cpu = [double]$p.CPU
    if ($ws -gt $peakWs) { $peakWs = $ws }
    if ($pr -gt $peakPr) { $peakPr = $pr }
    ('{0:N1};{1:N1};{2:N1};{3:N1}' -f $sw.Elapsed.TotalSeconds, ($ws / 1MB), ($pr / 1MB), $cpu) |
        Out-File -FilePath $Csv -Append -Encoding ascii
    $samples++
    Start-Sleep -Seconds 2
}
$sw.Stop()
'--- PEAK ---'
'observed_s:    {0:N0}' -f $sw.Elapsed.TotalSeconds
'peak_ws_mb:    {0:N0}  ({1:N2} GB)' -f ($peakWs / 1MB), ($peakWs / 1GB)
'peak_priv_mb:  {0:N0}  ({1:N2} GB)' -f ($peakPr / 1MB), ($peakPr / 1GB)
'samples:       {0}' -f $samples
