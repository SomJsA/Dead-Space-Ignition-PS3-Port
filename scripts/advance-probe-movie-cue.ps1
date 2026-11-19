param(
    [Parameter(Mandatory=$true)][string]$Manifest,
    [Parameter(Mandatory=$true)][string]$CueId,
    [string]$CueFile='',
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
    [string]$SessionFile='',
    [long]$TargetSourceFrame=-1,
    [ValidateRange(10,180)][int]$TimeoutSeconds=100,
    [switch]$StopAfterCapture
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$session=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $session.pid -ErrorAction SilentlyContinue
if($session.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $session.executable){throw 'Only a live isolated Probe can advance a movie'}
$Manifest=[IO.Path]::GetFullPath($Manifest)
$build=Get-Content -LiteralPath $Manifest -Raw | ConvertFrom-Json
$cue=@($build.cues | Where-Object id -CEQ $CueId)
if($cue.Count -ne 1){throw 'Stable cue ID missing or duplicated'}
$cue=$cue[0]
if($TargetSourceFrame -lt -1 -or ($TargetSourceFrame -ge 0 -and ($TargetSourceFrame -lt $cue.first -or $TargetSourceFrame -ge $cue.end))){throw 'Explicit target must be a source frame inside the selected cue'}
$binary=if($CueFile){[IO.Path]::GetFullPath($CueFile)}else{Join-Path (Split-Path -Parent $Manifest) 'movie-cues.bin'}
if($session.movie_cues_sha256 -ne $build.binary_sha256 -or
   [IO.Path]::GetFullPath($session.flags.DSIGN_MOVIE_CUE_FILE) -ne $binary -or
   (Get-FileHash -LiteralPath $binary -Algorithm SHA256).Hash.ToLowerInvariant() -ne $build.binary_sha256){throw 'Probe did not launch with this exact production cue binary'}
$directory=Join-Path (Join-Path $root 'artifacts') $Name
if(Test-Path -LiteralPath $directory){throw 'Existing cue observations are preserved'}
New-Item -ItemType Directory -Path $directory | Out-Null
$watch=[Diagnostics.Stopwatch]::StartNew()
$step=0
$samples=[Collections.Generic.List[object]]::new()
$playerAppeared=$false
function Observe-Movie {
    if($owned.HasExited){throw 'Owned Probe exited'}
    if(Get-Process DSIgnitionPlay -ErrorAction SilentlyContinue){$script:playerAppeared=$true;throw 'Player game appeared; stop the owned trial'}
    $path=Join-Path $directory ('clock-{0:D3}.json' -f $script:step)
    $script:step++
    & (Join-Path $PSScriptRoot 'inspect-probe-movie-clock.ps1') -SessionFile $SessionFile -MemoryTrigger $session.flags.DSIGN_MEM_TRIGGER -Output $path -Samples 1 | Out-Null
    $sample=(Get-Content -LiteralPath $path -Raw | ConvertFrom-Json).records[0]
    if($sample.active -ne 1 -or -not $sample.header_words){throw 'Expected native movie is no longer active'}
    $words=$sample.header_words
    $actual=@($words[0],$words[1],$words[2],$words[5],$words[6],$words[10])
    if(($actual -join ',') -ne ($cue.header_signature -join ',')){throw 'Native decoder identifies a different movie; no further input sent'}
    $row=[ordered]@{elapsed=[Math]::Round($watch.Elapsed.TotalSeconds,4);frame=$words[3];previous=$words[4];source_frame=[int64]$words[4]-1;paused=$sample.paused_raw;speed=$sample.speed;evidence=$path}
    $samples.Add($row)
    return $row
}
$result=$null
try {
    $sample=Observe-Movie
    if($sample.paused -eq 1){
        & (Join-Path $PSScriptRoot 'send-probe-input.ps1') -SessionFile $SessionFile -Mask 0x0008 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null
    }
    $rate=[double]$cue.header_signature[3]/[double]$cue.header_signature[4]
    $target=if($TargetSourceFrame -ge 0){$TargetSourceFrame}else{[int64]$cue.first+[Math]::Max(1,[int64][Math]::Floor(($cue.end-$cue.first)/3))}
    while($true){
        $sample=Observe-Movie
        if($sample.source_frame -ge $cue.end){throw 'Cue window passed; a new isolated replay is required'}
        if($sample.source_frame -ge $target){break}
        if($watch.Elapsed.TotalSeconds -ge $TimeoutSeconds){throw 'Native movie advance deadline expired'}
        $remaining=$target-$sample.source_frame
        $speed=if($remaining -le $rate*3){1}else{2}
        Write-NativePadReport $session.speed "$speed"
        $delay=[Math]::Min(400,[Math]::Max(20,[int]($remaining/$rate/$speed*1000)))
        Start-Sleep -Milliseconds $delay
    }
    Write-NativePadReport $session.speed '1'
    & (Join-Path $PSScriptRoot 'send-probe-input.ps1') -SessionFile $SessionFile -Mask 0x0008 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null
    $first=Observe-Movie
    Start-Sleep -Milliseconds 300
    $last=Observe-Movie
    if($first.paused -ne 1 -or $last.paused -ne 1 -or $first.previous -ne $last.previous -or $first.source_frame -lt $cue.first -or $first.source_frame -ge $cue.end){throw 'Native decoder did not freeze inside the target cue'}
    $capture=& (Join-Path $PSScriptRoot 'capture-local-probe.ps1') -SessionFile $SessionFile -Name ($Name+'-native') | ConvertFrom-Json
    $result=[ordered]@{kind='isolated native production-cue observation';session=$session;cue_id=$CueId;actual_movie=$cue.movie;cue_binary_sha256=$build.binary_sha256;target_source_frame=$target;first_source_frame=$cue.first;end_source_frame_exclusive=$cue.end;frozen_source_frame=$last.source_frame;logic_speed_at_capture=1;expected_translation=$cue.translation;timing_approved=$false;manual_visual_acceptance=$false;capture=$capture;samples=$samples.ToArray()}
    $result | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $directory 'report.json') -Encoding utf8
}finally {
    Write-NativePadReport $session.speed '1'
    if($StopAfterCapture -or $playerAppeared){
        $owned.Refresh()
        if(-not $owned.HasExited -and $owned.Path -eq $session.executable){Stop-Process -Id $owned.Id -Force;$owned.WaitForExit(5000) | Out-Null}
        $session.stage='Bounded native movie cue trial completed; own probe stopped'
        Write-ProbeSessionJson $SessionFile $session
        Write-ProbeSessionJson (Join-Path (Join-Path $root 'artifacts') ('probe-session-'+$session.stamp+'.json')) $session
    }
}
if($result){[ordered]@{report=(Join-Path $directory 'report.json');cue_id=$CueId;source_frame=$result.frozen_source_frame;capture=$result.capture.path} | ConvertTo-Json -Compress}
