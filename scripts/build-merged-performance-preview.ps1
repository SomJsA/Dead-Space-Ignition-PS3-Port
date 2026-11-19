param(
    [ValidateRange(1,32)][int]$Parallel=6,
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='merged-performance-avx2-20261112',
    [ValidatePattern('^build-vertex-[A-Za-z0-9_-]+$')][string]$ReuseVertexBuild='',
    [switch]$ResearchNoLsSnapshot,
    [switch]$ResearchVertexPacketCapture,
    [switch]$ResearchVertexCompute,
    [switch]$ResearchSpursMemsetReuse,
    [switch]$ResearchGeometryRzHoist,
    [switch]$ResearchFrameLineage,
    [switch]$ResearchFifoKickWait,
    [switch]$ResearchVertexSimd,
    [switch]$ResearchVertexPackedSimd
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
if($ResearchVertexPackedSimd -and -not $ResearchVertexSimd){throw 'Packed normalization requires the selective SIMD research build'}
$frozen=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $frozen){throw 'Existing frozen preview is preserved; select a new Name'}
$buildName='build-'+$Name
if($ReuseVertexBuild){
    if(-not $ResearchVertexCompute){throw 'Build reuse is limited to the isolated vertex compute experiment'}
    $buildName=$ReuseVertexBuild
}
$options=@{
    Parallel=$Parallel; BuildName=$buildName; OutputName='DSIgnitionProbe'; Configuration='RelWithDebInfo'
    Reconfigure=$true; ProfileRuntime=$true; OptimizeGuest=$true; PerfO3=$true
    PerfNativeArch=$false; PerfLto=$false; PerfPgoGenerate=$false; PerfPgoUse=$false; PerfPgoUsePpu=$false
    SpuAvx2=$true; SpuAvx512Rz=$false; SpuRuntimeSimd=$true; SpuLsSimd=$true; SpuShufbHostOrder=$true
    SpuX86FloatRz=$true; SpuX86FloatRzForce=$false; GeometryLeafRegisters=$true; GeometryLeafRzHoist=[bool]$ResearchGeometryRzHoist
    FrameLineage=[bool]$ResearchFrameLineage
    FifoKickWait=[bool]$ResearchFifoKickWait
    SpursJobDirectStage=$true; SpursJobEnvCache=$true; SpursJobContextReuse=[bool]$ResearchSpursMemsetReuse
    SpursJobReuseLsMemset=[bool]$ResearchSpursMemsetReuse
    DisableSpursJobLsSnapshot=[bool]$ResearchNoLsSnapshot
    SpuWorkloadCompareCache=$true; SpuWorkloadCompareCacheForce=$true
    SpuInterpAddressInline=$true; SpuInterpDecodeCacheForce=$true; SpuMfcLookupCacheForce=$true
    PreciseGuestSleep=$true; RsxVertexSimd=[bool]$ResearchVertexSimd; VertexPacketCapture=[bool]$ResearchVertexPacketCapture
    RsxVertexPackedSimd=[bool]$ResearchVertexPackedSimd
    VertexCompute=[bool]$ResearchVertexCompute
    SpuVbmi=$false; SpuVbmiRuntime=$false; SpuWideRepair=$false
    DynamicKernel=$true; DynamicKernelHook=$true
    DynamicKernelManifest='port/ds-ignition/dynamic-kernel-image2-33348-36498-36e58.json'
    DynamicKernelSnapshot='artifacts/spu-image2-softwarehack-20261107.ls.bin'
}
& (Join-Path $PSScriptRoot 'build-port.ps1') @options
$build=Join-Path $root ('port/ds-ignition/'+$buildName)
$cache=@{}
foreach($line in Get-Content -LiteralPath (Join-Path $build 'CMakeCache.txt')){
    if($line -match '^([A-Za-z0-9_]+):[^=]+=(.*)$'){$cache[$Matches[1]]=$Matches[2]}
}
$requiredOn=@('PORT_SPU_AVX2','PORT_SPU_RUNTIME_SIMD','PORT_SPU_LS_SIMD','PORT_SPU_SHUFB_HOST_ORDER',
    'PORT_SPU_X86_FLOAT_RZ','PORT_SPU_WORKLOAD_COMPARE_CACHE','PORT_SPU_WORKLOAD_COMPARE_CACHE_FORCE',
    'PORT_SPURS_JOB_DIRECT_STAGE','PORT_SPURS_JOB_ENV_CACHE','PORT_PRECISE_GUEST_SLEEP','PORT_PERF_O3',
    'PORT_DYNAMIC_KERNEL','PORT_DYNAMIC_KERNEL_HOOK','PORT_PPU_PROFILING')
