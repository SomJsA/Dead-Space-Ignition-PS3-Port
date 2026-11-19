param([switch]$CheckOnly,[switch]$SmokeTest,[switch]$ExportLogs,[switch]$VertexComputeExperiment,[ValidateSet(60,120)][int]$MaxFps=120)
$ErrorActionPreference='Stop'
function Get-Sha256([string]$Path){
    $stream=[IO.File]::OpenRead($Path);$hash=[Security.Cryptography.SHA256]::Create()
    try{return [BitConverter]::ToString($hash.ComputeHash($stream)).Replace('-','').ToLowerInvariant()}
    finally{$stream.Dispose();$hash.Dispose()}
}
$root=[IO.Path]::GetFullPath($PSScriptRoot)
Set-Location -LiteralPath $root
$stamp=Get-Date -Format 'yyyyMMdd-HHmmss-fff'
if($ExportLogs){
    $null=New-Item -ItemType Directory -Force -Path (Join-Path $root 'Reports')
    $target=Join-Path $root ('Reports/TestLogs-'+$stamp+'.zip')
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::CreateFromDirectory((Join-Path $root 'Logs'),$target)
    Write-Output $target;return
}
$manifest=Get-Content -LiteralPath (Join-Path $root 'package-manifest.json') -Raw|ConvertFrom-Json
$exe=Join-Path $root 'bin/DSIgnitionPlay.exe'
foreach($relative in @('bin/DSIgnitionPlay.exe','bin/CpuGuard.exe','bin/MSVCP140.dll','bin/VCRUNTIME140.dll','bin/VCRUNTIME140_1.dll')){
    $path=Join-Path $root $relative
    if((Get-Sha256 $path) -ne $manifest.files.$relative.sha256){throw ('Package identity mismatch: '+$relative)}
}
$cpu=& (Join-Path $root 'bin/CpuGuard.exe') 2>&1
if($LASTEXITCODE){throw ($cpu|Out-String)}
$envValues=[ordered]@{
    PS3_TITLE='Dead Space Ignition - r19 All Optimizations Playtest'
    PS3_VFS_ROOT=(Join-Path $root 'Assets/hdd0/game/NPUB30269')
    PS3_HDD0_ROOT=(Join-Path $root 'Assets/hdd0')
    PS3_GAMEDATA_ROOT=(Join-Path $root 'UserData')
    PS3_HDD1_ROOT=(Join-Path $root 'Cache/hdd1')
    PS3_DEV_FLASH=(Join-Path $root 'Assets/dev_flash')
    PS3_SPEED='1';PS3_SPEED_FILE=(Join-Path $root 'UserData/speed.txt');PS3_VERBOSE='0'
    SPU_INTERP_UNLIFTED='1';VP_NOFIXPROJ='1';MOVIE_DIRECT_DRAW='1';MOVIE_OVERLAY_FP='2001'
    DSIGN_GEOMETRY_LEAF='244';DSIGN_GEOMETRY_EXTRA='1';DSIGN_DYNAMIC_KERNEL='2'
    SPU_FLOAT_RZ='1';SPU_LOOKUP_ADDRESS_FILTER='1';SPU_INTERP_ADDRESS_INLINE='0'
    SPU_WORKLOAD_COMPARE_CACHE='1';SPU_DISPATCH_CACHE='1';SPU_DISPATCH_NEGATIVE_CACHE='0'
    SPU_MFC_LOOKUP_CACHE='1';SPU_INTERP_DECODE_CACHE='1'
    GCM_FIFO_KICK='1';GCM_SEGMENT_BYTES='4194304'
    D3D12_VERTEX_SIMD='1';D3D12_MASK_INPUTS='0';D3D12_FP_ENV_CACHE='1'
    # This r19 binary enables compute when the variable is absent.
    # An explicit zero is required for the ordinary CPU playtest.
    RSX_VERTEX_COMPUTE='0'
    D3D12_IGNITION_SCALE='3';D3D12_MAX_FPS=[string]$MaxFps;D3D12_VSYNC='0';D3D12_PERSIST_DISPLAY='1'
    D3D12_WINDOW_MODE='windowed';D3D12_WINDOW_WIDTH='1280';D3D12_WINDOW_HEIGHT='720'
    D3D12_DISK_CACHE=(Join-Path $root 'Cache/shaders');D3D12_SHADER_PRELOAD='1'
    D3D12_LOADING_FONT_FILE=(Join-Path $root 'Assets/loading-swei.ttf')
    DSIGN_MOVIE_CUE_FILE=(Join-Path $root 'Assets/movie-cues.bin');DSIGN_MOVIE_CUE_ALLOW_DRAFT='1';DSIGN_MOVIE_CUE_ALLOW_SYNTHETIC='0'
    AUDIO_PEAK_LIMITER='1';PAD_INPUT_MODE='auto';PAD_BINDINGS_FILE=(Join-Path $root 'Controls.ini')
    PAD_NO_HOST='0';PAD_NO_KEYBOARD='0'
}
if($VertexComputeExperiment){
    $envValues['RSX_VERTEX_COMPUTE']='1'
    $envValues.PS3_TITLE='Dead Space Ignition - r19 GPU Vertex Experiment'
}
if($SmokeTest){$envValues['D3D12_WINDOW_HIDDEN']='1';$envValues.PAD_NO_HOST='1';$envValues.PAD_NO_KEYBOARD='1'}
$psi=New-Object Diagnostics.ProcessStartInfo
$psi.FileName=$exe;$psi.Arguments='"'+(Join-Path $root 'Assets/hdd0/game/NPUB30269/EBOOT.ELF')+'"'
$psi.WorkingDirectory=$root;$psi.UseShellExecute=$false;$psi.CreateNoWindow=$true
$psi.RedirectStandardOutput=$true;$psi.RedirectStandardError=$true
# Clear only the child's inherited game controls. Presence-based diagnostic
# switches must be absent, rather than assigned the string "0".
foreach($name in @($psi.EnvironmentVariables.Keys)){
    if($name -match '^(PS3_|PPU_|SPU_|SPURS_|DSIGN_|RSX_|GCM_|D3D12_|PAD_|AUDIO_|MOVIE_|VP_|FP_|DRAW_|VTX_|PERF$|BCTRL_|FLIP_)'){$psi.EnvironmentVariables.Remove($name)}
}
foreach($name in $envValues.Keys){$psi.EnvironmentVariables[$name]=[string]$envValues[$name]}
$prepared=[ordered]@{kind='portable r19 explicit user playtest';executable_sha256=$manifest.executable_sha256;
    root=$root;cpu=($cpu|Out-String).Trim();internal_resolution=@(3840,2160);window=@(1280,720);speed=1;max_fps=$MaxFps;
    diagnostics_compiled=$true;frame_lineage_enabled=$false;vertex_compute_enabled=$VertexComputeExperiment.IsPresent;environment=$envValues;
    performance_validated=$false;unique_game_frames_proven=$false;smoke_test=$SmokeTest.IsPresent}
