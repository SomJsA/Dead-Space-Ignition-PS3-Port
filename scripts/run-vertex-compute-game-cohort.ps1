param([Parameter(Mandatory)][ValidateSet('HardwareCrack','TraceRoute','SystemOverride')][string]$Case,
    [Parameter(Mandatory)][ValidateSet('Validate','Takeover','FrameFallback','Control','Runtime','RuntimeClean','ControlClean')][string]$Mode,
    [Parameter(Mandatory)][ValidatePattern('^[a-z]{3}$')][string]$Suffix,
    [Parameter(Mandatory)][string]$OutputDirectory,
    [string]$FrozenBuild='artifacts/vertex-compute-game-avx2-20261113',
    [switch]$UseFrozenExecutable,
    [switch]$FrameLineage,
    [switch]$TitleClockObservation,
    [switch]$TitleDeltaConsumers,
    [string]$TitleDeltaPlan='artifacts/title-delta-consumers-static-20261113-02/live-plan.json',
    [switch]$FlipMarkerIdentity,
    [switch]$FifoSubmitScope,
    [ValidateSet('readprocess','query')][string]$CopyMode='readprocess',
    [ValidateSet('shared','planned','legacy')][string]$PrepareMode='planned',
    [ValidateSet('0','1')][string]$SpuFloatRz='0',
    [ValidateSet('0','1')][string]$VertexSimd='0',
    [ValidateSet(30,60,120)][int]$MaxFps=60,
    [switch]$StackSamples,
    [ValidateRange(5,30)][int]$Seconds=10)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Cohort evidence must stay in artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing cohort evidence is preserved'}
