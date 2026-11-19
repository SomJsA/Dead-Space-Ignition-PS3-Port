# Fresh hidden native SO controls trial. The caller owns the entire process
# lifetime; do not launch a second Probe while this coordinator is running.
#requires -Version 7.4
param(
 [Parameter(Mandatory=$true)][ValidatePattern('^so-controls-[a-z]-20261103$')][string]$Profile,
 [string[]]$Masks=@('0x0800','0x0400','0x0200','0x0100','0x0010','0x0020','0x0040','0x0080'),
 [switch]$PairedPausedUnits,
 [ValidateRange(1,600)][int]$Reports=4,
 [ValidateRange(120,10000)][int]$HoldMilliseconds=120,
 [switch]$AutoplayPaired,
 [switch]$AxisSweep,
 [switch]$StaticEntities
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location -LiteralPath $root
. ./scripts/native-pad-io.ps1
(Get-Process -Id $PID).PriorityClass='BelowNormal'
if(Get-Process DSIgnitionPlay,DSIgnitionProbe,DSIgnitionRecomp -ErrorAction SilentlyContinue){throw 'A player game or Probe is already running'}
$exe=Join-Path $root 'port/ds-ignition/build-release-present-diagnostics-v2-profile-20261103/DSIgnitionProbe.exe'
if((Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant() -ne '2aba41d10643ccb79a4407fe576795711fa3ed64252f0477388706eea0e06aba'){throw 'Frozen diagnostic build differs'}
& ./.venv/Scripts/python.exe scripts/save-checkpoint.py restore --profile $Profile --checkpoint artifacts/save-checkpoints/chinese-subtitles-on-first-win-user-20261101-204508-335599.zip
if($LASTEXITCODE){throw 'Private checkpoint restore failed'}
Remove-Item Env:DSIGN_MOVIE_CUE_FILE,Env:DSIGN_MOVIE_CUE_ALLOW_DRAFT,Env:DSIGN_MOVIE_CUE_ALLOW_SYNTHETIC,Env:D3D12_IQ,Env:DSIGN_GEOMETRY_LEAF_CONTROL,Env:D3D12_FP_ENV_CACHE_CONTROL,Env:D3D12_PRESENT_STATS,Env:D3D12_VERTEX_PLAN,Env:D3D12_VERTEX_PLAN_CHECK -ErrorAction SilentlyContinue
$env:DSIGN_GEOMETRY_LEAF='180';$env:DSIGN_DYNAMIC_KERNEL='0';$env:D3D12_MASK_INPUTS='0';$env:D3D12_VERTEX_SIMD='0';$env:D3D12_FP_ENV_CACHE='1'
$env:SPU_INTERP_DECODE_CACHE='1';$env:SPU_DISPATCH_CACHE='1';$env:SPU_DISPATCH_NEGATIVE_CACHE='0';$env:SPU_MFC_LOOKUP_CACHE='0';$env:SPU_LOOKUP_ADDRESS_FILTER='1'
$env:DSIGN_MEM_TRIGGER=Join-Path $root ('artifacts/'+$Profile+'.trigger')
$env:PAD_FILE_ASYNC='1';$env:RSX_CAP_ASYNC='1';$env:DSIGN_MEM_ASYNC='1'
$env:D3D12_DISK_CACHE=Join-Path $root 'artifacts/prepared-vertex-runtime-cache-20261103';$env:D3D12_SHADER_PRELOAD='1'
$env:D3D12_LOADING_FONT_FILE='C:/Users/somjs/AppData/Local/Microsoft/Windows/Fonts/SweiShearSansCJKsc-Regular.ttf'
$env:D3D12_GPU_TIMESTAMPS='1';$env:D3D12_FRAME_GAP_MS='50'
$owned=$null;$s=$null
try {
 & ./scripts/start-local-probe.ps1 -Hdd0Root artifacts/l10n-hdd0-full-mt-ui-v5 -Profile $Profile -Stage Gameplay -BootSpeed 4 -Captures 1 -DelayBeforeCapture 4 -MaxFps 30 -Executable $exe | Out-Null
 $s=Get-Content artifacts/probe-current.json -Raw | ConvertFrom-Json
 $owned=Get-Process -Id $s.pid -ErrorAction Stop
 if($s.profile -ne $Profile -or $owned.Path -ne $exe -or $s.observed_gameplay_asset -ne 'hack_1_2.tur'){throw 'Unexpected private game identity or level'}
 for($i=0;$i -lt 5;$i++){& ./scripts/send-probe-input.ps1 -Mask 0x4000 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null}
 if($AutoplayPaired){
  & ./scripts/play-probe-system-override.ps1 -NamePrefix $Profile -TimeoutSeconds 120 -Strategy PairedButtons
 }else{
  & ./scripts/probe-system-override-controls.ps1 -Name $Profile -Masks $Masks -Reports $Reports -HoldMilliseconds $HoldMilliseconds -PairedPausedUnits:$PairedPausedUnits -AxisSweep:$AxisSweep -StaticEntities:$StaticEntities -StopAfter
 }
}finally {
 if($owned){
  $owned.Refresh()
  if(-not $owned.HasExited -and $owned.Path -eq $exe){Stop-Process -Id $owned.Id -Force;$null=$owned.WaitForExit(5000)}
  $s.stage='SO controls cohort ended; own Probe stopped'
  Write-ProbeSessionJson artifacts/probe-current.json $s
  Write-ProbeSessionJson ('artifacts/probe-session-'+$s.stamp+'.json') $s
 }
}