if($CheckOnly){$prepared|ConvertTo-Json -Depth 5;return}
if(Get-Process DSIgnitionPlay,DSIgnitionProbe,DSIgnitionRecomp -ErrorAction SilentlyContinue){throw 'A Dead Space Ignition process is already running. Close it before this playtest.'}
$data=Join-Path $root 'UserData';$save=Join-Path $data 'dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA'
if(-not(Test-Path -LiteralPath (Join-Path $save 'PROFILE.DAT'))){
    if((Test-Path -LiteralPath $save) -and @(Get-ChildItem -LiteralPath $save -Force).Count){throw 'Existing incomplete save preserved; copy it aside before initializing'}
    $null=New-Item -ItemType Directory -Force -Path $data
    foreach($item in Get-ChildItem -LiteralPath (Join-Path $root 'Seeds/current-profile') -Force){Copy-Item -LiteralPath $item.FullName -Destination $data -Recurse}
}
$null=New-Item -ItemType Directory -Force -Path (Join-Path $root 'Logs'),(Join-Path $root 'Cache/hdd1'),(Join-Path $root 'Cache/shaders')
foreach($item in Get-ChildItem -LiteralPath (Join-Path $root 'Seeds/shaders') -File){$target=Join-Path $root ('Cache/shaders/'+$item.Name);if(-not(Test-Path -LiteralPath $target)){Copy-Item -LiteralPath $item.FullName -Destination $target}}
[IO.File]::WriteAllText((Join-Path $data 'speed.txt'),'1',[Text.Encoding]::ASCII)
$prefix=Join-Path $root ('Logs/'+$stamp)
$prepared|ConvertTo-Json -Depth 5|Set-Content -LiteralPath ($prefix+'.settings.json') -Encoding UTF8
$proc=New-Object Diagnostics.Process;$proc.StartInfo=$psi
$stdout=[IO.File]::Open($prefix+'.stdout.log',[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::Read)
$stderr=[IO.File]::Open($prefix+'.stderr.log',[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::Read)
$timeline=[IO.StreamWriter]::new($prefix+'.timeline.jsonl',$false,[Text.UTF8Encoding]::new($false))
$watch=[Diagnostics.Stopwatch]::StartNew();$stopped=$false;$exitCode=$null
try {
    if(-not $proc.Start()){throw 'Could not start the portable game'}
    $copyOut=$proc.StandardOutput.BaseStream.CopyToAsync($stdout);$copyErr=$proc.StandardError.BaseStream.CopyToAsync($stderr)
    [ordered]@{pid=$proc.Id;executable=$exe;started_utc=[DateTime]::UtcNow.ToString('o');settings=([IO.Path]::GetFileName($prefix)+'.settings.json')}|ConvertTo-Json|Set-Content -LiteralPath ($prefix+'.process.json') -Encoding UTF8
    while(-not $proc.WaitForExit(1000)){
        $proc.Refresh()
        @{seconds=[Math]::Round($watch.Elapsed.TotalSeconds,3);process_cpu_seconds=$proc.TotalProcessorTime.TotalSeconds;
          working_set_bytes=$proc.WorkingSet64;window_title=$proc.MainWindowTitle;title_counter_is_unique_game_fps=$false}|ConvertTo-Json -Compress|ForEach-Object {$timeline.WriteLine($_)}
        $timeline.Flush()
        if($SmokeTest -and $watch.Elapsed.TotalSeconds -ge 25){$proc.Kill();$proc.WaitForExit();$stopped=$true;break}
    }
    $exitCode=$proc.ExitCode;[Threading.Tasks.Task]::WaitAll([Threading.Tasks.Task[]]@($copyOut,$copyErr))
} finally {
    $timeline.Dispose();$stdout.Dispose();$stderr.Dispose()
    @{exit_code=$exitCode;elapsed_seconds=$watch.Elapsed.TotalSeconds;smoke_test_stopped_owned_process=$stopped}|ConvertTo-Json|Set-Content -LiteralPath ($prefix+'.exit.json') -Encoding UTF8
}
if($SmokeTest){Write-Output ('Smoke logs: '+$prefix);return}
if($exitCode -ne 0){throw ('Game exit code '+$exitCode+'. Logs: '+$prefix)}
