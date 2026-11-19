param(
 [string]$SessionFile='',
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
 [ValidateRange(5,60)][int]$Seconds=35
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$s=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $s.pid -ErrorAction SilentlyContinue
if($s.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $s.executable -or -not $owned.Path.StartsWith((Join-Path $root 'port/ds-ignition/'),[StringComparison]::OrdinalIgnoreCase)){throw 'A live project Probe is required'}
if((Get-FileHash -LiteralPath $s.executable).Hash.ToLowerInvariant() -ne $s.executable_sha256){throw 'Probe binary changed'}
$prefix=Join-Path $root ('artifacts/'+$Name)
if(@(Get-ChildItem -LiteralPath (Join-Path $root 'artifacts') -Filter ($Name+'*')).Count){throw 'Existing CPU timeline evidence is preserved'}
if(-not ('IgnitionProbeProcessCpuSampler' -as [type])){Add-Type -Path (Join-Path $PSScriptRoot 'fixtures/probe_process_cpu_sampler.cs')}
$sample=[IgnitionProbeProcessCpuSampler]::Sample($s.pid,$Seconds,$prefix)
$threadReports=@(foreach($item in $sample.threads){
 $path=$prefix+'-thread-'+$item.tid+'.json'
 $sampling=[ordered]@{pid=$s.pid;tid=$item.tid;samples=$item.samples;timeline_file=$item.timeline_file;cpu_time_query_failures=$item.cpu_time_query_failures;timestamp_frequency=$sample.timestamp_frequency;started_timestamp=$sample.started_timestamp;actual_elapsed_seconds=$sample.actual_elapsed_seconds;mode=$sample.mode}
 [ordered]@{session=$s;sampling=$sampling} | ConvertTo-Json -Depth 7 | Set-Content -LiteralPath $path -Encoding utf8
 $path
})
[ordered]@{session=$s;sampling=$sample;thread_reports=$threadReports} | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath ($prefix+'.json') -Encoding utf8
[ordered]@{report=($prefix+'.json');threads=$threadReports.Count;mode=$sample.mode} | ConvertTo-Json -Compress
