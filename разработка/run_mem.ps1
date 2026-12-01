# Run a paint job and record peak memory (working set and private bytes).
# ASCII only: PowerShell 5.1 reads BOM-less files as ANSI and would break UTF-8 strings.
# Script arguments come in env RUN_ARGS separated by '|' so PowerShell never parses them:
#   $env:RUN_ARGS = '--src|path|--side|6000'
#   powershell -File run_mem.ps1 -Python <python.exe> -Script paint_rust.py -Log run.log -Csv mem.csv
param(
    [Parameter(Mandatory = $true)][string]$Python,
    [Parameter(Mandatory = $true)][string]$Script,
    [Parameter(Mandatory = $true)][string]$Log,
    [Parameter(Mandatory = $true)][string]$Csv
)

$ErrorActionPreference = 'Stop'
[string[]]$ScriptArgs = @()
if ($env:RUN_ARGS) { $ScriptArgs = @($env:RUN_ARGS -split '\|') }

Remove-Item $Log, $Csv, ($Log + '.err') -ErrorAction SilentlyContinue
'sec;workingset_mb;private_mb' | Out-File -FilePath $Csv -Encoding ascii

$all = @('-X', 'utf8', $Script)
for ($i = 0; $i -lt $ScriptArgs.Count; $i++) { $all += $ScriptArgs[$i] }

$p = Start-Process -FilePath $Python -ArgumentList $all -PassThru -NoNewWindow `
    -RedirectStandardOutput $Log -RedirectStandardError ($Log + '.err')

$sw = [Diagnostics.Stopwatch]::StartNew()
$peakWs = 0
$peakPr = 0
$samples = 0
while (-not $p.HasExited) {
    try {
        $p.Refresh()
        $ws = [double]$p.WorkingSet64
        $pr = [double]$p.PrivateMemorySize64
    }
    catch { break }
    if ($ws -gt $peakWs) { $peakWs = $ws }
    if ($pr -gt $peakPr) { $peakPr = $pr }
    ('{0:N1};{1:N1};{2:N1}' -f $sw.Elapsed.TotalSeconds, ($ws / 1MB), ($pr / 1MB)) |
        Out-File -FilePath $Csv -Append -Encoding ascii
    $samples++
    Start-Sleep -Seconds 2
}
$p.WaitForExit()
$sw.Stop()

'--- RESULT ---'
'time_s:        {0:N0}  ({1:N1} min)' -f $sw.Elapsed.TotalSeconds, $sw.Elapsed.TotalMinutes
'peak_ws_mb:    {0:N0}  ({1:N2} GB)' -f ($peakWs / 1MB), ($peakWs / 1GB)
'peak_priv_mb:  {0:N0}  ({1:N2} GB)' -f ($peakPr / 1MB), ($peakPr / 1GB)
'samples:       {0}' -f $samples
'exit_code:     {0}' -f $p.ExitCode
