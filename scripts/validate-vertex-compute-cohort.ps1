param([Parameter(Mandatory)][string]$OutputDirectory,[Parameter(Mandatory)][string]$FrozenBuild)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Evidence must belong to artifacts'}
foreach($file in @('frame-lineage-analysis.json','rz-mode-validation.json','spurs-mode-validation.json','title-clock-validation.json','packed-mode-validation.json')){
    if(Test-Path -LiteralPath (Join-Path $output $file)){throw 'Existing validation evidence is preserved'}
}
$request=Get-Content (Join-Path $output 'request.json') -Raw|ConvertFrom-Json
$manifest=Get-Content (Join-Path $FrozenBuild 'manifest.json') -Raw|ConvertFrom-Json
$exe=$request.executable
$SpuFloatRz=$request.spu_float_rz
$vertexSimd=if($null -eq $request.vertex_simd){'0'}else{[string]$request.vertex_simd}
$sessionForSimd=Get-Content (Join-Path $output 'session/session.json') -Raw|ConvertFrom-Json
$packedProperty=$sessionForSimd.build_options.PSObject.Properties['PORT_RSX_VERTEX_PACKED_SIMD']
if($null -ne $packedProperty -and [bool]$manifest.research_vertex_packed_simd -ne ($packedProperty.Value -in @('ON','True','1'))){throw 'Actual packed normalization build differs'}
$packedRecord=$null
if($manifest.research_vertex_packed_simd){
    $proofPath=Join-Path $FrozenBuild 'vertex-simd-compile-command.json'
    $proof=Get-Content $proofPath -Raw|ConvertFrom-Json
    if($manifest.build_options.PORT_RSX_VERTEX_PACKED_SIMD -notin @('ON','True','1') -or -not $proof.packed_normalized -or $proof.command -notlike '*-DRSX_VERTEX_PACKED_SIMD=1*' -or
       (Get-FileHash $proofPath).Hash.ToLowerInvariant() -ne $manifest.vertex_simd_compile_command_sha256 -or $sessionForSimd.executable_sha256 -ne $manifest.executable_sha256 -or $sessionForSimd.pdb_sha256 -ne $manifest.pdb_sha256){throw 'Frozen packed normalization binary/compile identity differs'}
    $packedRecord=@{compiled=$true;session_option_present=($null -ne $packedProperty);executable_sha256=$manifest.executable_sha256;
        compile_proof_sha256=$manifest.vertex_simd_compile_command_sha256;setting_source=if($null -ne $packedProperty){'session and frozen actual compile command'}else{'original session field absent; exact frozen binary and actual compile command'};
        runtime_simd=$vertexSimd;performance_validated=$false}
}
if([string]$sessionForSimd.flags.D3D12_VERTEX_SIMD -ne $vertexSimd){throw 'Runtime vertex SIMD request differs'}
if($vertexSimd -eq '1'){
    $runtimeLog=Join-Path $output ('session/session-files/'+[IO.Path]::GetFileName($sessionForSimd.stderr))
    if(-not $manifest.research_vertex_fetch_simd -or -not(Select-String -LiteralPath $runtimeLog -Pattern '^\[VP-FETCH\] startup_requested=1 actual=1$' -Quiet)){throw 'Actual selective SIMD startup was not observed'}
}
$FrameLineage=[bool]$request.frame_lineage
$geometryHoist=[bool]$manifest.research_geometry_rz_hoist
$lineageBuild=[bool]$manifest.research_frame_lineage
$spursMemset=[bool]$manifest.research_spurs_memset_reuse
if($request.title_clock_observation -and -not $manifest.research_title_clock_trace){throw 'Requested title-clock observer was not frozen'}
if($manifest.build_options.PORT_SPU_X86_FLOAT_RZ_FORCE -in @('ON','True','1')){throw 'Scoped RZ validation excludes FORCE builds'}
if(($manifest.build_options.PORT_RSX_FRAME_LINEAGE -in @('ON','True','1')) -ne $lineageBuild){throw 'Frame lineage build mode differs'}
if($FrameLineage -and -not $lineageBuild){throw 'No frame lineage observer'}
if((Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant() -ne $manifest.executable_sha256 -or (Get-FileHash -LiteralPath ([IO.Path]::ChangeExtension($exe,'.pdb'))).Hash.ToLowerInvariant() -ne $manifest.pdb_sha256){throw 'Actual research EXE/PDB identity differs'}
$session=Get-Content (Join-Path $output 'session/session.json') -Raw|ConvertFrom-Json
if($session.executable -ne $exe -or $session.executable_sha256 -ne $manifest.executable_sha256 -or $session.pdb_sha256 -ne $manifest.pdb_sha256){throw 'Actual game executable/PDB differs from the requested research identity'}
if(($session.build_options.PORT_GEOMETRY_LEAF_RZ_HOIST -in @('ON','True','1')) -ne $geometryHoist){throw 'Actual geometry hoist option differs'}
if(($session.build_options.PORT_RSX_FRAME_LINEAGE -in @('ON','True','1')) -ne $lineageBuild){throw 'Actual frame lineage option differs'}
if($FrameLineage){
    if($session.flags.RSX_FRAME_LINEAGE_PATH -ne $request.frame_lineage_path -or $session.flags.RSX_FRAME_LINEAGE_RUN_ID -ne $request.frame_lineage_run_id){throw 'Actual lineage environment differs'}
    $measurements=@(Get-ChildItem -LiteralPath (Join-Path $output 'session/measurement-inputs') -Filter '*measurement-playing.json' -File)
    if($measurements.Count -ne 1){throw 'Expected exactly one playing measurement'}
    & ./.venv/Scripts/python.exe scripts/analyze-frame-lineage.py $request.frame_lineage_path --run-id $request.frame_lineage_run_id --pid $session.pid --measurement $measurements[0].FullName --native-report (Join-Path $output 'session/measurement/report.json') --out (Join-Path $output 'frame-lineage-analysis.json')
    if($LASTEXITCODE){throw 'Frame lineage provenance validation failed'}
}
foreach($key in @('PORT_SPURS_JOB_CONTEXT_REUSE','PORT_SPURS_JOB_REUSE_LS_MEMSET')){
    if(($session.build_options.$key -in @('ON','True','1')) -ne $spursMemset){throw ('Actual SPURS build option differs: '+$key)}
}
$stderr=Join-Path $output ('session/session-files/'+[IO.Path]::GetFileName($session.stderr))
if($session.flags.SPU_FLOAT_RZ -ne $SpuFloatRz){throw 'Actual SPU float request differs'}
$rz=@(Select-String -LiteralPath $stderr -Pattern '^\[spu-x86-rz\] requested=([01]) active=([01]) mxcsr=([0-9A-Fa-f]{8})$')
if(-not $rz.Count){throw 'Actual scoped x86 float mode marker absent'}
foreach($marker in $rz){
    $match=$marker.Matches[0]
    if($match.Groups[1].Value -ne $SpuFloatRz -or $match.Groups[2].Value -ne $SpuFloatRz){throw 'Observed scoped float mode differs'}
    if($SpuFloatRz -eq '1' -and [Convert]::ToUInt32($match.Groups[3].Value,16) -ne 0xFFC0){throw 'Observed SPU RZ control differs'}
}
[ordered]@{requested=$SpuFloatRz;force_build=$false;actual_scope_markers=$rz.Count;
    startup_mxcsr=@($rz|ForEach-Object {$_.Matches[0].Groups[3].Value});
    stderr_sha256=(Get-FileHash -LiteralPath $stderr).Hash.ToLowerInvariant();performance_validated=$false}|
    ConvertTo-Json|Set-Content (Join-Path $output 'rz-mode-validation.json') -Encoding utf8
$markers=@(Select-String -LiteralPath $stderr -Pattern '^\[spurs-job-reuse\] ls_reset=memset snapshot=retained$')
if($spursMemset -and -not $markers.Count){throw 'Actual SPURS memset reset was not observed'}
if(Select-String -LiteralPath $stderr -Pattern '^\[spurs-job-reuse\] ls_reset=discard|^\[spurs-job-reuse\].*snapshot=unsupported' -Quiet){throw 'Unexpected SPURS reset/snapshot mode'}
if(-not $spursMemset -and $markers.Count){throw 'Unexpected SPURS context reuse'}
[ordered]@{context_reuse=$spursMemset;ls_reset=if($spursMemset){'memset'}else{'default_context_clear'};
    completed_ls_snapshot=[bool]$manifest.completed_ls_snapshot;actual_worker_markers=$markers.Count;
    stderr_sha256=(Get-FileHash -LiteralPath $stderr).Hash.ToLowerInvariant();performance_validated=$false}|
    ConvertTo-Json|Set-Content (Join-Path $output 'spurs-mode-validation.json') -Encoding utf8

if($request.title_clock_observation){
    $phases=@()
    foreach($phase in @('before','after')){
        $path=Join-Path $request.title_clock_observation_directory ($phase+'/report.json')
        $record=Get-Content -LiteralPath $path -Raw|ConvertFrom-Json
        if($record.pid -ne $session.pid -or $record.session_stamp -ne $session.stamp -or $record.executable_sha256 -ne $session.executable_sha256 -or $record.run_id -ne $request.frame_lineage_run_id -or $record.guest_writes -or $record.input_generated){throw 'Title object observation identity differs'}
        if($request.title_delta_consumers -and (-not $record.delta_consumers.clock_object_matches_selected -or $record.delta_consumers.guest_writes -or $record.delta_consumers.plan_sha256 -ne $request.title_delta_plan_sha256)){throw 'Live delta consumer object/plan identity differs'}
        $phases+=@{phase=$phase;objects_observed=@($record.objects).Count;report_sha256=(Get-FileHash $path).Hash.ToLowerInvariant()}
    }
    [ordered]@{phases=$phases;performance_validated=$false;unique_game_frames_proven=$false}|
        ConvertTo-Json -Depth 6|Set-Content (Join-Path $output 'title-clock-validation.json')
}
if($packedRecord){$packedRecord|ConvertTo-Json|Set-Content (Join-Path $output 'packed-mode-validation.json')}
Write-Output 'Archived cohort identity, frame lineage, RZ and SPURS modes validated; no game launched'
