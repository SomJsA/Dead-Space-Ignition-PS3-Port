param(
 [string]$SessionFile='',
 [Parameter(Mandatory=$true)][uint32]$ThreadId,
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
 [ValidateRange(2,60)][int]$Seconds=10
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$s=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $s.pid -ErrorAction SilentlyContinue
if($s.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $s.executable -or -not $owned.Path.StartsWith((Join-Path $root 'port/ds-ignition/'),[StringComparison]::OrdinalIgnoreCase)){throw 'Only a live owned project Probe is allowed'}
if((Get-FileHash -LiteralPath $s.executable).Hash.ToLowerInvariant() -ne $s.executable_sha256 -or $ThreadId -notin @($owned.Threads | ForEach-Object Id)){throw 'Probe binary or thread ownership changed'}
$sampler=Join-Path $root 'artifacts/probe-stack-sampler-20261102/probe_stack_sampler.exe'
if(-not(Test-Path -LiteralPath $sampler)){throw 'Build the native stack sampler first'}
$output=Join-Path $root ('artifacts/'+$Name+'-rvas.txt');$report=Join-Path $root ('artifacts/'+$Name+'.json')
if((Test-Path -LiteralPath $report) -or @(Get-ChildItem -LiteralPath (Join-Path $root 'artifacts') -Filter ($Name+'-rvas.txt*')).Count){throw 'Existing stack evidence is preserved'}
& $sampler $s.pid $ThreadId $Seconds $s.executable $output --sample
if($LASTEXITCODE){throw 'Native stack sampler failed'}
$sample=Get-Content -LiteralPath ($output+'.sampling.json') -Raw | ConvertFrom-Json
if($sample.pid -ne $s.pid -or $sample.tid -ne $ThreadId -or $sample.mode -ne 'snapshot-stack-unwind'){throw 'Native sampling identity differs'}
$sample | Add-Member -NotePropertyName scope -NotePropertyValue 'x64 unwind from captured stack after resume; other reads restricted to module images; bounded to64frames/64KB stack'
$sample | Add-Member -NotePropertyName sampler_sha256 -NotePropertyValue (Get-FileHash -LiteralPath $sampler).Hash.ToLowerInvariant()
[ordered]@{session=$s;sampling=$sample} | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $report -Encoding utf8
[ordered]@{report=$report;tid=$ThreadId;samples=$sample.samples;unwound_samples=$sample.unwound_samples;max_suspend_ms=$sample.max_suspend_ms} | ConvertTo-Json -Compress
