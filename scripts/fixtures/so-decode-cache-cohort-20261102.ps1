param(
 [Parameter(Mandatory=$true)][ValidatePattern('^so-decode[01]-([abcd]|cap60b?)-20261102$')][string]$Profile,
 [Parameter(Mandatory=$true)][ValidateSet('0','1')][string]$DecodeCache,
 [ValidateSet(30,60)][int]$MaxFps=30
)
$ErrorActionPreference='Stop'
(Get-Process -Id $PID).PriorityClass='BelowNormal'
. ./scripts/native-pad-io.ps1
if(Get-Process DSIgnitionPlay,DSIgnitionProbe,DSIgnitionRecomp -ErrorAction SilentlyContinue){throw 'A player game or Probe is already running'}
& ./.venv/Scripts/python.exe scripts/save-checkpoint.py restore --profile $Profile --checkpoint artifacts/save-checkpoints/chinese-subtitles-on-first-win-user-20261101-204508-335599.zip
if($LASTEXITCODE){throw 'Native checkpoint restore failed'}
Remove-Item Env:DSIGN_MOVIE_CUE_FILE,Env:DSIGN_MOVIE_CUE_ALLOW_DRAFT,Env:DSIGN_MOVIE_CUE_ALLOW_SYNTHETIC,Env:D3D12_IQ,Env:DSIGN_GEOMETRY_LEAF_CONTROL,Env:D3D12_FP_ENV_CACHE_CONTROL -ErrorAction SilentlyContinue
$env:DSIGN_GEOMETRY_LEAF='180';$env:DSIGN_DYNAMIC_KERNEL='0';$env:D3D12_MASK_INPUTS='0';$env:D3D12_VERTEX_SIMD='0';$env:D3D12_FP_ENV_CACHE='1';$env:D3D12_PACE_STATS='1';$env:SPU_INTERP_DECODE_CACHE=$DecodeCache
$env:DSIGN_MEM_TRIGGER=Join-Path (Get-Location) ('artifacts/'+$Profile+'.trigger')
try {
 & ./scripts/start-local-probe.ps1 -Hdd0Root artifacts/l10n-hdd0-full-mt-ui-v5 -Profile $Profile -Stage Gameplay -BootSpeed 4 -Captures 1 -DelayBeforeCapture 4 -MaxFps $MaxFps -Executable port/ds-ignition/build-release-movie-overlay-owned-profile-20261102/DSIgnitionProbe.exe | Out-Null
 $s=Get-Content artifacts/probe-current.json -Raw | ConvertFrom-Json
 if($s.observed_gameplay_asset -ne 'hack_1_2.tur'){throw 'Unexpected native SO asset'}
 & ./scripts/send-probe-input.ps1 -Mask 0x4000 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null
 for($n=0;$n -lt 4;$n++){
  if(Get-Process DSIgnitionPlay,DSIgnitionRecomp -ErrorAction SilentlyContinue){throw 'Player game appeared'}
  & ./scripts/send-probe-input.ps1 -Mask 0x4000 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null
 }
 & ./scripts/measure-probe-system-override.ps1 -Name ($Profile+'-measurement') -Seconds 20 -StopAfter
}finally {
 $s=Get-Content artifacts/probe-current.json -Raw | ConvertFrom-Json
 if($s.profile -eq $Profile){
  $p=Get-Process -Id $s.pid -ErrorAction SilentlyContinue
  if($p -and $p.ProcessName -eq 'DSIgnitionProbe' -and $p.Path -eq $s.executable){Stop-Process -Id $p.Id -Force;$null=$p.WaitForExit(5000)}
  $s.stage='SO decode-cache cohort ended; own Probe stopped'
  Write-ProbeSessionJson artifacts/probe-current.json $s;Write-ProbeSessionJson ('artifacts/probe-session-'+$s.stamp+'.json') $s
 }
}
