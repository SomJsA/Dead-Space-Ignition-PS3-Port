param(
    [Parameter(Mandatory=$true)][string]$Hdd0Root,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Profile,
    [ValidateSet('Story','Gameplay','Manual')][string]$Stage='Story',
    [ValidateRange(20,600)][int]$TimeoutSeconds=180,
    [ValidateRange(1,120)][int]$MaxFps=30,
    [ValidateRange(1,10)][int]$Captures=4,
    [ValidateRange(0,120)][int]$DelayBeforeCapture=0,
    [ValidateSet(1,2,4)][int]$BootSpeed=1,
    [switch]$DebugDevice,
    [switch]$AllowDirectGameplayResume,
    [switch]$PauseAtTarget,
    [switch]$StopAfterCapture,
    [string]$Executable='',
    [switch]$LegacyLogPipeline
)
$ErrorActionPreference='Stop'
if($BootSpeed -ne 1 -and $Stage -eq 'Manual'){throw 'Accelerated boot requires an observable Story/Gameplay reset boundary'}
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
$artifact=Join-Path $root 'artifacts'
$exe=Join-Path $root 'port/ds-ignition/build/DSIgnitionProbe.exe'
if($Executable){$exe=[IO.Path]::GetFullPath($Executable)}
if([IO.Path]::GetFileName($exe) -ne 'DSIgnitionProbe.exe' -or -not $exe.StartsWith((Join-Path $root 'port/ds-ignition/'),[StringComparison]::OrdinalIgnoreCase)){throw 'Only a project DSIgnitionProbe executable is allowed'}
if(-not(Test-Path -LiteralPath $exe)){throw 'Build DSIgnitionProbe with build-probe.ps1 first'}
$existing=@(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue)
if($existing.Count){throw 'A native probe is already live; inspect its process/session before starting another'}
$stamp=Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$profileRoot=Join-Path $artifact "profiles/$Profile"
$pad=Join-Path $artifact "probe-pad-$stamp.txt"
$stdout=Join-Path $artifact "probe-$stamp.stdout.log"
$stderr=Join-Path $artifact "probe-$stamp.stderr.log"
$launcherStdout=Join-Path $artifact "probe-$stamp.launcher.stdout.log"
$launcherStderr=Join-Path $artifact "probe-$stamp.launcher.stderr.log"
$processFile=Join-Path $artifact "probe-child-$stamp.json"
$capture=Join-Path $artifact "probe-capture-$stamp"
$trigger=Join-Path $artifact "probe-capture-$stamp.trigger"
$speed=Join-Path $artifact "probe-speed-$stamp.txt"
$metadata=Join-Path $artifact "probe-session-$stamp.json"
$environmentNames=@('PAD_NO_HOST','PAD_NO_KEYBOARD','D3D12_WINDOW_HIDDEN','PS3_MUTE','D3D12_DBG','PERF','D3D12_VSYNC','GCM_SEGMENT_BYTES','RSX_CAP_TRIGGER','RSX_CAP_DIR','RSX_CAP_PRESENT_ONLY','RSX_CAP_BACKBUFFER_ONLY','PAD_SCRIPT','PAD_AUTOPRESS','PAD_STICK','PAD_SWEEP','SPURS_JOB_INTERPRET_IMAGE','SPURS_JOB_INTERPRET_GATE')
$previousEnvironment=@{}
foreach($key in $environmentNames){$previousEnvironment[$key]=[Environment]::GetEnvironmentVariable($key,'Process')}
try {
$env:PAD_NO_HOST='1';$env:PAD_NO_KEYBOARD='1';$env:D3D12_WINDOW_HIDDEN='1';$env:PS3_MUTE='1'
$env:D3D12_DBG=if($DebugDevice){'1'}else{'0'};$env:PERF='1';$env:D3D12_VSYNC='0';$env:GCM_SEGMENT_BYTES='4194304'
$env:RSX_CAP_TRIGGER=$trigger;$env:RSX_CAP_DIR=$capture;$env:RSX_CAP_PRESENT_ONLY='1';$env:RSX_CAP_BACKBUFFER_ONLY='1'
Remove-Item Env:PAD_SCRIPT,Env:PAD_AUTOPRESS,Env:PAD_STICK,Env:PAD_SWEEP,Env:SPURS_JOB_INTERPRET_IMAGE,Env:SPURS_JOB_INTERPRET_GATE -ErrorAction SilentlyContinue
$rendererEnvironmentPresent=[ordered]@{}
$rendererText=[IO.File]::ReadAllText((Join-Path $root 'tools/ps3recomp/libs/video/rsx_d3d12_backend.c'))
foreach($key in @([regex]::Matches($rendererText,'getenv\s*\(\s*"([A-Z0-9_]+)"') | ForEach-Object {$_.Groups[1].Value} | Sort-Object -Unique)){
 if(Test-Path -LiteralPath ('Env:'+$key)){$rendererEnvironmentPresent[$key]=[Environment]::GetEnvironmentVariable($key,'Process')}
}
Set-Content -LiteralPath $pad -Value '' -NoNewline
$shell=(Get-Process -Id $PID).Path
$args=@('-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+(Join-Path $PSScriptRoot 'run-port.ps1')+'"'),
 '-Executable',('"'+$exe+'"'),'-PersistentDisplay','-PadFile',('"'+$pad+'"'),
 '-Hdd0Root',('"'+[IO.Path]::GetFullPath($Hdd0Root)+'"'),'-GameDataRoot',('"'+$profileRoot+'"'),
 '-Hdd1Root',('"'+(Join-Path $artifact "probe-hdd1-$stamp")+'"'),'-SpeedFile',('"'+$speed+'"'),'-Speed',"$BootSpeed",'-MaxFps',"$MaxFps")
if($LegacyLogPipeline){$launcherStdout=$stdout;$launcherStderr=$stderr}
else{$args+=@('-ProcessFile',('"'+$processFile+'"'),'-NativeStdoutFile',('"'+$stdout+'"'),'-NativeStderrFile',('"'+$stderr+'"'))}
$runner=Start-Process -FilePath $shell -ArgumentList $args -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput $launcherStdout -RedirectStandardError $launcherStderr -PassThru
}
finally {
    # Child received its environment at creation. Do not leave hidden/no-input
    # settings behind in an interactive shell that later starts the real game.
    foreach($key in $environmentNames){Set-NativeProcessEnvironment $key $previousEnvironment[$key]}
}
$runner.PriorityClass='BelowNormal'
$binaryHash=(Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
$pdb=[IO.Path]::ChangeExtension($exe,'.pdb')
$pdbHash=if(Test-Path -LiteralPath $pdb){(Get-FileHash -LiteralPath $pdb -Algorithm SHA256).Hash.ToLowerInvariant()}else{$null}
$flags=[ordered]@{}
foreach($key in @('D3D12_MASK_INPUTS','D3D12_MASK_INPUTS_CONTROL','D3D12_VERTEX_SIMD','D3D12_VERTEX_SIMD_CONTROL','D3D12_FP_ENV_CACHE','D3D12_FP_ENV_CACHE_CONTROL','D3D12_PACE_STATS','DSIGN_MEM_TRIGGER','DSIGN_GEOMETRY_EXTRA','DSIGN_GEOMETRY_LEAF','DSIGN_GEOMETRY_LEAF_CONTROL','DSIGN_GEOMETRY_CAPTURE','DSIGN_GEOMETRY_CAPTURE_PC','DSIGN_DYNAMIC_KERNEL','DSIGN_DYNAMIC_KERNEL_CONTROL','SPU_INTERP_DECODE_CACHE','SPU_INTERP_STATS','SPU_INTERP_STATS_IMAGE','SPU_INTERP_CAPTURE','SPU_INTERP_CAPTURE_OWNER','SPU_INTERP_CAPTURE_PCMIN','PS3_SAMPLE','PS3_SAMPLE_MAIN','PS3_SAMPLE_DRAIN')){$flags[$key]=[Environment]::GetEnvironmentVariable($key,'Process')}
$buildOptions=[ordered]@{}
$flags['D3D12_DBG']=if($DebugDevice){'1'}else{'0'}
$flags['D3D12_IQ']=$env:D3D12_IQ
$flags['D3D12_SHADER_PRELOAD']=$env:D3D12_SHADER_PRELOAD
$flags['GCM_FIFO_KICK']=$env:GCM_FIFO_KICK
$flags['VP_NOFREQ']=$env:VP_NOFREQ
$flags['VTX_TYPEDBG']=$env:VTX_TYPEDBG
$flags['D3D12_LOADING_FONT_FILE']=$env:D3D12_LOADING_FONT_FILE
$flags['PAD_FILE_ASYNC']=$env:PAD_FILE_ASYNC
$flags['RSX_CAP_ASYNC']=$env:RSX_CAP_ASYNC
$flags['DSIGN_MEM_ASYNC']=$env:DSIGN_MEM_ASYNC
$flags['D3D12_PRESENT_STATS']=$env:D3D12_PRESENT_STATS
$flags['D3D12_IGNITION_SCALE']=$env:D3D12_IGNITION_SCALE
$flags['SPU_LOOKUP_ADDRESS_FILTER']=$env:SPU_LOOKUP_ADDRESS_FILTER
$flags['SPU_INTERP_ADDRESS_INLINE']=$env:SPU_INTERP_ADDRESS_INLINE
$flags['SPU_FLOAT_RZ']=$env:SPU_FLOAT_RZ
$flags['RSX_FRAME_LINEAGE_PATH']=$env:RSX_FRAME_LINEAGE_PATH
$flags['RSX_FRAME_LINEAGE_RUN_ID']=$env:RSX_FRAME_LINEAGE_RUN_ID
$flags['SPURS_JOB_SNAPSHOT_POOL']=$env:SPURS_JOB_SNAPSHOT_POOL
$flags['D3D12_VERTEX_SIMD']=$env:D3D12_VERTEX_SIMD
$flags['SPU_INTERP_CAPTURE_IMAGE']=$env:SPU_INTERP_CAPTURE_IMAGE
foreach($key in @('RSX_VERTEX_PACKET_CAPTURE_DIR','RSX_VERTEX_PACKET_CAPTURE_LIMIT','VP_NOFREQ')){$flags[$key]=[Environment]::GetEnvironmentVariable($key,'Process')}
foreach($key in @('RSX_VERTEX_COMPUTE','RSX_VERTEX_COMPUTE_VALIDATE','RSX_VERTEX_COMPUTE_FORCE_FALLBACK','RSX_VERTEX_COMPUTE_FORCE_TAKEOVER')){$flags[$key]=[Environment]::GetEnvironmentVariable($key,'Process')}
$flags['RSX_VERTEX_COMPUTE_COPY_MODE']=$env:RSX_VERTEX_COMPUTE_COPY_MODE
$flags['RSX_VERTEX_COMPUTE_PREPARE_MODE']=$env:RSX_VERTEX_COMPUTE_PREPARE_MODE
foreach($key in @('SPU_MFC_LOOKUP_CACHE','SPU_DISPATCH_CACHE','SPU_DISPATCH_NEGATIVE_CACHE','D3D12_FRAME_GAP_MS','D3D12_GPU_TIMESTAMPS','D3D12_VERTEX_PLAN','D3D12_VERTEX_PLAN_CHECK','D3D12_DISK_CACHE','D3D12_IQ','DSIGN_MOVIE_CUE_FILE','DSIGN_MOVIE_CUE_ALLOW_DRAFT','DSIGN_MOVIE_CUE_ALLOW_SYNTHETIC')){$flags[$key]=[Environment]::GetEnvironmentVariable($key,'Process')}
$cache=Join-Path (Split-Path -Parent $exe) 'CMakeCache.txt'
if(Test-Path -LiteralPath $cache){foreach($line in Get-Content -LiteralPath $cache){if($line -match '^(PS3RECOMP_SPU_INTERP_ADDRESS_INLINE|PS3RECOMP_SPU_INTERP_STATS_DIAGNOSTIC|PS3RECOMP_SPU_INTERP_DECODE_CACHE_FORCE|PS3RECOMP_SPU_MFC_LOOKUP_CACHE_FORCE|PORT_SPU_AVX2|PORT_SPU_AVX512_RZ|PORT_SPU_RUNTIME_SIMD|PORT_SPU_LS_SIMD|PORT_SPU_SHUFB_HOST_ORDER|PORT_GEOMETRY_LEAF_RZ_HOIST|PORT_GEOMETRY_EXTRA_ENTRIES|PORT_PERF_O3|PORT_PERF_LTO|PORT_SPU_X86_FLOAT_RZ|PORT_SPU_X86_FLOAT_RZ_FORCE|PORT_SPU_VBMI|PORT_SPU_VBMI_RUNTIME|PORT_SPU_WIDE_REPAIR|PORT_RSX_VERTEX_SIMD|PORT_RSX_VERTEX_PACKED_SIMD|PORT_RSX_FRAME_LINEAGE|PORT_RSX_FIFO_KICK_WAIT|PORT_SPURS_JOB_ENV_CACHE|PORT_SPURS_JOB_DIRECT_STAGE|PORT_SPURS_JOB_CONTEXT_REUSE|PORT_SPU_WORKLOAD_COMPARE_CACHE|PORT_SPU_WORKLOAD_COMPARE_CACHE_FORCE|PORT_PRECISE_GUEST_SLEEP|PORT_DYNAMIC_KERNEL|PORT_DYNAMIC_KERNEL_HOOK|PORT_GEOMETRY_LEAF_REGS|PORT_PROFILE_RUNTIME|PORT_OPTIMIZE_GUEST|CMAKE_BUILD_TYPE):(?:BOOL|STRING)=(.*)$'){$buildOptions[$Matches[1]]=$Matches[2]}}}
$info=[ordered]@{kind='hidden-native-probe';executable=$exe;executable_sha256=$binaryHash;pdb_sha256=$pdbHash;build_options=$buildOptions;hdd0=[IO.Path]::GetFullPath($Hdd0Root);flags=$flags;launcher=$runner.Id;pid=$null;stamp=$stamp;profile=$Profile;stage='Boot';stdout=$stdout;stderr=$stderr;pad=$pad;capture=$capture;capture_trigger=$trigger;speed=$speed;max_fps=$MaxFps;input='internal PAD_FILE only';visible=$false;performance_proof=$false}
if(Test-Path -LiteralPath $cache){foreach($line in Get-Content -LiteralPath $cache){if($line -match '^(PORT_RSX_PACKET_CAPTURE|PORT_RSX_VERTEX_COMPUTE|PORT_SPURS_JOB_LS_SNAPSHOT|PORT_SPURS_JOB_REUSE_LS_MEMSET):BOOL=(.*)$'){$buildOptions[$Matches[1]]=$Matches[2]}}}
$info['process_manifest']=$processFile;$info['launcher_stdout']=$launcherStdout;$info['launcher_stderr']=$launcherStderr
$info['log_transport']=if($LegacyLogPipeline){'powershell-native-pipeline'}else{'raw-async-files-unbuffered'}
$info['renderer_environment_present']=$rendererEnvironmentPresent
if($flags['DSIGN_MOVIE_CUE_FILE']){
    $info['movie_cues_sha256']=(Get-FileHash -LiteralPath $flags['DSIGN_MOVIE_CUE_FILE'] -Algorithm SHA256).Hash.ToLowerInvariant()
}
function Save-Info {
 Write-ProbeSessionJson $metadata $info
 Write-ProbeSessionJson (Join-Path $artifact 'probe-current.json') $info
}
Save-Info
function Find-OwnedProbePid {
 if($LegacyLogPipeline){
  if(-not ('IgnitionProbeParentPid' -as [type])){Add-Type -Path (Join-Path $PSScriptRoot 'fixtures/probe_parent_pid.cs')}
  $candidates=@(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $exe -and [IgnitionProbeParentPid]::Get([uint32]$_.Id) -eq [uint32]$runner.Id})
  if($candidates.Count -gt 1){throw 'Multiple owned native children are ambiguous'}
  if($candidates.Count -eq 1){return $candidates[0].Id}
  return $null
 }
 if(-not(Test-Path -LiteralPath $processFile)){return $null}
 $child=Get-Content -LiteralPath $processFile -Raw | ConvertFrom-Json
 if($child.launcher -ne $runner.Id -or $child.executable -ne $exe -or $child.executable_sha256 -ne $binaryHash -or $child.stdout -ne $stdout -or $child.stderr -ne $stderr){throw 'Owned child manifest differs from the requested Probe'}
 $process=Get-Process -Id $child.pid -ErrorAction SilentlyContinue
 if(-not $process -or $process.ProcessName -ne 'DSIgnitionProbe' -or $process.Path -ne $exe){throw 'Owned native Probe is not live'}
 return $process.Id
}
function Wait-Pad {
 $w=[Diagnostics.Stopwatch]::StartNew()
 while((Get-Item -LiteralPath $pad).Length){
  if($w.Elapsed.TotalSeconds -gt 15){throw 'Probe has not admitted the internal report'}
  Start-Sleep -Milliseconds 20
 }
}
function Press([string]$mask){
 Wait-Pad;Write-NativePadReport $pad "$mask 4 128 128 128 128";Wait-Pad
 Start-Sleep -Milliseconds 550
 Write-NativePadReport $pad '0 1 128 128 128 128';Wait-Pad
 Start-Sleep -Milliseconds 100
}
$readers=@{}
function New-Logs {
 $result=''
 foreach($file in @($stdout,$stderr)){
  if(-not(Test-Path -LiteralPath $file)){continue}
  if(-not $readers.ContainsKey($file)){
   $stream=[IO.FileStream]::new($file,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
   $readers[$file]=[IO.StreamReader]::new($stream,[Text.Encoding]::UTF8,$true)
  }
  $result+=$readers[$file].ReadToEnd()
 }
 return $result
}
$watch=[Diagnostics.Stopwatch]::StartNew();$lastStart=-10.0;$lastCross=-10.0;$seenComic=$false;$observed=''
try {
 while($Stage -ne 'Manual' -and $watch.Elapsed.TotalSeconds -lt $TimeoutSeconds){
  if($runner.HasExited){throw "Probe exited; inspect $stderr"}
  if(-not $info.pid){
   $childPid=Find-OwnedProbePid
   if($childPid){$info.pid=$childPid;Save-Info}
  }
  $observed+=New-Logs
  $seenComic=$seenComic -or ($observed -match 'comic[0-9]+[a-z]?_[0-9]+[a-z]?\.bik')
  if($Stage -eq 'Story' -and $seenComic){$info.stage='Story';break}
  if($observed -match 'hack_[A-Za-z0-9_]+\.(hack|crack|tur)'){
   $nativeLevel=$Matches[0]
   if($Stage -eq 'Gameplay' -or ($Stage -eq 'Story' -and $AllowDirectGameplayResume)){
    $info['observed_gameplay_asset']=$nativeLevel;$info.stage='Gameplay'
    if($Stage -eq 'Story'){$info['direct_gameplay_resume']=$true}
    break
   }
   if($Stage -eq 'Story'){
    $info['observed_gameplay_asset']=$nativeLevel;$info.stage='Direct gameplay observed instead of Story';Save-Info
    throw 'Native save resumed directly into gameplay; use -Stage Gameplay or -AllowDirectGameplayResume'
   }
  }
  if($observed.Length -gt 8192){$observed=$observed.Substring($observed.Length-8192)}
  if($seenComic -and $Stage -eq 'Gameplay' -and $watch.Elapsed.TotalSeconds-$lastCross -gt 2){Press '0x4000';$lastCross=$watch.Elapsed.TotalSeconds}
  elseif($watch.Elapsed.TotalSeconds -gt 2 -and $watch.Elapsed.TotalSeconds-$lastStart -gt 3 -and -not $seenComic){Press '0x0008';$lastStart=$watch.Elapsed.TotalSeconds}
  elseif($watch.Elapsed.TotalSeconds -gt 5 -and $watch.Elapsed.TotalSeconds-$lastCross -gt 2){Press '0x4000';$lastCross=$watch.Elapsed.TotalSeconds}
  Start-Sleep -Milliseconds 200
 }
 if($Stage -ne 'Manual' -and $info.stage -eq 'Boot'){throw 'Probe target was not reached before its observation deadline'}
 if($Stage -eq 'Manual'){
  $find=[Diagnostics.Stopwatch]::StartNew()
  while(-not $info.pid -and $find.Elapsed.TotalSeconds -lt 10){
   $childPid=Find-OwnedProbePid
   if($childPid){$info.pid=$childPid}else{Start-Sleep -Milliseconds 100}
  }
  if(-not $info.pid){throw 'Probe child process was not found'}
 }
 # Intro/story acceleration never carries into the measured playing window.
 Write-NativePadReport $speed '1'
 $info['boot_speed']=$BootSpeed;$info['speed_reset_to_one']=$true
 $info.elapsed_seconds=[Math]::Round($watch.Elapsed.TotalSeconds,2);Save-Info
 if($Stage -ne 'Manual'){
  Start-Sleep -Milliseconds 700
  if($PauseAtTarget){Press '0x0008';Start-Sleep -Milliseconds 500}
  if($DelayBeforeCapture){Start-Sleep -Seconds $DelayBeforeCapture}
  for($i=0;$i -lt $Captures;$i++){
   Write-NativePadReport $trigger '1'
   $wait=[Diagnostics.Stopwatch]::StartNew()
   while(Test-Path -LiteralPath $trigger){
    if($wait.Elapsed.TotalSeconds -gt 20){throw 'Probe capture not consumed; leave the running session intact for diagnosis'}
    Start-Sleep -Milliseconds 40
   }
   Start-Sleep -Milliseconds 800
  }
 }
 if($StopAfterCapture -and $info.pid){
  $owned=Get-Process -Id $info.pid -ErrorAction SilentlyContinue
  if($owned -and $owned.Path -eq $exe){Stop-Process -Id $owned.Id -Force}
  $info.stage+=' captured; own probe stopped';Save-Info
 }
 $info | ConvertTo-Json -Compress
}
finally {
 # Observation timeout is not termination: leave a surviving Probe at 1x.
 if(Test-Path -LiteralPath $speed){Write-NativePadReport $speed '1'}
 foreach($reader in $readers.Values){$reader.Dispose()}
}
