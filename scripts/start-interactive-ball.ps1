param(
    [string]$Executable='port/ds-ignition/build-ab-nid-shufb-rz-vtxsimd-ready-20261107/DSIgnitionProbe.exe',
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Profile='interactive-ball-20261107-b',
    [ValidateRange(0,240)][int]$MaxFps=0,
    [ValidateSet('windowed','borderless','exclusive')][string]$WindowMode='windowed',
    [Alias('OutputWidth')][ValidateRange(0,16384)][int]$WindowWidth=0,
    [Alias('OutputHeight')][ValidateRange(0,16384)][int]$WindowHeight=0,
    [ValidateSet('0','1')][string]$VertexSimd='1',
    [switch]$Diagnostics
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
if(Get-Process DSIgnitionProbe,DSIgnitionRecomp,DSIgnitionPlay -ErrorAction SilentlyContinue){throw 'A Dead Space Ignition process is already running'}
$exe=if([IO.Path]::IsPathRooted($Executable)){
    [IO.Path]::GetFullPath($Executable)
}else{
    [IO.Path]::GetFullPath((Join-Path $root $Executable))
}
if(-not(Test-Path -LiteralPath $exe)){throw "Interactive executable missing: $exe"}
$data=Join-Path $root ('artifacts/'+$Profile)
$hdd1=Join-Path $root ('artifacts/'+$Profile+'-hdd1')
$null=New-Item -ItemType Directory -Force -Path $data,$hdd1
$stamp=Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$stdout=Join-Path $root ('artifacts/'+$Profile+'.stdout.log')
$stderr=Join-Path $root ('artifacts/'+$Profile+'.stderr.log')
$env:D3D12_IGNITION_SCALE='3'
$env:DSIGN_GEOMETRY_EXTRA='1'
$env:DSIGN_DYNAMIC_KERNEL='2'
$env:SPU_FLOAT_RZ='1'
$env:SPU_MFC_LOOKUP_CACHE='1'
$env:SPU_INTERP_DECODE_CACHE='1'
$env:D3D12_VSYNC='0'
$env:D3D12_VERTEX_SIMD=$VertexSimd
$env:D3D12_WINDOW_MODE=$WindowMode.ToLowerInvariant()
if($WindowWidth -gt 0){$env:D3D12_WINDOW_WIDTH=[string]$WindowWidth}else{Remove-Item Env:D3D12_WINDOW_WIDTH -ErrorAction SilentlyContinue}
if($WindowHeight -gt 0){$env:D3D12_WINDOW_HEIGHT=[string]$WindowHeight}else{Remove-Item Env:D3D12_WINDOW_HEIGHT -ErrorAction SilentlyContinue}
# Keep the manual play path free of per-frame diagnostic overhead. The backend
# title bar still reports presents/s and FPS; detailed GPU/Present traces belong
# only to isolated measurement runs.
Remove-Item Env:D3D12_PACE_STATS,Env:D3D12_GPU_TIMESTAMPS,Env:D3D12_PRESENT_STATS -ErrorAction SilentlyContinue
$env:GCM_SEGMENT_BYTES='4194304'
if($Diagnostics){
    Remove-Item Env:PS3_VERBOSE -ErrorAction SilentlyContinue
    $env:PERF='1'
    $env:VTX_STATS='1'
    $env:SPU_INTERP_STATS='5'
}else{
    # stderr is redirected to a log file below.  ps3_log_verbose() treats a
    # redirected stream as an explicit request for chatty diagnostics unless
    # this override is present; that makes every SPU task contend on one FILE
    # lock and can turn a small scene into periodic host-side hitches.
    $env:PS3_VERBOSE='0'
    Remove-Item Env:PERF,Env:VTX_STATS,Env:SPU_INTERP_STATS -ErrorAction SilentlyContinue
}
$args=@('-NoProfile','-ExecutionPolicy','Bypass','-File',(Join-Path $PSScriptRoot 'run-port.ps1'),
 '-Executable',$exe,'-PersistentDisplay','-Hdd0Root',(Join-Path $root 'artifacts/l10n-hdd0-full-mt-ui-v5'),
 '-GameDataRoot',$data,'-Hdd1Root',$hdd1,'-Speed','1','-MaxFps',[string]$MaxFps)
$launcher=Start-Process -FilePath 'powershell.exe' -ArgumentList $args -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru
[ordered]@{kind='interactive ball game launcher';profile=$Profile;launcher_pid=$launcher.Id;executable=$exe;diagnostics=[bool]$Diagnostics;stdout=$stdout;stderr=$stderr;settings=[ordered]@{scale=3;geometry_extra=1;dynamic_kernel=2;float_rz=1;mfc_lookup=1;interp_decode_cache=1;vertex_simd=[int]$VertexSimd;vsync=0;max_fps=$MaxFps;speed=1;gcm_segment_bytes=4194304;ps3_verbose=if($Diagnostics){'auto'}else{'0'};window_mode=$WindowMode.ToLowerInvariant();window_width=$WindowWidth;window_height=$WindowHeight}} | ConvertTo-Json -Depth 6 | Set-Content (Join-Path $root ('artifacts/'+$Profile+'.json'))
Write-Output ("Interactive window started: PID={0}; mode={1}; window={2}x{3}; GCM_SEGMENT_BYTES=4194304; diagnostics={4}; max_fps={5}" -f $launcher.Id,$WindowMode.ToLowerInvariant(),$WindowWidth,$WindowHeight,$Diagnostics,$MaxFps)
