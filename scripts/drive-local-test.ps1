param(
    [ValidateSet('Story','Gameplay')][string]$Stage='Gameplay',
    [ValidateSet('Normal','Interpret202')][string]$Mode='Normal',
    [string]$Hdd0Root='',
    [string]$Profile='local-test',
    [ValidateRange(20,600)][int]$TimeoutSeconds=180,
    [switch]$Manual,
    [switch]$DebugDevice,
    [switch]$PauseAtTarget,
    [ValidateRange(0,240)][int]$MaxFps=30,
    [switch]$CaptureAtTarget,
    [switch]$CaptureAllTargets,
    [switch]$CaptureIntermediateBatches
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
if($Profile -notmatch '^[a-zA-Z0-9_-]+$'){throw 'Profile must be a simple folder name'}
$stamp=Get-Date -Format 'yyyyMMdd-HHmmss'
$artifact=Join-Path $root 'artifacts'
$profileRoot=Join-Path $artifact "profiles\$Profile"
$exe=Join-Path $root 'port\ds-ignition\build\DSIgnitionRecomp.exe'
Get-Process DSIgnitionRecomp -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $exe} | Stop-Process -Force
$env:D3D12_DBG=if($DebugDevice){'1'}else{'0'};$env:PERF='1';$env:PAD_NO_KEYBOARD='0';$env:D3D12_VSYNC='1'
Remove-Item Env:PAD_AUTOPRESS,Env:PAD_SCRIPT,Env:PAD_STICK,Env:PAD_SWEEP,Env:SPURS_JOB_INTERPRET_IMAGE -ErrorAction SilentlyContinue
if($Mode -eq 'Interpret202'){$env:SPURS_JOB_INTERPRET_IMAGE='202'}
$env:SPURS_JOB_CAPTURE_IMAGE='202'
$env:SPURS_JOB_CAPTURE_FOLLOW='dc:400'
$env:SPURS_JOB_CAPTURE=Join-Path $artifact "geometry-job-$stamp.trigger"
$env:SPU_EVENT_CAPTURE=Join-Path $artifact "spu-event-$stamp"
Set-Content -LiteralPath $env:SPURS_JOB_CAPTURE -Value 'capture' -Encoding ascii
$env:RSX_METHOD_TRIGGER=Join-Path $artifact "methods-$stamp.trigger"
$env:DSIGN_MEM_TRIGGER=Join-Path $artifact "memory-$stamp.trigger"
$env:GCM_SUBCH_GATE=Join-Path $artifact "subchannels-$stamp.gate"
$env:RSX_CAP_TRIGGER=Join-Path $artifact "capture-$stamp.trigger"
$env:RSX_CAP_DIR=Join-Path $artifact "local-capture-$stamp"
if($CaptureIntermediateBatches){Remove-Item Env:RSX_CAP_PRESENT_ONLY -ErrorAction SilentlyContinue}
else{$env:RSX_CAP_PRESENT_ONLY='1'}
if($CaptureAllTargets){Remove-Item Env:RSX_CAP_BACKBUFFER_ONLY -ErrorAction SilentlyContinue}
else{$env:RSX_CAP_BACKBUFFER_ONLY='1'}
$pad=Join-Path $artifact "pad-$stamp.txt"
Set-Content -LiteralPath $pad -Value '' -NoNewline
$stdout=Join-Path $artifact "debug-local-$stamp.stdout.log"
$stderr=Join-Path $artifact "debug-local-$stamp.stderr.log"
$shell=(Get-Process -Id $PID).Path
$argv=@('-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+(Join-Path $PSScriptRoot 'run-port.ps1')+'"'),
 '-PersistentDisplay','-Speed','1','-MaxFps',"$MaxFps",'-PadFile',('"'+$pad+'"'),'-GameDataRoot',('"'+$profileRoot+'"'))
if($Hdd0Root){$argv+=@('-Hdd0Root',('"'+[IO.Path]::GetFullPath($Hdd0Root)+'"'))}
$runner=Start-Process -FilePath $shell -ArgumentList $argv -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru
$info=[ordered]@{launcher=$runner.Id;stamp=$stamp;capture=$env:RSX_CAP_DIR;capture_trigger=$env:RSX_CAP_TRIGGER;
 pad=$pad;method=$env:RSX_METHOD_TRIGGER;subchannel_gate=$env:GCM_SUBCH_GATE;job_capture=$env:SPURS_JOB_CAPTURE;
 profile=$profileRoot;memory=$env:DSIGN_MEM_TRIGGER;mode=$Mode;stage='Boot';stdout=$stdout;stderr=$stderr}
