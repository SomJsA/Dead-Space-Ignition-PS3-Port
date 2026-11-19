# Run from the repository root. Every run requires a new private profile.
param(
 [Parameter(Mandatory=$true)][ValidateSet('TraceRoute','SystemOverride','HardwareCrack')][string]$Case,
 [Parameter(Mandatory=$true)][ValidatePattern('^(tr|so|hc)-stress-(30|60|120)-[a-z]{1,3}-[0-9]{8}$')][string]$Profile,
 [ValidateSet(30,60,120)][int]$MaxFps=30,
 [ValidateSet(1,2,3)][int]$RenderScale=3,
 [ValidateSet('0','1')][string]$DecodeCache='1',
 [switch]$CpuTimeline,
 [switch]$DebugDevice,
 [switch]$LegacyLogPipeline,
 [ValidateRange(5,40)][int]$Seconds=20,
 [ValidateRange(50,400)][double]$TargetCourse=160,
 [ValidateSet('0','1')][string]$NegativeCache='0',
 [ValidateRange(0,1000)][int]$FrameGapMs=0,
 [string]$Executable='port/ds-ignition/build-release-movie-overlay-owned-profile-20261102/DSIgnitionProbe.exe',
 [switch]$InstructionSamples,
 [ValidateSet('0','1')][string]$MfcLookupCache='0',
 [switch]$StackSamples,
 [string]$DiskCache='',
 [switch]$ShaderPreload,
 [switch]$AsyncFileControls,
 [switch]$GpuTimestamps,
 [switch]$VertexPlan,
 [switch]$VertexPlanCheck,
 [ValidateSet('0','1','shadow')][string]$LookupAddressFilter='0',
 [switch]$PresentStats,
 [ValidateSet('0','1')][string]$SpuFloatRz='0',
 [ValidateSet('0','1')][string]$VertexSimd='0',
 [ValidateSet('0','1')][string]$WorkloadCompareCache='0',
 [ValidateSet('0','1')][string]$MaskInputs='0',
 [ValidateSet('1','2')][string]$PresentStatsMode='1',
 [ValidateSet('0','1')][string]$InlineAddressFilter='0',
 [ValidateSet(0,1,2)][int]$DynamicKernel=0,
 [string]$VertexPacketCaptureDirectory='',
 [ValidateRange(1,16)][int]$VertexPacketCaptureLimit=8,
 [string]$TitleClockObservationDirectory=''
)
$ErrorActionPreference='Stop'
(Get-Process -Id $PID).PriorityClass='BelowNormal'
. ./scripts/native-pad-io.ps1
if(Get-Process DSIgnitionPlay,DSIgnitionProbe,DSIgnitionRecomp -ErrorAction SilentlyContinue){throw 'A player game or Probe is already running'}
if($Case -ne 'TraceRoute' -and $Seconds -gt 30){throw 'SO/HC windows support at most30seconds'}
$prefix=@{TraceRoute='tr';SystemOverride='so';HardwareCrack='hc'}[$Case]
if($Profile -notlike "$prefix-stress-$MaxFps-*"){throw 'Profile label differs from the selected game/cap'}
$checkpoint=@{
 TraceRoute='artifacts/save-checkpoints/hc-fourth-replay-20261102-autosave-20261102-145302-037854.zip'
 SystemOverride='artifacts/save-checkpoints/chinese-subtitles-on-first-win-user-20261101-204508-335599.zip'
 HardwareCrack='artifacts/save-checkpoints/first-win-verified-third-win-user-20261101-231547-022993.zip'
}[$Case]
& ./.venv/Scripts/python.exe scripts/save-checkpoint.py restore --profile $Profile --checkpoint $checkpoint
if($LASTEXITCODE){throw 'Native checkpoint restore failed'}
Remove-Item Env:DSIGN_MOVIE_CUE_FILE,Env:DSIGN_MOVIE_CUE_ALLOW_DRAFT,Env:DSIGN_MOVIE_CUE_ALLOW_SYNTHETIC,Env:D3D12_IQ,Env:DSIGN_GEOMETRY_LEAF_CONTROL,Env:D3D12_FP_ENV_CACHE_CONTROL,Env:D3D12_VERTEX_SIMD_CONTROL -ErrorAction SilentlyContinue
if($DebugDevice){$env:D3D12_IQ='1'}
$geometryMode=180
if($WorkloadCompareCache -eq '1'){$geometryMode=$geometryMode -bor 64}
$env:D3D12_IGNITION_SCALE=[string]$RenderScale
$env:DSIGN_GEOMETRY_EXTRA='1'
$env:DSIGN_GEOMETRY_LEAF=[string]$geometryMode;$env:DSIGN_DYNAMIC_KERNEL=[string]$DynamicKernel;$env:D3D12_MASK_INPUTS=$MaskInputs;$env:D3D12_VERTEX_SIMD=$VertexSimd;$env:D3D12_FP_ENV_CACHE='1';$env:D3D12_PACE_STATS='1';$env:SPU_INTERP_DECODE_CACHE=$DecodeCache
$env:DSIGN_MEM_TRIGGER=Join-Path (Get-Location) ('artifacts/'+$Profile+'.trigger')
$env:SPU_DISPATCH_CACHE='1';$env:SPU_DISPATCH_NEGATIVE_CACHE=$NegativeCache;$env:D3D12_FRAME_GAP_MS="$FrameGapMs"
$env:SPU_MFC_LOOKUP_CACHE=$MfcLookupCache
$env:SPU_LOOKUP_ADDRESS_FILTER=$LookupAddressFilter
$env:SPU_INTERP_ADDRESS_INLINE=$InlineAddressFilter
$env:SPU_FLOAT_RZ=$SpuFloatRz
if($PresentStats){$env:D3D12_PRESENT_STATS=$PresentStatsMode}else{Remove-Item Env:D3D12_PRESENT_STATS -ErrorAction SilentlyContinue}
if($GpuTimestamps){$env:D3D12_GPU_TIMESTAMPS='1'}else{Remove-Item Env:D3D12_GPU_TIMESTAMPS -ErrorAction SilentlyContinue}
if($VertexPlanCheck -and -not $VertexPlan){throw 'Vertex comparison requires the prepared path'}
if($VertexPlan){$env:D3D12_VERTEX_PLAN='1'}else{Remove-Item Env:D3D12_VERTEX_PLAN -ErrorAction SilentlyContinue}
if($VertexPlanCheck){$env:D3D12_VERTEX_PLAN_CHECK='1'}else{Remove-Item Env:D3D12_VERTEX_PLAN_CHECK -ErrorAction SilentlyContinue}
if($AsyncFileControls){$env:PAD_FILE_ASYNC='1';$env:RSX_CAP_ASYNC='1';$env:DSIGN_MEM_ASYNC='1'}else{Remove-Item Env:PAD_FILE_ASYNC,Env:RSX_CAP_ASYNC,Env:DSIGN_MEM_ASYNC -ErrorAction SilentlyContinue}
if($DiskCache){
 $cachePath=[IO.Path]::GetFullPath((Join-Path (Get-Location) $DiskCache))
 $allowed=[IO.Path]::GetFullPath((Join-Path (Get-Location) 'artifacts/'))
 if(-not $cachePath.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Test cache must stay within project artifacts'}
 if(-not(Test-Path -LiteralPath $cachePath)){$null=New-Item -ItemType Directory -Path $cachePath}
 $env:D3D12_DISK_CACHE=$cachePath
}else{Remove-Item Env:D3D12_DISK_CACHE -ErrorAction SilentlyContinue}
if($ShaderPreload){
 if(-not $DiskCache){throw 'Startup preload needs an explicit isolated cache'}
 $env:D3D12_SHADER_PRELOAD='1'
 $font=Join-Path ([Environment]::GetFolderPath('UserProfile')) 'AppData/Local/Microsoft/Windows/Fonts/SweiShearSansCJKsc-Regular.ttf'
 if(Test-Path -LiteralPath $font){$env:D3D12_LOADING_FONT_FILE=$font}
}else{Remove-Item Env:D3D12_SHADER_PRELOAD,Env:D3D12_LOADING_FONT_FILE -ErrorAction SilentlyContinue}
$watcher=$null
$packetRoot=$null
if($VertexPacketCaptureDirectory){
 $packetRoot=[IO.Path]::GetFullPath($VertexPacketCaptureDirectory)
 $artifactRoot=[IO.Path]::GetFullPath((Join-Path (Get-Location) 'artifacts'))+[IO.Path]::DirectorySeparatorChar
 if(-not $packetRoot.StartsWith($artifactRoot,[StringComparison]::OrdinalIgnoreCase)){throw 'Packet evidence must stay within artifacts'}
 if((Test-Path -LiteralPath $packetRoot) -or (Test-Path -LiteralPath ($packetRoot+'.trigger'))){throw 'Existing packet evidence and triggers are preserved'}
 if(-not(Test-Path -LiteralPath (Split-Path -Parent $packetRoot))){throw 'Packet evidence parent must already exist'}
 $env:RSX_VERTEX_PACKET_CAPTURE_DIR=$packetRoot
 $env:RSX_VERTEX_PACKET_CAPTURE_LIMIT=[string]$VertexPacketCaptureLimit
}else{Remove-Item Env:RSX_VERTEX_PACKET_CAPTURE_DIR,Env:RSX_VERTEX_PACKET_CAPTURE_LIMIT -ErrorAction SilentlyContinue}
function Arm-PacketCapture {
 if(-not $packetRoot){return}
 if($s.build_options.PORT_RSX_PACKET_CAPTURE -notin @('ON','True','1')){throw 'The selected executable has no packet capture call site'}
 $captureSpeed=[double]::Parse(([IO.File]::ReadAllText($s.speed)).Trim(),[Globalization.CultureInfo]::InvariantCulture)
 if($captureSpeed -ne 1 -or -not $s.speed_reset_to_one){throw 'Packet capture requires the gameplay speed control reset to 1x'}
 $arm=[ordered]@{kind='gameplay packet capture arm';profile=$Profile;case=$Case;session=$s.stamp;pid=$s.pid;
  executable_sha256=$s.executable_sha256;asset=$s.observed_gameplay_asset;speed=$captureSpeed;speed_control_file=$s.speed;
  render_width=1280*$RenderScale;render_height=720*$RenderScale;performance_validated=$false}
 $bytes=[Text.Encoding]::UTF8.GetBytes(($arm|ConvertTo-Json -Compress))
 $file=[IO.FileStream]::new($packetRoot+'.trigger',[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::Read)
 try{$file.Write($bytes,0,$bytes.Length)}finally{$file.Dispose()}
}
try {
 $delay=if($Case -eq 'TraceRoute'){0}else{4}
 & ./scripts/start-local-probe.ps1 -Hdd0Root artifacts/l10n-hdd0-full-mt-ui-v5 -Profile $Profile -Stage Gameplay -BootSpeed 4 -Captures 1 -DelayBeforeCapture $delay -MaxFps $MaxFps -LegacyLogPipeline:$LegacyLogPipeline -Executable $Executable -DebugDevice:$DebugDevice | Out-Null
 $s=Get-Content artifacts/probe-current.json -Raw | ConvertFrom-Json
 $nativeRes=Select-String -LiteralPath $s.stderr -Pattern '\[NATIVE-RES\] guest=1280x720 output=(\d+)x(\d+) scale=(\d+)' | Select-Object -First 1
 if(-not $nativeRes -or [int]$nativeRes.Matches[0].Groups[1].Value -ne 1280*$RenderScale -or
    [int]$nativeRes.Matches[0].Groups[2].Value -ne 720*$RenderScale -or
    [int]$nativeRes.Matches[0].Groups[3].Value -ne $RenderScale){throw 'Actual native render size differs from the requested stress-cohort scale'}
 if($DynamicKernel -and $s.build_options.PORT_DYNAMIC_KERNEL_HOOK -notin @('True','ON','1')){throw 'Selected dynamic kernel hook is not compiled into this candidate'}
 if($s.PSObject.Properties.Name -contains 'renderer_environment_present'){
  foreach($key in @('FP_OFF','VP_OFF','FP_FORCE','VP_BYPASS','VP_DUMP','FP_DUMP')){
   if($s.renderer_environment_present.PSObject.Properties.Name -contains $key){throw ('Uncontrolled native renderer override is present, including empty strings: '+$key)}
  }
 }
 $watcher=Start-Process -FilePath (Join-Path (Get-Location) '.venv/Scripts/python.exe') -ArgumentList @('-u','scripts/watch-native-saves.py','--profile',$Profile,'--session-stamp',$s.stamp,'--session-file',('artifacts/probe-session-'+$s.stamp+'.json'),'--pid',"$($s.pid)",'--seconds','240') -WindowStyle Hidden -PassThru -RedirectStandardOutput ('artifacts/'+$Profile+'-saves.jsonl') -RedirectStandardError ('artifacts/'+$Profile+'-saves.stderr.log')
 $watcher.PriorityClass='BelowNormal'
 if($Case -eq 'TraceRoute'){
  if($s.observed_gameplay_asset -ne 'hack_1_4.hack'){throw 'Unexpected native TR asset'}
  Arm-PacketCapture
  & ./scripts/profile-probe-trace-route.ps1 -Name ($Profile+'-measurement') -TargetCourse $TargetCourse -Seconds $Seconds -StressInput -SkipThreadSamples:(-not ($InstructionSamples -or $StackSamples)) -CpuTimeline:$CpuTimeline -StackSamples:$StackSamples -StopAfter -TitleClockObservationDirectory $TitleClockObservationDirectory
 }else {
  & ./scripts/send-probe-input.ps1 -Mask 0x4000 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null
  if($Case -eq 'HardwareCrack'){
   if($s.observed_gameplay_asset -ne 'hack_1_5.crack'){throw 'Unexpected native HC asset'}
   $plan='scripts/fixtures/hc-hack-1-5-six-reflector-performance-plan.json'
   & ./scripts/play-probe-hardware-crack.ps1 -Plan $plan -NamePrefix ($Profile+'-layout') -TimeoutSeconds 120 | Out-Null
   Arm-PacketCapture
   & ./scripts/measure-probe-hardware-crack.ps1 -Name ($Profile+'-measurement') -PlacementPlan $plan -Seconds $Seconds -StressInput -StopAfter -CpuTimeline:$CpuTimeline -StackSamples:$StackSamples -TitleClockObservationDirectory $TitleClockObservationDirectory
  }else {
   if($s.observed_gameplay_asset -ne 'hack_1_2.tur'){throw 'Unexpected native SO asset'}
   for($i=0;$i -lt 4;$i++){& ./scripts/send-probe-input.ps1 -Mask 0x4000 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null}
   Arm-PacketCapture
   & ./scripts/measure-probe-system-override.ps1 -Name ($Profile+'-measurement') -Seconds $Seconds -StressInput -StopAfter -CpuTimeline:$CpuTimeline -StackSamples:$StackSamples -TitleClockObservationDirectory $TitleClockObservationDirectory
  }
 }
}finally {
 $s=Get-Content artifacts/probe-current.json -Raw | ConvertFrom-Json
 if($s.profile -eq $Profile){
  $p=if($s.pid){Get-Process -Id $s.pid -ErrorAction SilentlyContinue}else{$null}
  if($p -and $p.ProcessName -eq 'DSIgnitionProbe' -and $p.Path -eq $s.executable){Stop-Process -Id $p.Id -Force;$null=$p.WaitForExit(5000)}
  $s.stage='Native gameplay stress cohort ended; own Probe stopped'
  Write-ProbeSessionJson artifacts/probe-current.json $s;Write-ProbeSessionJson ('artifacts/probe-session-'+$s.stamp+'.json') $s
 }
 if($watcher -and -not $watcher.WaitForExit(5000)){throw 'Owned save watcher did not exit; inspect it before proceeding'}
}
