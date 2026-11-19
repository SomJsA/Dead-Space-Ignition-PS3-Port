param(
    [string]$SessionFile='',
    [Parameter(Mandatory=$true)][uint32]$ThreadId,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
    [ValidateRange(2,60)][int]$Seconds=10
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$info=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $info.pid -ErrorAction SilentlyContinue
$allowed=Join-Path $root 'port/ds-ignition/'
if($info.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $info.executable -or -not $owned.Path.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'A live project Probe is required'}
if($ThreadId -notin @($owned.Threads | ForEach-Object {$_.Id})){throw 'Thread is not in the validated Probe'}
$output=Join-Path $root "artifacts/$Name-rvas.txt"
$report=Join-Path $root "artifacts/$Name.json"
if((Test-Path -LiteralPath $output) -or (Test-Path -LiteralPath $report) -or (Test-Path -LiteralPath ($output+'.timeline.csv')) -or (Test-Path -LiteralPath ($output+'.ready.json')) -or (Test-Path -LiteralPath ($output+'.external-callers.txt'))){throw 'Existing samples are preserved; use a new name'}
if(-not ('IgnitionProbeThreadSampler' -as [type])){Add-Type -Path (Join-Path $PSScriptRoot 'fixtures/probe_thread_sampler.cs')}
$sample=[IgnitionProbeThreadSampler]::Sample($owned.Id,$ThreadId,$Seconds,$output)
[ordered]@{session=$info;sampling=$sample} | ConvertTo-Json -Depth 7 | Set-Content -LiteralPath $report
$sample | ConvertTo-Json -Depth 4 -Compress
