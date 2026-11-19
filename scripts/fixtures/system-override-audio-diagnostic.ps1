# Run the native hostage SO2B1 audio reproduction from an immutable private save.
# Only the game's own PCM is captured; the hidden device output remains muted.
param(
 [Parameter(Mandatory=$true)][ValidatePattern('^so-audio-[A-Za-z0-9_-]+$')][string]$Profile,
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
 [Parameter(Mandatory=$true)][string]$Executable,
 [ValidateSet(0,1)][int]$PeakLimiter=0,
 [ValidateSet(30,60)][int]$MaxFps=30,
 [ValidateSet(0,1)][int]$SourceMarks=0,
 [ValidateSet(0,2)][int]$DynamicKernel=0,
 [switch]$CaptureDenseKernel,
 [ValidateSet(0,1)][int]$MixStats=1,
 [ValidateSet(0,1)][int]$PeakDiagnostics=1
)
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location -LiteralPath $root
$ErrorActionPreference='Stop'
$env:PYTHONIOENCODING='utf-8'
. ./scripts/native-pad-io.ps1
. ./scripts/probe-stress-io.ps1
$report='artifacts/'+$name+'.json';$wave=Join-Path (Get-Location) ('artifacts/'+$name+'.f32le')
if((Test-Path $report) -or (Test-Path $wave)){throw 'Existing audio diagnostic preserved'}
& ./.venv/Scripts/python.exe scripts/save-checkpoint.py restore --profile $profile --checkpoint artifacts/save-checkpoints/manual-prebranch-20261103-202612-autosave-20261103-202717-381136.zip
if($LASTEXITCODE){throw 'Hostage audio reproduction restore failed'}
$exe=[IO.Path]::GetFullPath($Executable)
if(-not (Test-Path -LiteralPath $exe -PathType Leaf)){throw 'Frozen diagnostic executable missing'}
$savedAudio=@{}
foreach($key in @('AUDIO_RATE','AUDIO_PEAK','AUDIO_WAV','AUDIO_MIX_STATS','AUDIO_PEAK_LIMITER','AUDIO_SOURCE_MARKS','SPU_FLOAT_RZ','DSIGN_DYNAMIC_KERNEL','DSIGN_DYNAMIC_KERNEL_CONTROL','DSIGN_GEOMETRY_CAPTURE','DSIGN_GEOMETRY_CAPTURE_PC')){$savedAudio[$key]=[Environment]::GetEnvironmentVariable($key,'Process')}
$env:DSIGN_GEOMETRY_LEAF='180';$env:DSIGN_DYNAMIC_KERNEL=[string]$DynamicKernel;$env:D3D12_MASK_INPUTS='0';$env:D3D12_VERTEX_SIMD='0';$env:D3D12_FP_ENV_CACHE='1'
$env:SPU_LOOKUP_ADDRESS_FILTER='1';$env:SPU_INTERP_ADDRESS_INLINE='0';$env:SPU_INTERP_DECODE_CACHE='1';$env:SPU_DISPATCH_CACHE='1'
$env:PAD_FILE_ASYNC='1';$env:RSX_CAP_ASYNC='1';$env:DSIGN_MEM_ASYNC='1';$env:DSIGN_MEM_TRIGGER=Join-Path (Get-Location) ('artifacts/'+$name+'.trigger')
$env:AUDIO_PEAK_LIMITER=[string]$PeakLimiter;$env:AUDIO_MIX_STATS=[string]$MixStats;$env:SPU_FLOAT_RZ='0';$env:AUDIO_RATE='1'
if($PeakDiagnostics){$env:AUDIO_PEAK='1'}else{Remove-Item Env:AUDIO_PEAK -ErrorAction SilentlyContinue}
$env:AUDIO_WAV=$wave
$state=[ordered]@{kind='Game-only PCM and native dense-spawn audio diagnostic';profile=$profile;source_profile_sha256='0c155cdff383c6d989b06f05cb41eb2fc9d2f6691679c4c51c0616613189337f';audio_rate=1;audio_peak=1;audio_mix_stats=1;audio_peak_limiter=$PeakLimiter;float_rz_mode=0;audio_wav=$wave;format='Post-hardclip f32le stereo48000Hz, captured before device mute';device_muted=$true;guest_memory_writes=$false;phases=@();outcome='starting';fixed=$false}
$s=$null;$owned=$null;$watcher=$null;$stress=$null
function Length([string]$p){if(Test-Path -LiteralPath $p){return (Get-Item -LiteralPath $p).Length};return 0}
function CpuSnapshot {
 $owned.Refresh();$snapshot=@{}
 foreach($thread in $owned.Threads){try{$snapshot[[int]$thread.Id]=$thread.TotalProcessorTime.TotalMilliseconds}catch{}}
 return ,$snapshot
}
function FinishCpuWindow($window,$before){
 $after=CpuSnapshot;$seconds=($window.finished_ticks-$window.started_ticks)/[double][Diagnostics.Stopwatch]::Frequency
 $window.cpu_counter_only=$true
 $rows=@(foreach($tid in $after.Keys){
  $delta=$after[$tid]-$(if($before.ContainsKey($tid)){$before[$tid]}else{0})
  [pscustomobject]@{tid=$tid;name=[IgnitionProbeThreadNames]::Name([uint32]$tid,[uint32]$s.pid);cpu_ms=$delta;average_cores=($delta/1000/$seconds)}
 })
 $window.cpu_threads=@($rows|Sort-Object -Property cpu_ms -Descending)
}
try {
 if($SourceMarks -and -not $MixStats){throw 'Source markers require enabled mix diagnostics'}
 $state.audio_mix_stats=$MixStats;$state.audio_peak=$PeakDiagnostics
 if($CaptureDenseKernel){
  if($DynamicKernel){throw 'Dense reference capture requires initial dynamic mode zero'}
  $kernelPrefix=Join-Path $root ('artifacts/'+$name+'-dense-kernel')
  if(@(Get-ChildItem -Path ($kernelPrefix+'*') -ErrorAction SilentlyContinue).Count){throw 'Existing dense kernel capture is preserved'}
  $kernelControl=Join-Path $root ('artifacts/'+$name+'-kernel-control.txt')
  Write-NativePadReport $kernelControl '0'
  $env:DSIGN_DYNAMIC_KERNEL_CONTROL=$kernelControl
  $env:DSIGN_GEOMETRY_CAPTURE=$kernelPrefix;$env:DSIGN_GEOMETRY_CAPTURE_PC='0x36498'
  $state.dense_kernel_capture=$kernelPrefix
 }
 $env:AUDIO_SOURCE_MARKS=[string]$SourceMarks
 $state.source_marks=$SourceMarks
 $state.dynamic_kernel_mode=$DynamicKernel
 $state.guest_memory_writes=($SourceMarks -eq 1)
 if($SourceMarks){$state.marker_write_scope='Negative-zero front-right samples in normal cleared audio blocks only; numeric sample value remains zero'}
 $state.max_fps=$MaxFps
 & ./scripts/start-local-probe.ps1 -Hdd0Root artifacts/l10n-hdd0-full-mt-ui-v5 -Profile $profile -Stage Gameplay -BootSpeed 1 -MaxFps $MaxFps -Captures 1 -Executable $exe|Out-Null
 $s=Get-Content artifacts/probe-current.json -Raw|ConvertFrom-Json
 if($s.observed_gameplay_asset -ne 'hack_2b_1.tur'){throw 'Wrong audio reproduction battle'}
 $owned=Get-Process -Id $s.pid -ErrorAction Stop;$state.original_priority=[string]$owned.PriorityClass;$owned.PriorityClass='Normal';$state.diagnostic_priority=[string]$owned.PriorityClass;$sessionFile='artifacts/probe-session-'+$s.stamp+'.json'
 if(-not('IgnitionProbeThreadNames' -as [type])){Add-Type -Path ./scripts/fixtures/probe_thread_names.cs}
 $state.session=$s
 if(($DynamicKernel -or $CaptureDenseKernel) -and ($s.build_options.PORT_DYNAMIC_KERNEL_HOOK -notin @('True','ON','1'))){throw 'Dynamic kernel experiment hook is not present in this executable'}
 $watcher=Start-Process -FilePath (Join-Path (Get-Location) '.venv/Scripts/python.exe') -ArgumentList @('-u','scripts/watch-native-saves.py','--profile',$profile,'--session-stamp',$s.stamp,'--session-file',$sessionFile,'--pid',"$($s.pid)",'--seconds','600') -WindowStyle Hidden -PassThru -RedirectStandardOutput ('artifacts/'+$name+'-saves.jsonl') -RedirectStandardError ('artifacts/'+$name+'-saves.stderr.log')
 $s|Add-Member save_watcher $watcher.Id -Force;Write-ProbeSessionJson artifacts/probe-current.json $s;Write-ProbeSessionJson $sessionFile $s
 $ready=$false
 for($i=0;$i -lt 7;$i++){
  $initial=& ./scripts/inspect-probe-system-override.ps1 -Name ($name+'-admission-'+$i) -SessionFile $sessionFile|ConvertFrom-Json
  if($initial.root_phase478 -eq 6 -and $initial.world_state130 -eq 1){$ready=$true;break}
  & ./scripts/send-probe-input.ps1 -Mask 0x4000 -Reports 4 -HoldMilliseconds 550 -Release|Out-Null
 }
 if(-not $ready){throw 'Native SO tutorial not yet admitted'}
 $state.initial=$initial
 $quiet=[ordered]@{name='quiet30';wave_start=(Length $wave);stderr_start=(Length $s.stderr);started_ticks=[Diagnostics.Stopwatch]::GetTimestamp();complete=$false}
 $state.phases+=@($quiet)
 $cpuBefore=CpuSnapshot
 for($i=0;$i -lt 30;$i++){if($owned.HasExited){throw 'Own audio Probe exited'};Start-Sleep -Seconds 1}
 $quiet.wave_end=Length $wave;$quiet.stderr_end=Length $s.stderr;$quiet.finished_ticks=[Diagnostics.Stopwatch]::GetTimestamp();$quiet.complete=$true
 FinishCpuWindow $quiet $cpuBefore
 Write-ProbeSessionJson $report $state
 foreach($phase in @('dense1','dense2')){
  $stress=Start-ProbeStress 'SystemOverride' ($name+'-'+$phase) $sessionFile 30
  $window=[ordered]@{name=$phase;wave_start=(Length $wave);stderr_start=(Length $s.stderr);started_ticks=[Diagnostics.Stopwatch]::GetTimestamp();complete=$false}
  $state.phases+=@($window)
  $cpuBefore=CpuSnapshot
  if($CaptureDenseKernel -and $phase -eq 'dense1'){
   Start-Sleep -Seconds 10
   Write-NativePadReport ($kernelPrefix+'.trigger') 'capture'
   Write-NativePadReport $kernelControl '1'
  }
  if(-not $stress.process.WaitForExit(45000)){throw 'Audio dense input helper timed out'}
  if($CaptureDenseKernel -and $phase -eq 'dense1'){Write-NativePadReport $kernelControl '0'}
  $window.wave_end=Length $wave;$window.stderr_end=Length $s.stderr;$window.finished_ticks=[Diagnostics.Stopwatch]::GetTimestamp()
  FinishCpuWindow $window $cpuBefore
  if($stress.process.ExitCode){throw 'Dense input window failed; inspect partial native evidence'}
  $window.stress=Get-Content -LiteralPath $stress.report -Raw|ConvertFrom-Json
  $window.complete=$window.stress.outcome -eq 'completed';$stress=$null
  Write-ProbeSessionJson $report $state
 }
 $state.after=& ./scripts/inspect-probe-system-override.ps1 -Name ($name+'-after') -SessionFile $sessionFile|ConvertFrom-Json
 $state.dynamic_kernel_activation=@(Select-String -LiteralPath $s.stderr -Pattern '\[ignition\] dynamic kernel (control|dispatch|returned)'|ForEach-Object {$_.Line})
 if($DynamicKernel -and -not @($state.dynamic_kernel_activation|Where-Object {$_ -match 'dispatch mode=2'}).Count){throw 'Compiled dynamic kernel did not dispatch; reject the enabled comparison'}
 if($CaptureDenseKernel){foreach($suffix in @('.json','.ls.bin','.gpr.bin','.after.json','.after.ls.bin','.after.gpr.bin')){if(-not(Test-Path -LiteralPath ($kernelPrefix+$suffix))){throw 'Dense native reference capture is incomplete'}}}
 $state.outcome='Quiet and two native dense-spawn audio windows captured; analysis pending'
}catch {$state.outcome=$_.Exception.Message;throw}
finally {
 Stop-ProbeStress $stress
 if($owned -and -not $owned.HasExited){$owned.Kill();if(-not $owned.WaitForExit(5000)){throw 'Own audio Probe did not join'}}
 if($watcher -and -not $watcher.WaitForExit(7000)){throw 'Own audio save watcher did not join'}
 if($s){$s.stage='Native audio dense-spawn diagnostic ended; own Probe stopped';Write-ProbeSessionJson artifacts/probe-current.json $s;Write-ProbeSessionJson ('artifacts/probe-session-'+$s.stamp+'.json') $s}
 $state.owned_processes_joined=$true;$state.wave_final_bytes=Length $wave
 Write-ProbeSessionJson $report $state
 foreach($key in $savedAudio.Keys){Set-NativeProcessEnvironment $key $savedAudio[$key]}
 [ordered]@{outcome=$state.outcome;owned_processes_joined=$state.owned_processes_joined;wave_final_bytes=$state.wave_final_bytes}|ConvertTo-Json -Compress
}
