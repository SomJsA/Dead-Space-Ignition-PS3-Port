param(
    [ValidatePattern('^optimized-play-release-[A-Za-z0-9_-]+$')][string]$ReleaseName='optimized-play-release-perf4k-o3-geometry-v5-20261105',
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$BuildName='build-release-perf-rz-o3-standard-20261105',
    [string]$PerformanceEvidence='docs/performance/native4k-performance-o3-geometry-20261105.json',
    [string]$IsaAudit='artifacts/perf-o3-geometry-linked-isa-20261105.json',
    [ValidatePattern('^optimized-play-release-[A-Za-z0-9_-]+$')][string]$BaseReleaseName='optimized-play-release-audio-fixed-4k-v2-20261104',
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$PlayProfile='optimized-perf4k-preview',
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$SourceProfile='first-win-verified'
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$release=Join-Path $root ('artifacts/'+$ReleaseName)
if(Test-Path -LiteralPath $release){throw 'Existing performance preview is preserved'}
$build=Join-Path $root ('port/ds-ignition/'+$BuildName)
$baseRelease=Join-Path $root ('artifacts/'+$BaseReleaseName)
$evidencePath=Join-Path $root $PerformanceEvidence
$isaPath=Join-Path $root $IsaAudit
$evidence=Get-Content -LiteralPath $evidencePath -Raw|ConvertFrom-Json
$base=Get-Content -LiteralPath (Join-Path $baseRelease 'manifest.json') -Raw|ConvertFrom-Json
$exe=Join-Path $build 'DSIgnitionProbe.exe'
$pdb=Join-Path $build 'DSIgnitionProbe.pdb'
$exeHash=(Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
$pdbHash=(Get-FileHash -LiteralPath $pdb -Algorithm SHA256).Hash.ToLowerInvariant()
if($evidence.executable_sha256 -cne $exeHash -or $evidence.pdb_sha256 -cne $pdbHash){throw 'Performance evidence belongs to another executable'}
if($evidence.controls.api_version -ne 1 -or $evidence.gameplay.Count -ne 3){throw 'Performance evidence lacks three-game PC/native validation'}
if(-not $evidence.optimization.runtime_o3 -or $evidence.optimization.lto -or
   $evidence.optimization.combined_image2_kernel -or -not $evidence.optimization.standard_expanded_audio_kernel){throw 'Performance evidence does not describe the selected O3 geometry-entry candidate'}
foreach($game in $evidence.gameplay){
    if(-not $game.trials.Count -or $game.total_frame_gaps_over_50ms -gt 1){throw 'Performance evidence exceeds the preview long-frame allowance'}
    $longestGap=0.0
    foreach($trial in $game.trials){foreach($gap in @($trial.frame_gaps)){if($gap.gap_ms -gt $longestGap){$longestGap=[double]$gap.gap_ms}}}
    if($longestGap -gt 100.0){throw 'Performance evidence contains a severe long frame'}
    foreach($trial in $game.trials){
        if($trial.executable_sha256 -cne $exeHash -or $trial.render_scale -ne 3 -or $trial.float_rz_mode -ne '1' -or
           $trial.dynamic_kernel_mode -ne '2' -or $trial.geometry_extra -ne '1' -or $trial.frame_gaps_over_50ms -gt 1){throw 'Performance trial configuration differs'}
        if($trial.native_frames.Count -ne 2){throw 'Performance trial lacks native begin/end frames'}
        foreach($frame in $trial.native_frames){
            $path=Join-Path $root $frame.path
            if($frame.width -ne 3840 -or $frame.height -ne 2160 -or
               (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $frame.sha256){throw 'Native 4K frame identity differs'}
        }
    }
}
$isa=Get-Content -LiteralPath $isaPath -Raw|ConvertFrom-Json
if($isa.executable_sha256 -cne $exeHash -or $isa.avx512_candidate_count -ne 0 -or $isa.decoded_instructions -lt 100000){throw 'ISA audit belongs to another candidate'}
$options=[ordered]@{}
foreach($line in Get-Content -LiteralPath (Join-Path $build 'CMakeCache.txt')){
    if($line -match '^(PORT_[A-Z0-9_]+|PS3RECOMP_SPU_INTERP_ADDRESS_INLINE|CMAKE_BUILD_TYPE):(?:BOOL|STRING|FILEPATH)=(.*)$'){$options[$Matches[1]]=$Matches[2]}
}
foreach($key in @('PORT_SPU_AVX2','PORT_SPU_RUNTIME_SIMD','PORT_SPU_X86_FLOAT_RZ','PORT_DYNAMIC_KERNEL','PORT_DYNAMIC_KERNEL_HOOK','PORT_GEOMETRY_LEAF_REGS','PORT_GEOMETRY_EXTRA_ENTRIES','PORT_PERF_O3','PORT_OPTIMIZE_GUEST')){
    if($options[$key] -notin @('True','ON','1')){throw ('Required performance option is absent: '+$key)}
}
foreach($key in @('PORT_PERF_LTO','PORT_SPU_AVX512_RZ','PORT_SPU_VBMI','PORT_SPU_VBMI_RUNTIME','PORT_SPU_WIDE_REPAIR','PORT_SPU_WORKLOAD_COMPARE_CACHE','PORT_RSX_VERTEX_SIMD','PS3RECOMP_SPU_INTERP_ADDRESS_INLINE')){
    if($options[$key] -notin @('False','OFF','0')){throw ('Rejected performance option is enabled: '+$key)}
}
$null=New-Item -ItemType Directory -Path $release
Copy-Item -LiteralPath $exe -Destination (Join-Path $release 'DSIgnitionPlay.exe')
Copy-Item -LiteralPath $pdb -Destination (Join-Path $release 'DSIgnitionPlay.pdb')
Copy-Item -LiteralPath $evidencePath -Destination (Join-Path $release 'native-resolution-validation.json')
Copy-Item -LiteralPath $isaPath -Destination (Join-Path $release 'cpu-isa-audit.json')
foreach($name in @('shader-cache-seed','loading-swei.ttf','movie-cues.bin')){
    Copy-Item -LiteralPath (Join-Path $baseRelease $name) -Destination (Join-Path $release $name) -Recurse
}
if((Get-FileHash -LiteralPath (Join-Path $release 'DSIgnitionPlay.exe') -Algorithm SHA256).Hash.ToLowerInvariant() -cne $exeHash){throw 'Copied executable differs'}
if((Get-FileHash -LiteralPath (Join-Path $release 'loading-swei.ttf')).Hash.ToLowerInvariant() -cne $base.shader_preload.loading_font_sha256){throw 'Copied loading font differs'}
if((Get-FileHash -LiteralPath (Join-Path $release 'movie-cues.bin')).Hash.ToLowerInvariant() -cne $base.movie_cues.sha256){throw 'Copied movie cue data differs'}
$seedManifest=Join-Path $release 'shader-cache-seed/manifest.json'
if((Get-FileHash -LiteralPath $seedManifest).Hash.ToLowerInvariant() -cne $base.shader_preload.seed_manifest_sha256){throw 'Copied shader seed differs'}
$games=@(foreach($game in $evidence.gameplay){
    [ordered]@{game=$game.name;mean=$game.candidate_mean_fps;minimum_one_second=$game.worst_one_second_bucket;frame_gaps_over_50ms=$game.total_frame_gaps_over_50ms;trials=@($game.trials|ForEach-Object {$_.measurement})}
})
$manifest=[ordered]@{
    kind='optimized-native-play-test';version=$ReleaseName;performance_preview=$true
    performance_preview_audio_scope='expanded-guarded-kernel-carried-forward-audio-not-revalidated'
    performance_preview_audio_peak_limiter=1
    performance_preview_geometry_extra=1
    executable='DSIgnitionPlay.exe';executable_sha256=$exeHash;pdb_sha256=$pdbHash
    source_root_commit=$evidence.source_root_commit;source_sdk_commit=$evidence.source_sdk_commit
    build_options=$options;geometry_mode=180;mask_inputs=0;dynamic_kernel=2;vertex_decode=0;fp_env_cache=1;vsync=0;max_fps=60;logic_speed=1
    hdd0=$base.hdd0;native_resource_hashes=$base.native_resource_hashes;gameplay_measurements=$games
    renderer_environment=$base.renderer_environment;native_scene_review_pending=$false
    scope='Native-4K performance preview. Three real gameplay stages only; cutscenes excluded. Runtime O3, runtime SIMD, scoped SPU float RZ, MFC lookup cache and geometry supplementary entries are enabled. One Trace Route trial contains a single 50.29 ms scheduler interval; no other trial exceeds 50 ms. Audio-fix kernel source is carried from the verified 4K v2 release but audio behavior is not revalidated for this executable. Foreground and user acceptance remain pending.'
    play_profile=$PlayProfile;source_profile=$SourceProfile;spu_lookup_address_filter=1;spu_runtime_simd=1;spu_float_rz=1;spu_mfc_lookup_cache=1;spu_decode_cache=1
    cpu_target='avx2';cpu_instruction_audit=[ordered]@{file='cpu-isa-audit.json';sha256=(Get-FileHash -LiteralPath (Join-Path $release 'cpu-isa-audit.json')).Hash.ToLowerInvariant()}
    native_resolution=[ordered]@{width=3840;height=2160;base_width=1280;base_height=720;max_scale=3;executable_sha256=$exeHash;geometry_rasterization=$true;screen_passes_scaled=$true;validation_file='native-resolution-validation.json';validation_sha256=(Get-FileHash -LiteralPath (Join-Path $release 'native-resolution-validation.json')).Hash.ToLowerInvariant()}
    pc_controls=$evidence.controls
    performance_evidence=[ordered]@{file='native-resolution-validation.json';sha256=(Get-FileHash -LiteralPath (Join-Path $release 'native-resolution-validation.json')).Hash.ToLowerInvariant();original=$PerformanceEvidence}
    geometry_extra=[ordered]@{enabled=$true;entries=$evidence.optimization.geometry_supplementary_entries;manifest=$evidence.optimization.geometry_entry_manifest;manifest_sha256=$evidence.optimization.geometry_entry_manifest_sha256}
    movie_cues=$base.movie_cues;shader_preload=$base.shader_preload
}
$manifest|ConvertTo-Json -Depth 10|Set-Content -LiteralPath (Join-Path $release 'manifest.json') -Encoding utf8
[ordered]@{release=$release;executable_sha256=$exeHash;games=$games;validation_file='native-resolution-validation.json'}|ConvertTo-Json -Depth 6 -Compress
