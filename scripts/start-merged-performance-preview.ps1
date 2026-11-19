param(
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='merged-performance-avx2-20261112',
    [ValidateSet('trace','personal','lighting','hostage')][string]$Checkpoint='lighting',
    [ValidateSet(30,60,120)][int]$MaxFps=60,
    [ValidateSet('windowed','borderless','exclusive')][string]$WindowMode='windowed',
    [ValidateRange(320,16384)][int]$WindowWidth=1280,
    [ValidateRange(320,16384)][int]$WindowHeight=720,
    [switch]$PrepareOnly
)
$ErrorActionPreference='Stop'
if($PSVersionTable.PSVersion.Major -lt 7){
    $candidates=@((Get-Command pwsh.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source),
        (Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/native/powershell/pwsh.exe'),
        (Join-Path $env:ProgramFiles 'PowerShell/7/pwsh.exe'))
    $runtime=$candidates | Where-Object {$_ -and (Test-Path -LiteralPath $_)} | Select-Object -First 1
    if(-not $runtime){throw 'PowerShell 7 is required for the CPU/OS compatibility check'}
    $runtimeArgs=@('-NoProfile','-ExecutionPolicy','Bypass','-File',$PSCommandPath,'-Name',$Name,
        '-Checkpoint',$Checkpoint,'-MaxFps',[string]$MaxFps,'-WindowMode',$WindowMode,
        '-WindowWidth',[string]$WindowWidth,'-WindowHeight',[string]$WindowHeight)
    if($PrepareOnly){$runtimeArgs+='-PrepareOnly'}
    & $runtime @runtimeArgs
    exit $LASTEXITCODE
}
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$folder=Join-Path $root ('artifacts/'+$Name)
$manifestPath=Join-Path $folder 'manifest.json'
if(-not(Test-Path -LiteralPath $manifestPath)){throw 'Build this merged preview with scripts/build-merged-performance-preview.ps1 first'}
$manifest=Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if($manifest.kind -ne 'Merged performance preview; not a play release' -or $manifest.name -ne $Name){throw 'Unexpected preview manifest'}
if($manifest.research_vertex_packet_capture -or $manifest.build_options.PORT_RSX_PACKET_CAPTURE -in @('ON','True','1')){throw 'Packet capture builds are diagnostic only; use the isolated capture cohort'}
if($manifest.research_vertex_compute -or $manifest.build_options.PORT_RSX_VERTEX_COMPUTE -in @('ON','True','1')){throw 'Vertex compute builds require isolated research validation'}
if($manifest.research_spurs_memset_reuse -or $manifest.build_options.PORT_SPURS_JOB_CONTEXT_REUSE -in @('ON','True','1')){throw 'SPURS context reuse requires isolated research validation'}
if($manifest.research_geometry_rz_hoist -or $manifest.build_options.PORT_GEOMETRY_LEAF_RZ_HOIST -in @('ON','True','1')){throw 'Geometry RZ hoist requires isolated research validation'}
if($manifest.research_frame_lineage -or $manifest.build_options.PORT_RSX_FRAME_LINEAGE -in @('ON','True','1')){throw 'Frame lineage diagnostics require the isolated research cohort'}
if($manifest.research_fifo_kick_wait -or $manifest.build_options.PORT_RSX_FIFO_KICK_WAIT -in @('ON','True','1')){throw 'FIFO kick wait research requires the isolated research cohort'}
if($manifest.research_vertex_packed_simd){throw 'Packed normalization requires the isolated research cohort'}
if($manifest.research_vertex_fetch_simd){throw 'Selective vertex SIMD requires the isolated research cohort'}
if($manifest.cpu_target -ne 'avx2-fma' -or $manifest.research_only_no_ls_snapshot -or -not $manifest.completed_ls_snapshot){
    throw 'The play preview requires AVX2/FMA and completed LS snapshot support; snapshot-off is research only'
}
foreach($file in @('DSIgnitionProbe.exe','DSIgnitionProbe.pdb')){
    $expected=if($file -like '*.exe'){$manifest.executable_sha256}else{$manifest.pdb_sha256}
    if((Get-FileHash -LiteralPath (Join-Path $folder $file)).Hash.ToLowerInvariant() -cne $expected){throw "Frozen preview identity mismatch: $file"}
}
$audit=Get-Content -LiteralPath (Join-Path $folder 'cpu-isa-audit.json') -Raw | ConvertFrom-Json
if($audit.executable_sha256 -cne $manifest.executable_sha256 -or $audit.avx512_candidate_count -ne 0 -or $audit.decoded_instructions -lt 100000){throw 'Preview ISA audit is incomplete or belongs to another EXE'}
# The bootstrap above ensures the CPU/OS intrinsic guard is available.
foreach($feature in @('System.Runtime.Intrinsics.X86.Sse41','System.Runtime.Intrinsics.X86.Avx2','System.Runtime.Intrinsics.X86.Fma')){
    $type=$feature -as [type]
    if(-not $type -or -not $type.GetProperty('IsSupported').GetValue($null,$null)){throw "CPU/OS feature unavailable: $feature; run this entry with PowerShell 7"}
}
$sourceByProfile=@{
    trace='hc-fourth-replay-20261102-autosave-20261102-145302-037854.zip'
    personal='manual-prebranch-20261103-202612-autosave-20261103-202717-381136.zip'
    lighting='first-win-verified-third-win-user-20261101-231547-022993.zip'
    hostage='chinese-subtitles-on-first-win-user-20261101-204508-335599.zip'
}
$profile=$Name+'-'+$Checkpoint
$checkpointPath=Join-Path $root ('artifacts/save-checkpoints/'+$sourceByProfile[$Checkpoint])
if(-not(Test-Path -LiteralPath $checkpointPath)){throw "Save checkpoint missing: $checkpointPath"}
$exe=Join-Path $folder 'DSIgnitionProbe.exe'
if($PrepareOnly){
    [ordered]@{kind='merged performance preview prepared';executable=$exe;executable_sha256=$manifest.executable_sha256;
        profile=$profile;checkpoint=$checkpointPath;completed_ls_snapshot=$true;scale=3;max_fps=$MaxFps;
        speed=1;vertex_simd=0;geometry_mode=244;window_mode=$WindowMode;
        window_width=$WindowWidth;window_height=$WindowHeight} | ConvertTo-Json -Compress
    return
}
if(Get-Process DSIgnitionPlay,DSIgnitionProbe,DSIgnitionRecomp -ErrorAction SilentlyContinue){throw 'A Dead Space Ignition process is already running'}
$data=Join-Path $root ('artifacts/'+$profile)
if(-not(Test-Path -LiteralPath $data)){
    $profileRoot=Join-Path $root ('artifacts/profiles/'+$profile)
    if(-not(Test-Path -LiteralPath $profileRoot)){
        & (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'save-checkpoint.py') restore --profile $profile --checkpoint $checkpointPath
        if($LASTEXITCODE){throw 'Could not restore the isolated merged-preview checkpoint'}
    }
    Copy-Item -LiteralPath $profileRoot -Destination $data -Recurse
}
# Exclude inherited research controls, including presence-based switches where
# assigning the string "0" would still enable the experiment.
Remove-Item Env:D3D12_IX_SMALL,Env:D3D12_VERTEX_PLAN,Env:D3D12_VERTEX_PLAN_CHECK,Env:D3D12_MASK_INPUTS,
    Env:DSIGN_GEOMETRY_LEAF_CONTROL,Env:D3D12_VERTEX_SIMD_CONTROL,Env:SPU_LSREAD_TRACE,
    Env:D3D12_WINDOW_HIDDEN,Env:PAD_FILE,Env:DSIGN_MOVIE_CUE_FILE -ErrorAction SilentlyContinue
$env:DSIGN_GEOMETRY_LEAF='244'
$env:SPU_DISPATCH_CACHE='1';$env:SPU_DISPATCH_NEGATIVE_CACHE='1';$env:SPU_LOOKUP_ADDRESS_FILTER='1'
$env:SPU_INTERP_ADDRESS_INLINE='0';$env:SPU_WORKLOAD_COMPARE_CACHE='1'
$env:PAD_NO_HOST='0';$env:PAD_NO_KEYBOARD='0'
& (Join-Path $PSScriptRoot 'start-interactive-ball.ps1') -Executable $exe -Profile $profile -MaxFps $MaxFps `
    -WindowMode $WindowMode -WindowWidth $WindowWidth -WindowHeight $WindowHeight -VertexSimd '0'
