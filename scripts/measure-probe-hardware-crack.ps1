# Measure a verified unfinished reflector layout. The original auto-reflector
# angles must freeze on pause and advance after resume. No guest writes.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
    [Parameter(Mandatory=$true)][string]$PlacementPlan,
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
$session=Get-Content (Join-Path $root 'artifacts/probe-current.json') -Raw | ConvertFrom-Json
$sessionFile=Join-Path $root ('artifacts/probe-session-'+$session.stamp+'.json')
$owned=Get-Process -Id $session.pid -ErrorAction SilentlyContinue
if($session.kind -ne 'hidden-native-probe' -or $session.profile -notmatch '^hc-' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $session.executable){throw 'An owned isolated HC Probe is required'}
$plan=Get-Content -LiteralPath $PlacementPlan -Raw | ConvertFrom-Json
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing HC measurement is preserved'}
$null=New-Item -ItemType Directory -Path $folder
$profile=Join-Path $root ('artifacts/profiles/'+$session.profile+'/dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA/PROFILE.DAT')
$state=[ordered]@{kind='native HC fixed-layout paired pause and motion measurement';session=$session;plan=$plan;profile_before_sha256=(Get-FileHash -LiteralPath $profile).Hash.ToLowerInvariant();outcome='running';guest_memory_writes=$false;foreground_verified=$false}
$stress=$null
$profiling=$null
function Guard {
    if($owned.HasExited){throw 'Owned HC Probe exited'}
    if(Get-Process DSIgnitionPlay,DSIgnitionRecomp -ErrorAction SilentlyContinue){throw 'Player game appeared; stop own HC measurement'}
    $current=Get-Content (Join-Path $root 'artifacts/probe-current.json') -Raw | ConvertFrom-Json
    if($current.pid -ne $session.pid -or $current.stamp -ne $session.stamp){throw 'HC Probe ownership changed'}
    if((Get-Content -LiteralPath $session.speed -Raw).Trim() -ne '1'){throw 'HC measurement requires 1x guest logic'}
}
function Press([string]$Mask){Guard;& (Join-Path $PSScriptRoot 'send-probe-input.ps1') -SessionFile $sessionFile -Mask $Mask -Reports 4 -HoldMilliseconds 200 -Release | Out-Null}
function Observe([string]$Suffix,[bool]$CheckLayout){
    Guard
    $args=@{Name=($Name+'-'+$Suffix);SessionFile=$sessionFile}
    if($CheckLayout){$args['PlacementPlan']=$PlacementPlan}
    $sample=& (Join-Path $PSScriptRoot 'inspect-probe-hardware-crack.ps1') @args | ConvertFrom-Json
    if($sample.level -ne $plan.level -or $sample.source_sha256 -ne $plan.source_sha256 -or @($sample.parts | Where-Object {$_.type -eq 10}).Count -ne 4){throw 'Expected authored auto-reflector board differs'}
    if($CheckLayout -and $sample.planned_reflectors.Count -ne $plan.reflectors.Count){throw 'Native reflector layout was not verified'}
    return $sample
}
function Compare-Angles($A,$B,[bool]$MustMove){
    if($A.native_root -ne $B.native_root -or $A.occupied_native_cells -ne $B.occupied_native_cells){throw 'Native HC board changed'}
    $deltas=@(foreach($part in @($A.parts | Where-Object {$_.type -eq 10})){
        $next=@($B.parts | Where-Object {$_.type -eq 10 -and $_.x -eq $part.x -and $_.y -eq $part.y})
        if($next.Count -ne 1 -or $next[0].address -ne $part.address){throw 'Native auto-reflector identity changed'}
        $delta=[double]$next[0].current_angle-[double]$part.current_angle
        if($MustMove -and [Math]::Abs($delta) -le .01){throw 'Native auto-reflector did not advance in running game'}
        if(-not $MustMove -and [Math]::Abs($delta) -gt .000001){throw 'Native auto-reflector did not remain paused'}
        @{x=$part.x;y=$part.y;delta_radians=$delta}
    })
    return ,$deltas
}
try {
    Press '0x0008'
    $state['paused_a']=Observe 'paused-a' $true
    $state['paused_b']=Observe 'paused-b' $false
    $state['paused_before_deltas']=Compare-Angles $state.paused_a $state.paused_b $false
    if($TitleClockObservationDirectory){
        $state['title_clock_before']=& (Join-Path $PSScriptRoot 'observe-title-clock.ps1') -SessionFile $sessionFile -OutputDirectory (Join-Path $TitleClockObservationDirectory 'before')|ConvertFrom-Json
    }
    if($CpuTimeline -or $StackSamples){
        $owned.Refresh()
        $hot=@(foreach($t in $owned.Threads){try{[pscustomobject]@{tid=$t.Id;cpu_total_ms=$t.TotalProcessorTime.TotalMilliseconds}}catch{}}) | Sort-Object cpu_total_ms -Descending | Select-Object -First 4
        $state['prefix_cumulative_cpu_threads']=$hot
        $profiling=Start-ProbeProfiling $Name $sessionFile $folder ($Seconds+25) $hot $CpuTimeline.IsPresent $StackSamples.IsPresent
        $state['profiling_threads']=$profiling.threads
    }
    Press '0x4000'
    $state['playing_a']=Observe 'playing-a' $true
    $state['playing_b']=Observe 'playing-b' $false
    $state['running_deltas']=Compare-Angles $state.playing_a $state.playing_b $true
    if($StressInput){$stress=Start-ProbeStress 'HardwareCrack' $Name $sessionFile ($Seconds+4) $PlacementPlan}
    $measureArgs=@{Name=($Name+'-playing');SessionFile=$sessionFile;Seconds=$Seconds}
    if(-not $StressInput){$measureArgs['PauseAfter']=$true}
    $state['measurement']=& (Join-Path $PSScriptRoot 'measure-probe-scene.ps1') @measureArgs | ConvertFrom-Json
    if($StressInput){$state['stress_input']=Wait-ProbeStress $stress;Press '0x0008'}
    $state['paused_after_a']=Observe 'paused-after-a' $true
    $state['paused_after_b']=Observe 'paused-after-b' $false
    $state['paused_after_deltas']=Compare-Angles $state.paused_after_a $state.paused_after_b $false
    if($TitleClockObservationDirectory){
        $state['title_clock_after']=& (Join-Path $PSScriptRoot 'observe-title-clock.ps1') -SessionFile $sessionFile -OutputDirectory (Join-Path $TitleClockObservationDirectory 'after')|ConvertFrom-Json
    }
    if($profiling){$results=Wait-ProbeProfiling $profiling;foreach($key in $results.Keys){$state[$key]=$results[$key]}}
    $state.outcome='Planned native layout, running rotation and paused states verified around measured window'
} catch {$state.outcome=$_.Exception.Message;throw}
finally {
    try {
        Stop-ProbeStress $stress
        Stop-ProbeProfiling $profiling
        $state['profile_after_sha256']=(Get-FileHash -LiteralPath $profile).Hash.ToLowerInvariant()
        Write-ProbeSessionJson (Join-Path $folder 'report.json') $state
    }finally {
        if($StopAfter -and -not $owned.HasExited){
            Stop-Process -Id $owned.Id -Force;$null=$owned.WaitForExit(5000)
            $session.stage='Native HC fixed-layout measurement ended; own probe stopped'
            Write-ProbeSessionJson $sessionFile $session
            Write-ProbeSessionJson (Join-Path $root 'artifacts/probe-current.json') $session
        }
    }
}
[ordered]@{report=(Join-Path $folder 'report.json');outcome=$state.outcome;profile_unchanged=($state.profile_before_sha256 -eq $state.profile_after_sha256)} | ConvertTo-Json -Compress
