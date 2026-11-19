param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
    [string]$SessionFile='',
    [ValidateRange(5,40)][int]$Seconds=20,
    [switch]$PauseAfter
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$info=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $info.pid -ErrorAction SilentlyContinue
if($info.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.Path -ne $info.executable -or $owned.ProcessName -ne 'DSIgnitionProbe'){throw 'A live isolated probe is required'}
$output=Join-Path $root "artifacts/$Name.json"
if(Test-Path -LiteralPath $output){throw 'Existing measurements are preserved; choose a new name'}
if(-not ('IgnitionProbeHostLoad' -as [type])){Add-Type -Path (Join-Path $PSScriptRoot 'fixtures/probe_host_load.cs')}
$hostMeter=[IgnitionProbeHostLoad]::new([uint32]$info.pid)
$hostMeter.Capture() | Out-Null # warm P/Invoke/JIT before the capture and timing boundary
$start=& (Join-Path $PSScriptRoot 'capture-local-probe.ps1') -SessionFile $SessionFile -Name ($Name+'-begin') | ConvertFrom-Json
$stream=[IO.FileStream]::new($info.stderr,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
$null=$stream.Seek(0,[IO.SeekOrigin]::End)
$reader=[IO.StreamReader]::new($stream,[Text.Encoding]::UTF8,$true)
$startOffset=$stream.Position
$priority=$owned.PriorityClass.ToString()
$clock=[Diagnostics.Stopwatch]::StartNew()
$clockStartTicks=[Diagnostics.Stopwatch]::GetTimestamp()-$clock.ElapsedTicks
$startedUtc=[DateTime]::UtcNow.ToString('o')
$hostSamples=[Collections.Generic.List[object]]::new()
$hostSamples.Add($hostMeter.Capture())
$cpuBegin=@{}
foreach($thread in $owned.Threads){try{$cpuBegin[$thread.Id]=$thread.TotalProcessorTime.TotalMilliseconds}catch{}}
$samples=[Collections.Generic.List[object]]::new()
$pacing=[Collections.Generic.List[object]]::new()
$frameGaps=[Collections.Generic.List[object]]::new()
$partial=''
try {
    while($clock.Elapsed.TotalSeconds -lt $Seconds){
        Start-Sleep -Milliseconds 200
        if($owned.HasExited){throw 'Probe exited during measurement'}
        $hostSamples.Add($hostMeter.Capture())
        $partial+=$reader.ReadToEnd()
        $lines=$partial -split "`n"
        $partial=$lines[-1]
        if($lines.Count -lt 2){continue}
        foreach($line in $lines[0..($lines.Count-2)]){
            if($line -match '^\[DISPLAY\] ([0-9.]+) presents/s \| ([0-9.]+) batches/s \| speed=([0-9.]+)x'){
                $samples.Add([ordered]@{elapsed=[Math]::Round($clock.Elapsed.TotalSeconds,3);presents=[double]$Matches[1];batches=[double]$Matches[2];speed=[double]$Matches[3]})
            }elseif($line -match '^\[FRAME_GAP\] gap_ms=([0-9.]+) qpc_seconds=([0-9.]+) pace_ms=([0-9.]+) present_ms=([0-9.]+) prior_fence_ms=([0-9.]+) prior_title_ms=([0-9.]+) tid=([0-9]+) window_tid=([0-9]+) speed=([0-9]+)x'){
                $gap=[ordered]@{reader_elapsed=[Math]::Round($clock.Elapsed.TotalSeconds,3);gap_ms=[double]$Matches[1];native_qpc_seconds=[double]$Matches[2];native_elapsed=[double]$Matches[2]-$clockStartTicks/[double][Diagnostics.Stopwatch]::Frequency;pace_ms=[double]$Matches[3];present_ms=[double]$Matches[4];prior_fence_ms=[double]$Matches[5];prior_title_ms=[double]$Matches[6];tid=[int]$Matches[7];window_tid=[int]$Matches[8];speed=[int]$Matches[9]}
                foreach($field in @('sync_ms','signal_ms','event_ms','wait_ms','batch','gpu_valid','gpu_batch','gpu_ms','gpu_pending')){
                    $value=[regex]::Match($line,'(?:^|\s)'+$field+'=([0-9.]+)(?=\s|$)')
                    $gap[$field]=if($value.Success){[double]$value.Groups[1].Value}else{$null}
                }
                $frameGaps.Add($gap)
            }elseif($line -match '^\[PACE\] ([0-9]+) frames ([0-9]+) waited \| requested ([0-9.]+)ms actual ([0-9.]+)ms max_overshoot ([0-9.]+)ms \| Present ([0-9.]+)ms'){
                $pacing.Add([ordered]@{elapsed=[Math]::Round($clock.Elapsed.TotalSeconds,3);frames=[int]$Matches[1];waited=[int]$Matches[2];requested_ms=[double]$Matches[3];actual_ms=[double]$Matches[4];max_overshoot_ms=[double]$Matches[5];present_ms=[double]$Matches[6]})
            }
        }
    }
}
finally {$endOffset=$stream.Position;$reader.Dispose();$hostMeter.Dispose()}
$cpuElapsed=$clock.Elapsed.TotalSeconds
$owned.Refresh()
$cpuThreads=@(foreach($thread in $owned.Threads){
    try {if($cpuBegin.ContainsKey($thread.Id)){
        $delta=$thread.TotalProcessorTime.TotalMilliseconds-$cpuBegin[$thread.Id]
        [ordered]@{tid=$thread.Id;cpu_ms=[Math]::Round($delta,3);average_cores=[Math]::Round($delta/($cpuElapsed*1000),4)}
    }}catch{}
})
$cpuThreads=@($cpuThreads | Sort-Object { $_.cpu_ms } -Descending)
$end=& (Join-Path $PSScriptRoot 'capture-local-probe.ps1') -SessionFile $SessionFile -Name ($Name+'-end') | ConvertFrom-Json
if($PauseAfter){
    & (Join-Path $PSScriptRoot 'send-probe-input.ps1') -SessionFile $SessionFile -Mask 0x0008 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null
    Start-Sleep -Milliseconds 500
}
$values=@($samples | ForEach-Object {$_.presents} | Sort-Object)
$median=if($values.Count){($values[[int][Math]::Floor(($values.Count-1)/2)]+$values[[int][Math]::Floor($values.Count/2)])/2}else{$null}
$result=[ordered]@{kind='bounded hidden native presents; not visible FPS proof';scene_verified=$false;verification='Inspect both native final frames before accepting gameplay rates';session=$info;seconds=$Seconds;process_priority=$priority;stderr_start_offset=$startOffset;stderr_end_offset=$endOffset;begin=$start;end=$end;samples=$samples.ToArray();pacing_samples=$pacing.ToArray();cpu_window_seconds=$cpuElapsed;cpu_threads=$cpuThreads;count=$values.Count;median=$median;min=if($values.Count){$values[0]}else{$null};max=if($values.Count){$values[-1]}else{$null};paused_after=[bool]$PauseAfter}
$result['clock_start_ticks']=$clockStartTicks
$result['frame_gap_samples']=$frameGaps.ToArray()
$result['clock_frequency']=[Diagnostics.Stopwatch]::Frequency
$result['started_utc']=$startedUtc
$result['host_load']=[ordered]@{mode='query-only-system-process-counters';logical_processors=$hostMeter.logical_processors;processor_groups=$hostMeter.processor_groups;samples=$hostSamples.ToArray();limitations='System CPU counters include idle in kernel time; background estimate subtracts game process CPU. Totals do not prove equal per-core contention, boost frequency, memory/cache pressure or other-process GPU load. Cycles are raw counters, never converted to time.'}
$result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $output
[ordered]@{path=$output;count=$values.Count;median=$median;begin=$start.path;end=$end.path} | ConvertTo-Json -Compress