$manifest=Get-Content -LiteralPath (Join-Path $FrozenBuild 'manifest.json') -Raw|ConvertFrom-Json
if([bool]$manifest.research_vertex_packed_simd -ne ($manifest.build_options.PORT_RSX_VERTEX_PACKED_SIMD -in @('ON','True','1'))){throw 'Frozen packed normalization mode differs'}
if($VertexSimd -eq '1' -and (-not $manifest.research_vertex_fetch_simd -or $manifest.build_options.PORT_RSX_VERTEX_SIMD -notin @('ON','True','1'))){throw 'Selective vertex SIMD requires a frozen SSSE3 research build'}
if(-not $manifest.research_vertex_compute -or $manifest.build_options.PORT_RSX_VERTEX_COMPUTE -notin @('ON','True','1')){throw 'Expected an isolated vertex-compute research build'}
$spursMemset=[bool]$manifest.research_spurs_memset_reuse
foreach($key in @('PORT_SPURS_JOB_CONTEXT_REUSE','PORT_SPURS_JOB_REUSE_LS_MEMSET')){
    if(($manifest.build_options.$key -in @('ON','True','1')) -ne $spursMemset){throw ('SPURS build mode differs: '+$key)}
}
if($spursMemset -and -not $manifest.completed_ls_snapshot){throw 'SPURS research requires completed LS snapshots'}
if($manifest.build_options.PORT_SPU_X86_FLOAT_RZ_FORCE -in @('ON','True','1')){throw 'This cohort requires the runtime scoped RZ contract; FORCE builds are excluded'}
if($SpuFloatRz -eq '1' -and $manifest.build_options.PORT_SPU_X86_FLOAT_RZ -notin @('ON','True','1')){throw 'Selected build has no scoped x86 RZ path'}
$geometryHoist=[bool]$manifest.research_geometry_rz_hoist
if(($manifest.build_options.PORT_GEOMETRY_LEAF_RZ_HOIST -in @('ON','True','1')) -ne $geometryHoist){throw 'Geometry hoist build mode differs'}
if($geometryHoist -and $SpuFloatRz -ne '1'){throw 'Geometry hoist game comparisons require the RZ1 baseline'}
$lineageBuild=[bool]$manifest.research_frame_lineage
if(($manifest.build_options.PORT_RSX_FRAME_LINEAGE -in @('ON','True','1')) -ne $lineageBuild){throw 'Frame lineage build mode differs'}
if($FrameLineage -and -not $lineageBuild){throw 'Selected build has no frame lineage observer'}
if($FlipMarkerIdentity -and (-not $FrameLineage -or -not $manifest.research_flip_marker_identity)){throw 'Flip marker identity requires a frozen marker lineage build'}
if($FifoSubmitScope -and (-not $FrameLineage -or -not $FlipMarkerIdentity -or -not $manifest.research_fifo_submit_scope)){throw 'FIFO submit scope requires a frozen submit lineage build'}
$kickWait=[bool]$manifest.research_fifo_kick_wait
if(($manifest.build_options.PORT_RSX_FIFO_KICK_WAIT -in @('ON','True','1')) -ne $kickWait){throw 'FIFO kick build mode differs'}
if($TitleClockObservation -and (-not $FrameLineage -or -not $manifest.research_title_clock_trace)){throw 'Title clock observation requires a frozen title-clock lineage build'}
if($TitleDeltaConsumers -and (-not $TitleClockObservation -or -not(Test-Path -LiteralPath $TitleDeltaPlan))){throw 'Delta consumers require the clock observation and original-bound plan'}
$provenance=$null
if($UseFrozenExecutable){
    $prepared=& ./.venv/Scripts/python.exe scripts/prepare-frozen-research-build.py --frozen-build $FrozenBuild --stage-name ('probe-freeze-'+$manifest.name)
    if($LASTEXITCODE){throw 'Frozen research preparation failed'}
    $provenance=$prepared|ConvertFrom-Json
    $exe=$provenance.executable
}else{
    $exe=Join-Path $manifest.build_directory 'DSIgnitionProbe.exe'
    if((Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant() -ne $manifest.executable_sha256){throw 'Mutable game EXE differs from frozen research build'}
    foreach($entry in $manifest.selected_source_sha256.PSObject.Properties){
        if((Get-FileHash -LiteralPath $entry.Name).Hash.ToLowerInvariant() -ne $entry.Value){throw ('Research source differs: '+$entry.Name)}
    }
}
$prefix=@{HardwareCrack='hc';TraceRoute='tr';SystemOverride='so'}[$Case]
$profile=$prefix+'-stress-'+$MaxFps+'-'+$Suffix+'-20261113'
$null=New-Item -ItemType Directory -Path $output
$env:RSX_FRAME_LINEAGE_PATH=$null
$env:RSX_FRAME_LINEAGE_RUN_ID=$null
if($FrameLineage){
    $env:RSX_FRAME_LINEAGE_PATH=Join-Path $output 'frame-lineage.jsonl'
    $env:RSX_FRAME_LINEAGE_RUN_ID=[Guid]::NewGuid().ToString('N')
}
$titleClockDirectory=''
if($TitleClockObservation){
    $titleClockDirectory=Join-Path $output 'title-clock-observations'
    $null=New-Item -ItemType Directory -Path $titleClockDirectory
    if($TitleDeltaConsumers){Copy-Item -LiteralPath $TitleDeltaPlan -Destination (Join-Path $titleClockDirectory 'consumer-plan.json')}
}
$cleanRenderer=$Mode -in @('RuntimeClean','ControlClean')
$env:RSX_VERTEX_COMPUTE=if($Mode -in @('Control','ControlClean')){'0'}else{'1'}
$env:RSX_VERTEX_COMPUTE_VALIDATE=if($Mode -in @('Control','ControlClean','Runtime','RuntimeClean')){'0'}else{'1'}
$env:RSX_VERTEX_COMPUTE_FORCE_FALLBACK=if($Mode -eq 'FrameFallback'){'1'}else{'0'}
$env:RSX_VERTEX_COMPUTE_FORCE_TAKEOVER=if($Mode -eq 'Takeover'){'1'}else{'0'}
$env:RSX_VERTEX_COMPUTE_COPY_MODE=$CopyMode
$env:RSX_VERTEX_COMPUTE_PREPARE_MODE=$PrepareMode
if($FifoSubmitScope -or $kickWait){$env:GCM_FIFO_KICK='1'}
[ordered]@{case=$Case;mode=$Mode;profile=$profile;executable=$exe;executable_sha256=$manifest.executable_sha256;
    executable_origin=if($UseFrozenExecutable){'owned_frozen_artifact_copy'}else{'mutable_build'};frozen_provenance=$provenance;
    research_geometry_rz_hoist=$geometryHoist;research_frame_lineage=$lineageBuild;
    frame_lineage=[bool]$FrameLineage;frame_lineage_path=$env:RSX_FRAME_LINEAGE_PATH;frame_lineage_run_id=$env:RSX_FRAME_LINEAGE_RUN_ID;
    title_clock_observation=[bool]$TitleClockObservation;title_clock_observation_directory=$titleClockDirectory;
    title_delta_consumers=[bool]$TitleDeltaConsumers;title_delta_plan_sha256=if($TitleDeltaConsumers){(Get-FileHash $TitleDeltaPlan).Hash.ToLowerInvariant()}else{$null};
    flip_marker_identity=[bool]$FlipMarkerIdentity;
    fifo_submit_scope=[bool]$FifoSubmitScope;research_fifo_kick_wait=$kickWait;fifo_kick_env=$env:GCM_FIFO_KICK;
    research_vertex_packed_simd=[bool]$manifest.research_vertex_packed_simd;
    prepare_mode=$PrepareMode;copy_mode=$CopyMode;spu_float_rz=$SpuFloatRz;vertex_simd=$VertexSimd;diagnostic=($lineageBuild -or $Mode -notin @('Control','ControlClean','Runtime','RuntimeClean'));debug_device=(-not $cleanRenderer);max_fps=$MaxFps;
    render_scale=3;measurement_seconds=$Seconds;stack_samples=$StackSamples.IsPresent;performance_validated=$false}|
    ConvertTo-Json|Set-Content (Join-Path $output 'request.json') -Encoding utf8
& ./scripts/fixtures/gameplay-stress-cohort-20261102.ps1 -Case $Case -Profile $profile -MaxFps $MaxFps -RenderScale 3 -Seconds $Seconds `
    -Executable $exe -DiskCache artifacts/vertex-compute-game-shader-cache-20261113 -ShaderPreload -AsyncFileControls -CpuTimeline -GpuTimestamps -FrameGapMs 50 `
    -LookupAddressFilter 1 -InlineAddressFilter 0 -WorkloadCompareCache 1 -MfcLookupCache 1 -DynamicKernel 2 -SpuFloatRz $SpuFloatRz -VertexSimd $VertexSimd -DebugDevice:(-not $cleanRenderer) -StackSamples:$StackSamples -TitleClockObservationDirectory $titleClockDirectory `
    *> (Join-Path $output 'driver.log')
& ./.venv/Scripts/python.exe scripts/archive-vertex-compute-session.py --profile $profile --case $Case --mode $Mode --out (Join-Path $output 'session')
if($LASTEXITCODE){throw 'Vertex compute gameplay diagnostics or archive validation failed'}
& (Join-Path $PSScriptRoot 'validate-vertex-compute-cohort.ps1') -OutputDirectory $output -FrozenBuild $FrozenBuild
if($FlipMarkerIdentity){
    & ./.venv/Scripts/python.exe scripts/analyze-flip-marker-lineage.py --trace (Join-Path $output 'frame-lineage.jsonl') `
        --window-analysis (Join-Path $output 'frame-lineage-analysis.json') --require-complete --out (Join-Path $output 'flip-marker-analysis.json')
    if($LASTEXITCODE){throw 'Exact FIFO marker identity was not established; evidence preserved'}
}
if($FifoSubmitScope){
    & ./.venv/Scripts/python.exe scripts/analyze-fifo-submit-scope.py --trace (Join-Path $output 'frame-lineage.jsonl') `
        --marker-analysis (Join-Path $output 'flip-marker-analysis.json') --out (Join-Path $output 'fifo-submit-analysis.json')
    if($LASTEXITCODE){throw 'FIFO submit/walker identity was not established; evidence preserved'}
}
