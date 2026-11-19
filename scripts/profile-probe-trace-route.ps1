# Reproduce a later native race interval by course position and align three
# thread samplers with its native final-frame measurement. Profiling can affect
# timing; this is diagnostic evidence, not a foreground performance acceptance.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
    [ValidateRange(50,400)][double]$TargetCourse=160,
    [ValidateRange(5,40)][int]$Seconds=20,
    [ValidateRange(20,180)][int]$PrefixTimeoutSeconds=120,
    [ValidateSet('None','Boost','FirewallThenBoost')][string]$ItemSequence='None',
    [switch]$ResumePaused,
    [switch]$StopAfter,
    [switch]$StressInput,
    [switch]$SkipThreadSamples,
    [switch]$CpuTimeline,
    [switch]$StackSamples,
    [string]$TitleClockObservationDirectory=''
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
. (Join-Path $PSScriptRoot 'probe-stress-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
$session=Get-Content (Join-Path $root 'artifacts/probe-current.json') -Raw | ConvertFrom-Json
$sessionFile=Join-Path $root ('artifacts/probe-session-'+$session.stamp+'.json')
$owned=Get-Process -Id $session.pid -ErrorAction SilentlyContinue
if($session.kind -ne 'hidden-native-probe' -or $session.profile -notmatch '^tr-' -or -not $owned -or $owned.Path -ne $session.executable -or $owned.ProcessName -ne 'DSIgnitionProbe'){throw 'A live owned TR Probe is required'}
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing profile evidence is preserved'}
$null=New-Item -ItemType Directory -Path $folder
$initial=$null;$nativeRoot=[uint32]0;$world=[uint32]0;$trace=[uint32]0
$state=[ordered]@{kind='native TR course-bounded timed profiling';session=$session;initial=$null;target_course=$TargetCourse;item_sequence=$ItemSequence;prefix=@();samplers=@();outcome='running';foreground_verified=$false;guest_memory_writes=$false}
$samplers=@();$readIndex=0;$stress=$null;$cpuMonitor=$null
function Guard {
    if($owned.HasExited){throw 'Owned Probe exited'}
    if(Get-Process DSIgnitionPlay,DSIgnitionRecomp -ErrorAction SilentlyContinue){throw 'Player game appeared; stop profiling'}
    if((Get-Content -LiteralPath $session.speed -Raw).Trim() -ne '1'){throw 'Profiling requires 1x guest logic'}
    $current=Get-Content (Join-Path $root 'artifacts/probe-current.json') -Raw | ConvertFrom-Json
    if($current.pid -ne $session.pid -or $current.stamp -ne $session.stamp){throw 'Probe ownership changed'}
}
function BE32([byte[]]$Data,[int]$At){[uint32](([uint64]$Data[$At] -shl 24) -bor ([uint64]$Data[$At+1] -shl 16) -bor ([uint64]$Data[$At+2] -shl 8) -bor $Data[$At+3])}
function Float([byte[]]$Data,[int]$At){[BitConverter]::ToSingle([byte[]]@($Data[$At+3],$Data[$At+2],$Data[$At+1],$Data[$At]),0)}
function Read-Memory([uint32]$Address,[int]$Bytes){
    Guard;$script:readIndex++
    $out=Join-Path $folder ('prefix-read-{0:D3}.bin' -f $script:readIndex)
    & (Join-Path $PSScriptRoot 'read-probe-memory.ps1') -SessionFile $sessionFile -Address ('{0:X8}' -f $Address) -Bytes $Bytes -Output $out | Out-Null
    return ,([IO.File]::ReadAllBytes($out))
}
function Press([string]$Mask){Guard;& (Join-Path $PSScriptRoot 'send-probe-input.ps1') -SessionFile $sessionFile -Mask $Mask -Reports 4 -HoldMilliseconds 200 -Release | Out-Null}
function Read-Course {
    $p=Read-Memory $trace 0x500
    if((BE32 $p 0) -ne 0x2729b8 -or (BE32 $p 0x434) -ne $world){throw 'Native primary trace changed'}
    return [pscustomobject]@{course=Float $p 0x424;phase4e0=BE32 $p 0x4e0}
}
function Verify-Paused {
    $a=Read-Course
    Start-Sleep -Milliseconds 400
    $b=Read-Course
    if($a.phase4e0 -ne 0 -or $b.phase4e0 -ne 0 -or [Math]::Abs($b.course-$a.course) -gt 0.001){throw 'Native running trace did not remain stationary after pause'}
    return @{before=$a;after=$b;stationary_seconds_at_least=0.4}
}
try {
    $initial=& (Join-Path $PSScriptRoot 'inspect-probe-trace-route.ps1') -Name ($Name+'-initial') -SessionFile $sessionFile -PrimaryOnly | ConvertFrom-Json
    $state.initial=$initial
    $nativeRoot=[Convert]::ToUInt32($initial.native_root.Substring(2),16)
    $world=[Convert]::ToUInt32($initial.world.Substring(2),16)
    $trace=[Convert]::ToUInt32($initial.traces[0].address.Substring(2),16)
    if($ItemSequence -ne 'None' -and $Seconds -gt 20){throw 'Item trials require at most 20 measured seconds within the sampler window'}
    if($initial.traces[0].course -ge $TargetCourse -or $initial.traces[0].state4e0 -notin @(0,1)){throw 'Race already passed prefix target or left intro/running phase; use a fresh restore'}
    $cpuBefore=@{};foreach($t in $owned.Threads){try{$cpuBefore[$t.Id]=$t.TotalProcessorTime.TotalMilliseconds}catch{}}
    if($ResumePaused){Press '0x4000'}
    $prefixClock=[Diagnostics.Stopwatch]::StartNew()
    while($true){
        if($prefixClock.Elapsed.TotalSeconds -gt $PrefixTimeoutSeconds){throw 'Native course prefix did not reach target'}
        $header=Read-Memory $nativeRoot 0x480
        if((BE32 $header 0) -ne 0x2726f8 -or (BE32 $header 0x440) -ne $world){throw 'Native world changed during prefix'}
        $p=Read-Memory $trace 0x500
        if((BE32 $p 0) -ne 0x2729b8 -or (BE32 $p 0x434) -ne $world){throw 'Native primary trace changed during prefix'}
        $course=Float $p 0x424
        # The original intro approaches the start line from negative course
        # coordinates. Reject implausible memory, not the valid approach.
        if([double]::IsNaN($course) -or $course -gt 10000 -or $course -lt -1000){throw 'Invalid native course position'}
        $state.prefix+=@{elapsed_seconds=[Math]::Round($prefixClock.Elapsed.TotalSeconds,3);course=$course}
        $phase=BE32 $p 0x4e0
        if($phase -notin @(0,1)){throw 'Native trace left intro/running phase during prefix'}
        if($course -ge $TargetCourse){
            if($phase -ne 0 -or $course -gt $TargetCourse+20){throw 'Native target was not reached in the expected running interval'}
            break
        }
        Start-Sleep -Milliseconds 400
    }
    Press '0x0008'
    $state['pause_verified_before_sampling']=Verify-Paused
    if($TitleClockObservationDirectory){$state['title_clock_before']=& (Join-Path $PSScriptRoot 'observe-title-clock.ps1') -SessionFile $sessionFile -OutputDirectory (Join-Path $TitleClockObservationDirectory 'before')|ConvertFrom-Json}
    $owned.Refresh()
    $hot=@(foreach($t in $owned.Threads){try{if($cpuBefore.ContainsKey($t.Id)){[pscustomobject]@{tid=$t.Id;cpu_ms=$t.TotalProcessorTime.TotalMilliseconds-$cpuBefore[$t.Id]}}}catch{}}) | Sort-Object cpu_ms -Descending | Select-Object -First 3
    $state['prefix_cpu_threads']=$hot
    if(-not $SkipThreadSamples){
        $nativeFrame=Select-String -LiteralPath $session.stderr -Pattern '^\[FRAME_GAP\].* tid=([0-9]+) window_tid=' | Select-Object -Last 1
        if($nativeFrame){
            $renderTid=[int]$nativeFrame.Matches[0].Groups[1].Value
            if($renderTid -notin @($hot | ForEach-Object tid) -and $renderTid -in @($owned.Threads | ForEach-Object Id)){$hot+=@([pscustomobject]@{tid=$renderTid;cpu_ms=0;role='native-present-thread'})}
        }
    }
    $state['before_measurement']=& (Join-Path $PSScriptRoot 'inspect-probe-trace-route.ps1') -Name ($Name+'-before') -SessionFile $sessionFile -PrimaryOnly | ConvertFrom-Json
    $shell=(Get-Process -Id $PID).Path
    if($CpuTimeline){
        $label=$Name+'-all-cpu'
        $startArgs=@('-NoProfile','-File',('"'+(Join-Path $PSScriptRoot 'sample-probe-cpu.ps1')+'"'),'-SessionFile',('"'+$sessionFile+'"'),'-Name',$label,'-Seconds',"$($Seconds+15)")
        $helper=Start-Process -FilePath $shell -ArgumentList $startArgs -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $folder ($label+'.stdout.log')) -RedirectStandardError (Join-Path $folder ($label+'.stderr.log'))
        $cpuMonitor=@{process=$helper;ready=(Join-Path $root ('artifacts/'+$label+'.ready.json'));report=(Join-Path $root ('artifacts/'+$label+'.json'))}
        $cpuReady=[Diagnostics.Stopwatch]::StartNew()
        while(-not(Test-Path -LiteralPath $cpuMonitor.ready)){
            Guard
            if($helper.HasExited -or $cpuReady.Elapsed.TotalSeconds -gt 15){throw 'CPU-only sampler did not become ready'}
            Start-Sleep -Milliseconds 50
        }
        $r=Get-Content -LiteralPath $cpuMonitor.ready -Raw | ConvertFrom-Json
        if($r.pid -ne $owned.Id -or $r.mode -ne 'cpu-only-no-suspend'){throw 'CPU-only sampler readiness differs'}
    }
    foreach($thread in @($hot | Where-Object {-not $SkipThreadSamples})){
        $label=$Name+'-thread-'+$thread.tid
        $samplerScript=if($StackSamples){'sample-probe-stack.ps1'}else{'sample-probe-thread.ps1'}
        $args=@('-NoProfile','-File',('"'+(Join-Path $PSScriptRoot $samplerScript)+'"'),'-SessionFile',('"'+$sessionFile+'"'),'-ThreadId',[string]$thread.tid,'-Name',$label,'-Seconds',"$($Seconds+15)")
        $helper=Start-Process -FilePath $shell -ArgumentList $args -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $folder ($label+'.stdout.log')) -RedirectStandardError (Join-Path $folder ($label+'.stderr.log'))
        $samplers+=@{process=$helper;label=$label;ready=(Join-Path $root ('artifacts/'+$label+'-rvas.txt.ready.json'))}
    }
    $readyClock=[Diagnostics.Stopwatch]::StartNew()
    while(@($samplers | Where-Object {-not(Test-Path -LiteralPath $_.ready)}).Count){
        Guard
        if($readyClock.Elapsed.TotalSeconds -gt 15){throw 'Thread samplers did not become ready'}
        foreach($sampler in $samplers){if($sampler.process.HasExited){throw 'A thread sampler exited before ready'}}
        Start-Sleep -Milliseconds 50
    }
    foreach($sampler in $samplers){
        $ready=Get-Content -LiteralPath $sampler.ready -Raw | ConvertFrom-Json
        if($ready.pid -ne $owned.Id){throw 'Sampler readiness belongs to another process'}
        $state.samplers+=@{pid=$sampler.process.Id;label=$sampler.label;ready=$ready}
    }
    Press '0x4000'
    $resumeA=Read-Course
    Start-Sleep -Milliseconds 250
    $resumeB=Read-Course
    if($resumeA.phase4e0 -ne 0 -or $resumeB.phase4e0 -ne 0 -or $resumeB.course-$resumeA.course -le 0.01){throw 'Native trace did not resume running motion'}
    $state['running_motion_verified_before_measurement']=@{before=$resumeA;after=$resumeB}
    if($ItemSequence -eq 'FirewallThenBoost'){Press '0x2000'}
    if($ItemSequence -ne 'None'){
        Press '0x8000'
        $state['after_item_input']=& (Join-Path $PSScriptRoot 'inspect-probe-trace-route.ps1') -Name ($Name+'-after-items') -SessionFile $sessionFile -PrimaryOnly | ConvertFrom-Json
        if($state.after_item_input.traces[0].state4e0 -ne 0){throw 'Trace left running phase during item input'}
    }
    if($StressInput){$stress=Start-ProbeStress 'TraceRoute' $Name $sessionFile ($Seconds+4)}
    $measureArgs=@{SessionFile=$sessionFile;Name=($Name+'-playing');Seconds=$Seconds}
    if(-not $StressInput){$measureArgs['PauseAfter']=$true}
    $state['measurement']=& (Join-Path $PSScriptRoot 'measure-probe-scene.ps1') @measureArgs | ConvertFrom-Json
    if($StressInput){$state['stress_input']=Wait-ProbeStress $stress;Press '0x0008'}
    $state['after_measurement']=& (Join-Path $PSScriptRoot 'inspect-probe-trace-route.ps1') -Name ($Name+'-after') -SessionFile $sessionFile -PrimaryOnly | ConvertFrom-Json
    if($state.after_measurement.traces[0].state4e0 -ne 0){throw 'Native trace left running phase during measured window; reject gameplay performance'}
    $state['pause_verified_after_measurement']=Verify-Paused
    if($TitleClockObservationDirectory){$state['title_clock_after']=& (Join-Path $PSScriptRoot 'observe-title-clock.ps1') -SessionFile $sessionFile -OutputDirectory (Join-Path $TitleClockObservationDirectory 'after')|ConvertFrom-Json}
    foreach($sampler in $samplers){
        if(-not $sampler.process.WaitForExit(10000)){throw 'Thread sampler exceeded its bounded duration'}
        if($sampler.process.ExitCode -ne 0){throw 'A thread sampler failed; inspect its stderr'}
    }
    if($cpuMonitor){
        if(-not $cpuMonitor.process.WaitForExit(15000) -or $cpuMonitor.process.ExitCode -ne 0){throw 'CPU-only sampler failed or exceeded its duration'}
        $state['cpu_timeline']=Get-Content -LiteralPath $cpuMonitor.report -Raw | ConvertFrom-Json
    }
    $state.outcome='Native course interval measured; all timed samplers completed'
    if($StressInput){$state.outcome='Native course interval measured; stress input and requested samplers completed'}
} catch {$state.outcome=$_.Exception.Message;throw}
finally {
    Stop-ProbeStress $stress
    if($cpuMonitor -and -not $cpuMonitor.process.HasExited){Stop-Process -Id $cpuMonitor.process.Id -Force;$null=$cpuMonitor.process.WaitForExit(5000)}
    Write-ProbeSessionJson (Join-Path $folder 'report.json') $state
    if($StopAfter -and -not $owned.HasExited){
        Stop-Process -Id $owned.Id -Force;$null=$owned.WaitForExit(5000)
        $session.stage='Course-bounded TR timed profiling ended; own probe stopped'
        Write-ProbeSessionJson $sessionFile $session
        Write-ProbeSessionJson (Join-Path $root 'artifacts/probe-current.json') $session
    }
    foreach($sampler in $samplers){if(-not $sampler.process.HasExited){$null=$sampler.process.WaitForExit(5000)}}
}
[ordered]@{report=(Join-Path $folder 'report.json');outcome=$state.outcome;samplers=$state.samplers.Count} | ConvertTo-Json -Compress
