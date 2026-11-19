# Measure a native playing SO world, verifying time and pause on both sides.
# Call while gameplay is running, after the tutorial and any desired spawns.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
    [ValidateRange(5,30)][int]$Seconds=20,
    [switch]$StopAfter,
    [switch]$StressInput,
    [switch]$CpuTimeline,
    [switch]$StackSamples,
    [string]$TitleClockObservationDirectory=''
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
. (Join-Path $PSScriptRoot 'probe-stress-io.ps1')
. (Join-Path $PSScriptRoot 'probe-profiling-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
$s=Get-Content (Join-Path $root 'artifacts/probe-current.json') -Raw | ConvertFrom-Json
$sessionFile=Join-Path $root ('artifacts/probe-session-'+$s.stamp+'.json')
$owned=Get-Process -Id $s.pid -ErrorAction SilentlyContinue
if($s.kind -ne 'hidden-native-probe' -or $s.profile -notmatch '^so-' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $s.executable){throw 'An owned isolated SO Probe is required'}
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing SO measurement is preserved'}
$null=New-Item -ItemType Directory -Path $folder
$profile=Join-Path $root ('artifacts/profiles/'+$s.profile+'/dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA/PROFILE.DAT')
$state=[ordered]@{kind='native System Override paired pause and clock measurement';session=$s;profile_before_sha256=(Get-FileHash -LiteralPath $profile).Hash.ToLowerInvariant();outcome='running';guest_memory_writes=$false;foreground_verified=$false}
$stress=$null
$profiling=$null
function Guard {
    if($owned.HasExited){throw 'Owned SO Probe exited'}
    if(Get-Process DSIgnitionPlay,DSIgnitionRecomp -ErrorAction SilentlyContinue){throw 'Player game appeared; stop own SO measurement'}
    $current=Get-Content (Join-Path $root 'artifacts/probe-current.json') -Raw | ConvertFrom-Json
    if($current.pid -ne $s.pid -or $current.stamp -ne $s.stamp){throw 'SO Probe ownership changed'}
    if((Get-Content -LiteralPath $s.speed -Raw).Trim() -ne '1'){throw 'SO measurement requires 1x guest logic'}
}
function Press([string]$Mask){Guard;& (Join-Path $PSScriptRoot 'send-probe-input.ps1') -SessionFile $sessionFile -Mask $Mask -Reports 4 -HoldMilliseconds 200 -Release | Out-Null}
function Observe([string]$Suffix){
    Guard
    $o=& (Join-Path $PSScriptRoot 'inspect-probe-system-override.ps1') -Name ($Name+'-'+$Suffix) -SessionFile $sessionFile | ConvertFrom-Json
    if($o.level -ne 'hack_1_2.tur' -or $o.root_phase478 -ne 6 -or $o.world_state130 -ne 1){throw 'Expected active first SO world differs'}
    return $o
}
function Compare-SOStates($A,$B,[bool]$MustMove){
    if($A.native_root -ne $B.native_root -or $A.world -ne $B.world -or $A.source_sha256 -ne $B.source_sha256){throw 'Native SO world identity changed'}
    $delta=[double]$B.world_time124-[double]$A.world_time124
    if($MustMove -and $delta -le .1){throw 'Native SO clock did not advance'}
    if(-not $MustMove){
        if([Math]::Abs($delta) -gt .000001){throw 'Native SO clock did not remain paused'}
        if(($A.unit_category_counts -join ',') -ne ($B.unit_category_counts -join ',')){throw 'Native unit counts changed during pause'}
    }
    $motions=@(foreach($unit in $A.slot3_units){
        $next=@($B.slot3_units | Where-Object address -EQ $unit.address)
        if($next.Count -eq 1){
            $dx=[double]$next[0].position[0]-[double]$unit.position[0];$dy=[double]$next[0].position[1]-[double]$unit.position[1]
            $distance=[Math]::Sqrt($dx*$dx+$dy*$dy)
            if(-not $MustMove -and $distance -gt .000001){throw 'Native unit moved during pause'}
            @{address=$unit.address;distance=$distance}
        }elseif(-not $MustMove){throw 'Native unit identity changed during pause'}
    })
    # Original e66fc increments +124 only in world_state130=1. The clock is
    # stable on pause and avoids racing a unit that dies during non-atomic reads.
    @{world_time_delta=$delta;unit_motion=$motions;unit_motion_observed=(@($motions | Where-Object distance -GT .01).Count -gt 0)}
}
try {
    Press '0x0008'
    $state['paused_a']=Observe 'paused-a';$state['paused_b']=Observe 'paused-b'
    if($state.paused_a.unit_category_counts[3] -lt 1){throw 'No native slot-3 unit from the gameplay input is present'}
    $state['paused_before_delta']=Compare-SOStates $state.paused_a $state.paused_b $false
    if($TitleClockObservationDirectory){$state['title_clock_before']=& (Join-Path $PSScriptRoot 'observe-title-clock.ps1') -SessionFile $sessionFile -OutputDirectory (Join-Path $TitleClockObservationDirectory 'before')|ConvertFrom-Json}
    $cpuBefore=@{};foreach($t in $owned.Threads){try{$cpuBefore[$t.Id]=$t.TotalProcessorTime.TotalMilliseconds}catch{}}
    Press '0x4000'
    $state['playing_a']=Observe 'playing-a';$state['playing_b']=Observe 'playing-b'
    $state['running_delta']=Compare-SOStates $state.playing_a $state.playing_b $true
    $measurementStart=$state.playing_b
    if($CpuTimeline -or $StackSamples){
        $owned.Refresh()
        $hot=@(foreach($t in $owned.Threads){try{if($cpuBefore.ContainsKey($t.Id)){[pscustomobject]@{tid=$t.Id;cpu_ms=$t.TotalProcessorTime.TotalMilliseconds-$cpuBefore[$t.Id]}}}catch{}}) | Sort-Object cpu_ms -Descending | Select-Object -First 4
        $state['prefix_cpu_threads']=$hot
        Press '0x0008'
        $state['profiling_paused_a']=Observe 'profiling-paused-a';$state['profiling_paused_b']=Observe 'profiling-paused-b'
        $state['profiling_pause_delta']=Compare-SOStates $state.profiling_paused_a $state.profiling_paused_b $false
        $profiling=Start-ProbeProfiling $Name $sessionFile $folder ($Seconds+15) $hot $CpuTimeline.IsPresent $StackSamples.IsPresent
        $state['profiling_threads']=$profiling.threads
        Press '0x4000'
        $state['profiling_resumed_a']=Observe 'profiling-resumed-a';$state['profiling_resumed_b']=Observe 'profiling-resumed-b'
        $state['profiling_resumed_delta']=Compare-SOStates $state.profiling_resumed_a $state.profiling_resumed_b $true
        $measurementStart=$state.profiling_resumed_b
    }
    if($StressInput){$stress=Start-ProbeStress 'SystemOverride' $Name $sessionFile ($Seconds+4)}
    $state['measurement']=& (Join-Path $PSScriptRoot 'measure-probe-scene.ps1') -Name ($Name+'-playing') -SessionFile $sessionFile -Seconds $Seconds | ConvertFrom-Json
    if($StressInput){$state['stress_input']=Wait-ProbeStress $stress}
    $state['playing_after']=Observe 'playing-after'
    $state['continuous_running_delta']=Compare-SOStates $measurementStart $state.playing_after $true
    Press '0x0008'
    $state['paused_after_a']=Observe 'paused-after-a';$state['paused_after_b']=Observe 'paused-after-b'
    $state['paused_after_delta']=Compare-SOStates $state.paused_after_a $state.paused_after_b $false
    if($TitleClockObservationDirectory){$state['title_clock_after']=& (Join-Path $PSScriptRoot 'observe-title-clock.ps1') -SessionFile $sessionFile -OutputDirectory (Join-Path $TitleClockObservationDirectory 'after')|ConvertFrom-Json}
    if($profiling){$results=Wait-ProbeProfiling $profiling;foreach($key in $results.Keys){$state[$key]=$results[$key]}}
    $state.outcome='Native clock, active phase, unit counts and paused states verified around measured window'
}catch {$state.outcome=$_.Exception.Message;throw}
finally {
    try {
        Stop-ProbeStress $stress
        Stop-ProbeProfiling $profiling
        $state['profile_after_sha256']=(Get-FileHash -LiteralPath $profile).Hash.ToLowerInvariant()
        Write-ProbeSessionJson (Join-Path $folder 'report.json') $state
    }finally {
        if($StopAfter -and -not $owned.HasExited){
            Stop-Process -Id $owned.Id -Force;$null=$owned.WaitForExit(5000)
            $s.stage='Native SO clock measurement ended; own probe stopped'
            Write-ProbeSessionJson $sessionFile $s;Write-ProbeSessionJson (Join-Path $root 'artifacts/probe-current.json') $s
        }
    }
}
[ordered]@{report=(Join-Path $folder 'report.json');outcome=$state.outcome;profile_unchanged=($state.profile_before_sha256 -eq $state.profile_after_sha256)} | ConvertTo-Json -Compress