$current=Join-Path $artifact 'local-debug-current.json'
$info | ConvertTo-Json | Set-Content -LiteralPath $current
function Wait-PadAdmission {
 $wait=[Diagnostics.Stopwatch]::StartNew()
 while((Get-Item -LiteralPath $pad).Length){
  if($wait.Elapsed.TotalSeconds -gt 8){throw 'Native pad report was not admitted; stop automatic input'}
  Start-Sleep -Milliseconds 20
 }
}
function Press-Pad([string]$mask){
 Write-NativePadReport $pad "$mask 4"
 Wait-PadAdmission
 Start-Sleep -Milliseconds 550
 # Wait until the release is also admitted before another press can overwrite
 # it. Report counts are consumed by guest polls, not by wall-clock sleeps.
 Write-NativePadReport $pad '0 1 128 128 128 128'
 Wait-PadAdmission
 Start-Sleep -Milliseconds 100
}
$readers=@{}
function Read-NewLog([string]$path){
 if(-not(Test-Path -LiteralPath $path)){return ''}
 if(-not $readers.ContainsKey($path)){
  $stream=[IO.FileStream]::new($path,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
  $readers[$path]=[IO.StreamReader]::new($stream,[Text.Encoding]::UTF8,$true)
 }
 return $readers[$path].ReadToEnd()
}
$watch=[Diagnostics.Stopwatch]::StartNew();$lastStart=-10.0;$lastCross=-10.0;$lastComicSkip=-10.0;$lastTutorialSkip=-10.0
$observed=''
$seenComic=$false;$seenTutorial=$false;$seenLevel=$false
try {
while(-not $Manual -and $watch.Elapsed.TotalSeconds -lt $TimeoutSeconds){
 if($runner.HasExited){throw "Game launcher exited; inspect $stderr"}
 $observed+=(Read-NewLog $stderr)+(Read-NewLog $stdout)
 $seenComic=$seenComic -or ($observed -match 'comic[0-9]+_[0-9]+\.bik')
 $seenTutorial=$seenTutorial -or ($observed -match 'trmanual[0-9]+\.bik')
 $seenLevel=$seenLevel -or ($observed -match 'hack_[A-Za-z0-9_]+\.(hack|crack|tur)')
 # Classify all newly read bytes before retaining a short partial-line tail.
 if($observed.Length -gt 4096){$observed=$observed.Substring($observed.Length-4096)}
 if($Stage -eq 'Story' -and $seenComic){$info.stage='Story';break}
 if($seenLevel){
  $info.stage='Gameplay';break
 }
 if($seenTutorial){
  if($watch.Elapsed.TotalSeconds-$lastTutorialSkip -gt 4){Press-Pad '0x4000';Start-Sleep -Milliseconds 800;Press-Pad '0x4000';$lastTutorialSkip=$watch.Elapsed.TotalSeconds;Write-Output 'Requested native tutorial skip; waiting for level load'}
 }elseif($seenComic){
  if($Stage -eq 'Story'){$info.stage='Story';break}
  if($watch.Elapsed.TotalSeconds-$lastComicSkip -gt 4){Press-Pad '0x4000';Start-Sleep -Milliseconds 800;Press-Pad '0x4000';$lastComicSkip=$watch.Elapsed.TotalSeconds;Write-Output 'Requested native chapter skip; waiting for next scene'}
 }else{
  $now=$watch.Elapsed.TotalSeconds
  if($now -gt 5 -and $now-$lastStart -ge 4){Press-Pad '0x0008';$lastStart=$now}
  if($now-$lastCross -ge 1){Press-Pad '0x4000';$lastCross=$now}
 }
 Start-Sleep -Milliseconds 300
}
} finally {foreach($reader in $readers.Values){$reader.Dispose()}}
if($Manual){$info.stage='Manual'}
if($info.stage -eq 'Boot'){throw "Did not reach $Stage within $TimeoutSeconds seconds; game remains open for inspection"}
if($PauseAtTarget -and $info.stage -eq 'Gameplay'){Start-Sleep -Seconds 6;Press-Pad '0x0008'}
if($CaptureAtTarget){
 Start-Sleep -Seconds 2
 Set-Content -LiteralPath $info.capture_trigger -Value '1' -Encoding ascii
}
$info.elapsed_seconds=[math]::Round($watch.Elapsed.TotalSeconds,2)
$info | ConvertTo-Json | Set-Content -LiteralPath $current
if($Manual){Write-Output "Opened manual session; no internal inputs sent; profile: $profileRoot"}
else{Write-Output "Reached $($info.stage) file load in $($info.elapsed_seconds)s; visual/playability verification remains separate; profile: $profileRoot"}
# Preserve native save data as a reproducible, isolated checkpoint when present.
if(Test-Path -LiteralPath $profileRoot){
 $files=@(Get-ChildItem -LiteralPath $profileRoot -Recurse -File)
 if($files.Count){
  $python=Join-Path $root '.venv\Scripts\python.exe'
  if(-not(Test-Path -LiteralPath $python)){$python=(Get-Command python -ErrorAction Stop).Source}
  $saved=& $python (Join-Path $PSScriptRoot 'save-checkpoint.py') save --profile $Profile --label $info.stage
  if($LASTEXITCODE -ne 0){throw 'Native save checkpoint failed'}
  $checkpoint=$saved|ConvertFrom-Json
  $info.checkpoint=$checkpoint.checkpoint
  $info|ConvertTo-Json|Set-Content -LiteralPath $current
  Write-Output "Native save checkpoint: $($checkpoint.checkpoint) ($($checkpoint.files) verified files)"
 }
}
# Observe native writes for this session without sending inputs. The watcher
# retires itself when another launcher stamp becomes current.
$watchScript=Join-Path $PSScriptRoot 'watch-native-saves.py'
if(Test-Path -LiteralPath $watchScript){
 if(-not $python){$python=(Get-Command python -ErrorAction Stop).Source}
 $watchLog=Join-Path $artifact "native-saves-$stamp.jsonl"
 $watchArgs=@('-u',('"'+$watchScript+'"'),'--profile',$Profile,'--session-stamp',$stamp,'--seconds','1800')
 $watcher=Start-Process -FilePath $python -ArgumentList $watchArgs -WindowStyle Hidden -PassThru `
  -RedirectStandardOutput $watchLog -RedirectStandardError (Join-Path $artifact "native-saves-$stamp.stderr.log")
 $info.save_watcher=$watcher.Id;$info.save_watch_log=$watchLog
 $info|ConvertTo-Json|Set-Content -LiteralPath $current
 Write-Output "Native autosave watcher: $watchLog"
}