$requiredOff=@('PORT_PERF_NATIVE_ARCH','PORT_PERF_LTO','PORT_PERF_PGO_GENERATE','PORT_PERF_PGO_USE',
    'PORT_PERF_PGO_USE_PPU','PORT_SPU_AVX512_RZ','PORT_SPU_VBMI','PORT_SPU_VBMI_RUNTIME',
    'PORT_RSX_SMALL_INDEX_SET','PORT_SPU_X86_FLOAT_RZ_FORCE')
foreach($key in $requiredOn){if($cache[$key] -notin @('ON','True','1')){throw "Required build option is not on: $key"}}
foreach($key in $requiredOff){if($cache[$key] -notin @('OFF','False','0')){throw "Excluded build option is not off: $key"}}
if($cache.PORT_PERF_MARCH){throw 'An explicit host architecture is excluded from this preset'}
$snapshotOn=$cache.PORT_SPURS_JOB_LS_SNAPSHOT -in @('ON','True','1')
if($snapshotOn -eq [bool]$ResearchNoLsSnapshot){throw 'Completed LS snapshot option differs from the requested mode'}
if(($cache.PORT_RSX_PACKET_CAPTURE -in @('ON','True','1')) -ne [bool]$ResearchVertexPacketCapture){throw 'Packet capture option differs from the requested mode'}
if(($cache.PORT_RSX_VERTEX_COMPUTE -in @('ON','True','1')) -ne [bool]$ResearchVertexCompute){throw 'Vertex compute option differs from the requested mode'}
if(($cache.PORT_GEOMETRY_LEAF_RZ_HOIST -in @('ON','True','1')) -ne [bool]$ResearchGeometryRzHoist){throw 'Geometry RZ hoist differs from the requested mode'}
if(($cache.PORT_RSX_FRAME_LINEAGE -in @('ON','True','1')) -ne [bool]$ResearchFrameLineage){throw 'Frame lineage differs from the requested mode'}
if(($cache.PORT_RSX_FIFO_KICK_WAIT -in @('ON','True','1')) -ne [bool]$ResearchFifoKickWait){throw 'FIFO kick wait differs from the requested mode'}
if(($cache.PORT_RSX_VERTEX_SIMD -in @('ON','True','1')) -ne [bool]$ResearchVertexSimd){throw 'Selective vertex SIMD differs from the requested mode'}
if(($cache.PORT_RSX_VERTEX_PACKED_SIMD -in @('ON','True','1')) -ne [bool]$ResearchVertexPackedSimd){throw 'Packed normalization differs from the requested mode'}
foreach($key in @('PORT_SPURS_JOB_CONTEXT_REUSE','PORT_SPURS_JOB_REUSE_LS_MEMSET')){
    if(($cache[$key] -in @('ON','True','1')) -ne [bool]$ResearchSpursMemsetReuse){throw ('SPURS research option differs: '+$key)}
}
if($ResearchSpursMemsetReuse -and -not $snapshotOn){throw 'SPURS memset reuse requires retained completed LS snapshots'}
$clockCompileProof=$null
$kickCompileProof=$null
$simdCompileProof=$null
if($ResearchVertexSimd){
    $simdCompileProof=Join-Path $build ('vertex-simd-compile-command-'+$Name+'.json')
    & ./.venv/Scripts/python.exe scripts/inspect-vertex-simd-compile.py --build $build --out $simdCompileProof
    if($LASTEXITCODE){throw 'Actual selective SIMD compilation incomplete; do not freeze'}
}
if($ResearchFifoKickWait){
    $kickCompileProof=Join-Path $build ('fifo-kick-compile-command-'+$Name+'.json')
    & ./.venv/Scripts/python.exe scripts/inspect-fifo-kick-compile.py --build $build --out $kickCompileProof
    if($LASTEXITCODE){throw 'Actual FIFO kick compilation is incomplete; do not freeze this build'}
}
if($ResearchFrameLineage){
    $clockCompileProof=Join-Path $build ('observer-compile-commands-'+$Name+'.json')
    & (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'inspect-title-clock-compile.py') --build $build --out $clockCompileProof
    if($LASTEXITCODE){throw 'Actual title clock observer compilation is incomplete; do not freeze this build'}
}
$null=New-Item -ItemType Directory -Path $frozen
if($clockCompileProof){Copy-Item -LiteralPath $clockCompileProof -Destination (Join-Path $frozen 'observer-compile-commands.json')}
if($kickCompileProof){Copy-Item -LiteralPath $kickCompileProof -Destination (Join-Path $frozen 'fifo-kick-compile-command.json')}
if($simdCompileProof){Copy-Item -LiteralPath $simdCompileProof -Destination (Join-Path $frozen 'vertex-simd-compile-command.json')}
foreach($file in @('DSIgnitionProbe.exe','DSIgnitionProbe.pdb','CMakeCache.txt')){
    Copy-Item -LiteralPath (Join-Path $build $file) -Destination (Join-Path $frozen $file)
}
& (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'audit-avx2-executable.py') `
    (Join-Path $frozen 'DSIgnitionProbe.exe') --out (Join-Path $frozen 'cpu-isa-audit.json')
if($LASTEXITCODE){throw 'Frozen preview ISA audit failed; inspect the preserved artifact'}
$sourceFiles=@('port/ds-ignition/CMakeLists.txt','scripts/build-merged-performance-preview.ps1',
    'tools/ps3recomp/libs/video/rsx_vertex_fetch.c','tools/ps3recomp/libs/video/rsx_d3d12_backend.c',
    'tools/ps3recomp/runtime/spu/spurs_job.c','tools/ps3recomp/runtime/spu/spu_context.h','tools/ps3recomp/runtime/spu/spu_workload.c',
    'scripts/build-port.ps1',
    'port/ds-ignition/dynamic-kernel-image2-33348-36498-36e58.json')
if($ResearchFifoKickWait){$sourceFiles+=@('scripts/inspect-fifo-kick-compile.py','tools/ps3recomp/libs/video/cellGcmSys.c')}
if($ResearchFifoKickWait -and -not $ResearchFrameLineage){$sourceFiles+='port/ds-ignition/main.cpp'}
if($ResearchVertexSimd){$sourceFiles+=@('tools/ps3recomp/libs/video/rsx_vertex_simd.h','tools/ps3recomp/libs/video/rsx_vertex_fetch.h','scripts/inspect-vertex-simd-compile.py')}
if($ResearchFrameLineage){
    $sourceFiles+=@('port/ds-ignition/main.cpp','tools/ps3recomp/libs/video/cellGcmSys.c',
        'tools/ps3recomp/runtime/ppu/ppu_sysprx.cpp','tools/ps3recomp/runtime/syscalls/sys_timer.c',
        'tools/ps3recomp/libs/video/rsx_title_clock_trace.h',
        'tools/ps3recomp/libs/video/rsx_title_submit_trace.h',
        'scripts/inspect-title-clock-compile.py',
        'tools/ps3recomp/libs/video/rsx_frame_lineage.h','tools/ps3recomp/libs/video/rsx_frame_lineage_trace.inc')
}
if($ResearchVertexCompute){
    $sourceFiles+=@('tools/ps3recomp/libs/video/rsx_d3d12_vertex_producer.inc',
        'tools/ps3recomp/libs/video/rsx_d3d12_vertex_compute.c','tools/ps3recomp/libs/video/rsx_d3d12_vertex_compute.h',
        'tools/ps3recomp/libs/video/rsx_vertex_packet.c','tools/ps3recomp/libs/video/rsx_vertex_packet.h',
        'tools/ps3recomp/libs/video/rsx_vertex_batch.c','tools/ps3recomp/libs/video/rsx_vertex_batch.h',
        'tools/ps3recomp/libs/video/rsx_vertex_decode.c','tools/ps3recomp/libs/video/rsx_vertex_decode.h',
        'tools/ps3recomp/libs/video/rsx_vertex_snapshot_copy.c','tools/ps3recomp/libs/video/rsx_vertex_snapshot_copy.h',
        'scripts/fixtures/gpu-vertex-packet.hlsl','scripts/fixtures/gpu-vertex-decode.hlsl')
}
if($ResearchGeometryRzHoist){
    $sourceFiles+=@('scripts/prototype-geometry-rz-leaf.py','scripts/generate-geometry-leaf.py',
        'scripts/fixtures/geometry-leaf-rz-known-active.h','port/ds-ignition/geometry-leaf-registers.json',
        'port/ds-ignition/geometry_leaf_capture.h','tools/ps3recomp/runtime/spu/spu_helpers.h',
        'tools/ps3recomp/runtime/spu/spu_x86_float_mode.h')
}
$sourceHashes=[ordered]@{}
foreach($file in $sourceFiles){
    $source=Join-Path $root $file;$sourceHashes[$file]=(Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant()
    if($ResearchVertexCompute -or $ResearchSpursMemsetReuse -or $ResearchGeometryRzHoist -or $ResearchFrameLineage){
        $target=Join-Path $frozen ('source/'+$file);$null=New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target)
        Copy-Item -LiteralPath $source -Destination $target
        if((Get-FileHash -LiteralPath $target).Hash.ToLowerInvariant() -ne $sourceHashes[$file]){throw 'Frozen research source differs'}
    }
}
if($ResearchVertexCompute){Copy-Item -LiteralPath (Join-Path $build 'rsx_vertex_compute_shader.h') -Destination $frozen}
$geometryHashes=[ordered]@{}
if($ResearchGeometryRzHoist){
    $geometry=Join-Path $build 'generated_geometry_leaf_rz';$to=Join-Path $frozen 'generated_geometry_leaf_rz'
    $null=New-Item -ItemType Directory -Path $to
    foreach($file in @('spu_recomp.c','spu_recomp.h','generation-report.json','geometry-leaf-rz-known-active.h')){
        Copy-Item -LiteralPath (Join-Path $geometry $file) -Destination $to
        $geometryHashes[$file]=(Get-FileHash -LiteralPath (Join-Path $to $file)).Hash.ToLowerInvariant()
    }
    $generation=Get-Content (Join-Path $to 'generation-report.json') -Raw|ConvertFrom-Json
    if($generation.generated_sha256 -ne $geometryHashes['spu_recomp.c'] -or $generation.rz_leaf_prototype.known_active_header_sha256 -ne $geometryHashes['geometry-leaf-rz-known-active.h']){throw 'Frozen generated geometry identity differs'}
}
$manifest=[ordered]@{
    kind='Merged performance preview; not a play release'; name=$Name
    source_thread='01a1caf7-4aa0-7421-915a-2fb847596d27'; build_directory=$build
    executable_sha256=(Get-FileHash -LiteralPath (Join-Path $frozen 'DSIgnitionProbe.exe')).Hash.ToLowerInvariant()
    pdb_sha256=(Get-FileHash -LiteralPath (Join-Path $frozen 'DSIgnitionProbe.pdb')).Hash.ToLowerInvariant()
    cpu_target='avx2-fma'; completed_ls_snapshot=$snapshotOn
    research_only_no_ls_snapshot=[bool]$ResearchNoLsSnapshot
    research_vertex_packet_capture=[bool]$ResearchVertexPacketCapture
    research_vertex_compute=[bool]$ResearchVertexCompute
    research_spurs_memset_reuse=[bool]$ResearchSpursMemsetReuse
    research_geometry_rz_hoist=[bool]$ResearchGeometryRzHoist
    research_frame_lineage=[bool]$ResearchFrameLineage
    research_title_clock_trace=[bool]$ResearchFrameLineage
    research_flip_marker_identity=[bool]$ResearchFrameLineage
    research_fifo_submit_scope=[bool]$ResearchFrameLineage
    research_fifo_kick_wait=[bool]$ResearchFifoKickWait
    research_vertex_fetch_simd=[bool]$ResearchVertexSimd
    research_vertex_packed_simd=[bool]$ResearchVertexPackedSimd
    vertex_simd_compile_command_sha256=if($simdCompileProof){(Get-FileHash $simdCompileProof).Hash.ToLowerInvariant()}else{$null}
    fifo_kick_compile_command_sha256=if($kickCompileProof){(Get-FileHash $kickCompileProof).Hash.ToLowerInvariant()}else{$null}
    title_clock_compile_commands_sha256=if($clockCompileProof){(Get-FileHash $clockCompileProof).Hash.ToLowerInvariant()}else{$null}
    generated_geometry_rz_sha256=$geometryHashes
    build_options=$cache; selected_source_sha256=$sourceHashes
    limitations=@('Gameplay FPS must be measured on this exact EXE; historical 51.78 FPS does not transfer.',
        'Audio listening and full-flow acceptance are pending; this does not change launcher/release.json.')
}
$manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $frozen 'manifest.json') -Encoding utf8
Write-Output ('Frozen merged preview: '+$frozen)
