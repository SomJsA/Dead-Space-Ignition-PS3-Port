param(
 [Parameter(Mandatory=$true)][ValidatePattern('^[a-z0-9-]+$')][string]$Name,
 [ValidateRange(10,60)][int]$Seconds=20,
 [ValidateRange(1,100)][double]$MaxBusyPercent=20,
 [ValidateRange(0,100)][double]$MaxBusyRange=15,
 [ValidateRange(0,100)][double]$MaxBusyStdDev=3
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$output=Join-Path $root ('artifacts/'+$Name+'.json')
if(Test-Path -LiteralPath $output){throw 'Existing host stability evidence is preserved'}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Sample host-only stability before starting a gameplay probe'}
(Get-Process -Id $PID).PriorityClass='BelowNormal'
if(-not ('IgnitionProbeHostLoad' -as [type])){Add-Type -Path (Join-Path $PSScriptRoot 'fixtures/probe_host_load.cs')}
$meter=[IgnitionProbeHostLoad]::new([uint32]$PID)
$null=$meter.Capture()
$samples=[Collections.Generic.List[object]]::new()
$clock=[Diagnostics.Stopwatch]::StartNew()
try{
 $samples.Add($meter.Capture())
 while($clock.Elapsed.TotalSeconds -lt $Seconds){
  Start-Sleep -Milliseconds 500
  $samples.Add($meter.Capture())
 }
}finally{$meter.Dispose()}
$raw=$samples.ToArray()
$busySamples=[Collections.Generic.List[double]]::new()
for($i=1;$i -lt $raw.Count;$i++){
 $prev=$raw[$i-1];$cur=$raw[$i]
 $idle=[double]$cur.system_idle_100ns-[double]$prev.system_idle_100ns
 $total=([double]$cur.system_idle_100ns+[double]$cur.system_kernel_100ns+[double]$cur.system_user_100ns)-
        ([double]$prev.system_idle_100ns+[double]$prev.system_kernel_100ns+[double]$prev.system_user_100ns)
 if($total -gt 0){$busySamples.Add(100.0*(1.0-$idle/$total))}
}
$busy=@($busySamples.ToArray())
if($busy.Count){
 $avg=($busy|Measure-Object -Average).Average
 $min=($busy|Measure-Object -Minimum).Minimum
 $max=($busy|Measure-Object -Maximum).Maximum
 $range=$max-$min
 $variance=(($busy|ForEach-Object {($_-$avg)*($_-$avg)}|Measure-Object -Sum).Sum)/$busy.Count
 $stddev=[math]::Sqrt([math]::Max(0,$variance))
}else{$avg=$min=$max=$range=$stddev=$null}
$gate=($null -ne $avg -and $avg -le $MaxBusyPercent -and $range -le $MaxBusyRange -and $stddev -le $MaxBusyStdDev)
@{kind='Host-only query counters before gameplay; no projects stopped';seconds=$Seconds;logical_processors=$meter.logical_processors;processor_groups=$meter.processor_groups;clock_frequency=[Diagnostics.Stopwatch]::Frequency;samples=$raw;busy_percent_samples=$busy;busy_summary=[ordered]@{average_percent=$avg;minimum_percent=$min;maximum_percent=$max;range_percent=$range;stddev_percent=$stddev};gate=[ordered]@{passed=[bool]$gate;max_average_percent=$MaxBusyPercent;max_range_percent=$MaxBusyRange;max_stddev_percent=$MaxBusyStdDev};rule='Exploratory start gate: average system busy <=20%, range <=15 percentage points, and standard deviation <=3 percentage points. Passing does not prove subsequent game windows or per-core/GPU interference comparable.'} | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $output
Write-Output $output
