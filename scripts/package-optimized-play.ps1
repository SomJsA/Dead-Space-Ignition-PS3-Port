# Freeze the validated local candidate without replacing any previous release.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^optimized-play-release-[A-Za-z0-9_-]+$')][string]$ReleaseName,
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$BuildName='build-release-probe',
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$EvidenceName,
    [string]$GameplayEvidence='',
    [string]$CueBuildRoot='',
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$PlayProfile='optimized-play',
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$SourceProfile='first-win-verified',
    [string]$ShaderCacheRoot='',
    [string]$LoadingFontFile='',
    [string]$FrozenBuildManifest='',
    [ValidateSet(0,1)][int]$LookupAddressFilter=0,
    [ValidateSet('avx512','avx2')][string]$CpuTarget='avx2',
    [string]$CpuIsaAudit='',
    [switch]$AudioPeakLimiter,
    [string]$AudioEvidence='',
    [switch]$GuardedKernel,
    [string]$KernelEvidence='',
    [string]$NativeResolutionEvidence=''
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
$build=Join-Path $root ('port/ds-ignition/'+$BuildName)
$release=Join-Path $root ('artifacts/'+$ReleaseName)
$evidence=Join-Path $root ('docs/performance/'+$EvidenceName+'.json')
if((Test-Path -LiteralPath $release) -or (Test-Path -LiteralPath $evidence)){throw 'Existing release/evidence is preserved; choose new names'}
if($ShaderCacheRoot -and $LoadingFontFile -and -not (Test-Path -LiteralPath $LoadingFontFile -PathType Leaf)){throw 'Loading font file missing; validate its real path before packaging'}
$options=[ordered]@{}
foreach($line in Get-Content -LiteralPath (Join-Path $build 'CMakeCache.txt')){
    if($line -match '^(PORT_[A-Z0-9_]+|PS3RECOMP_SPU_INTERP_ADDRESS_INLINE|CMAKE_BUILD_TYPE):(?:BOOL|STRING)=(.*)$'){$options[$Matches[1]]=$Matches[2]}
}
if($options.Contains('PORT_SPU_X86_FLOAT_RZ') -and $options['PORT_SPU_X86_FLOAT_RZ'] -notin @('False','OFF','0')){throw 'Experimental scoped x86 float builds have not been selected for play packaging'}
$requiredOptions=@('PORT_SPU_AVX2','PORT_GEOMETRY_LEAF_REGS','PORT_SPURS_JOB_ENV_CACHE','PORT_SPURS_JOB_DIRECT_STAGE','PORT_PRECISE_GUEST_SLEEP')
if($CpuTarget -eq 'avx512'){$requiredOptions+=@('PORT_SPU_AVX512_RZ','PORT_SPU_VBMI')}
foreach($key in $requiredOptions){
    if($options[$key] -notin @('True','ON','1')){throw "Required candidate option is absent: $key"}
}
if($CpuTarget -eq 'avx2'){
    foreach($key in @('PORT_SPU_AVX512_RZ','PORT_SPU_VBMI','PORT_SPU_RUNTIME_SIMD','PS3RECOMP_SPU_INTERP_ADDRESS_INLINE')){
        if($options[$key] -notin @('False','OFF','0')){throw ('AVX2 preview requires an explicitly disabled build option: '+$key)}
    }
    if(-not $CpuIsaAudit){throw 'AVX2 preview requires the actual linked executable instruction audit'}
}
foreach($key in @('PORT_SPU_VBMI_RUNTIME','PORT_SPU_WIDE_REPAIR','PORT_RSX_VERTEX_SIMD','PORT_SPU_WORKLOAD_COMPARE_CACHE')){
    if($options[$key] -notin @('False','OFF','0')){throw "Unselected experimental option is present: $key"}
}
if($GuardedKernel){
    if(-not $KernelEvidence -or -not $AudioPeakLimiter -or -not $AudioEvidence -or $options['PORT_DYNAMIC_KERNEL'] -notin @('True','ON','1') -or $options['PORT_DYNAMIC_KERNEL_HOOK'] -notin @('True','ON','1')){throw 'Guarded kernel selection requires compiled hook, peak protection and explicit native evidence'}
}elseif($KernelEvidence -or $options['PORT_DYNAMIC_KERNEL_HOOK'] -notin @('False','OFF','0')){throw 'Unselected experimental option is present: PORT_DYNAMIC_KERNEL_HOOK'}
$native=Get-Content -LiteralPath (Join-Path $root 'docs/l10n/continued-workbook-and-staging-verification-20261102.json') -Raw | ConvertFrom-Json
$hdd0='artifacts/l10n-hdd0-full-mt-ui-v5'
foreach($resource in $native.resources){
    $path=Join-Path (Join-Path $root ($hdd0+'/game/NPUB30269/USRDIR')) $resource.resource
    if((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $resource.sha256){throw "Native Chinese resource changed: $($resource.resource)"}
}
$samples=@()
$items=@(@{game='Trace Route';path='artifacts/tr-precise-release-candidate-20261102.json'},@{game='Hardware Crack';path='artifacts/hc-precise-release-candidate-20261102.json'},@{game='System Override';path='artifacts/so-forwarded-precise-ab-20261102-enabled.json'})
$proof=$null
if($GameplayEvidence){
    $proof=Get-Content -LiteralPath $GameplayEvidence -Raw | ConvertFrom-Json
    $gameNames=@{tr='Trace Route';so='System Override';hc='Hardware Crack'}
    $rows=if($proof.PSObject.Properties.Name -contains 'gameplay'){$proof.gameplay}else{$proof.default_disabled_gameplay}
    $items=@(foreach($row in $rows){
        if(-not $gameNames.ContainsKey([string]$row.game)){throw 'Unknown gameplay evidence type'}
        @{game=$gameNames[[string]$row.game];path=[string]$row.measurement}
    })
    if($items.Count -ne 3 -or @($items.game | Select-Object -Unique).Count -ne 3){throw 'Evidence must cover all three minigames'}
}
if($LookupAddressFilter -and (-not $proof -or $proof.spu_lookup_address_filter -ne 1)){throw 'Address-filter release requires explicit validated enabled gameplay evidence'}
foreach($item in $items){
    $measurementPath=if([IO.Path]::IsPathFullyQualified($item.path)){$item.path}else{Join-Path $root $item.path}
    $m=Get-Content -LiteralPath $measurementPath -Raw | ConvertFrom-Json
    if($m.count -lt 15 -or @($m.samples | Where-Object {$_.speed -ne 1}).Count){throw 'Candidate proof lacks nonempty 1x native samples'}
    if($proof -and $m.session.executable_sha256 -ne $proof.executable_sha256){throw 'Gameplay evidence belongs to another Probe binary'}
    if($LookupAddressFilter -and $m.session.flags.SPU_LOOKUP_ADDRESS_FILTER -ne '1'){throw 'Address-filter gameplay used a different runtime mode'}
    $samples+=([ordered]@{game=$item.game;measurement=$item.path;count=$m.count;mean=($m.samples.presents | Measure-Object -Average).Average;median=$m.median;min=$m.min;max=$m.max;probe_sha256=$m.session.executable_sha256})
}
if(@($samples.probe_sha256 | Select-Object -Unique).Count -ne 1){throw 'Candidate game evidence used different binaries'}
$cues=$null
if($CueBuildRoot){
    $CueBuildRoot=[IO.Path]::GetFullPath($CueBuildRoot)
    $cueManifest=Get-Content -LiteralPath (Join-Path $CueBuildRoot 'manifest.json') -Raw | ConvertFrom-Json
    $cueFile=Join-Path $CueBuildRoot 'movie-cues.bin'
    $cueData=[IO.File]::ReadAllBytes($cueFile)
    if((Get-FileHash -LiteralPath $cueFile -Algorithm SHA256).Hash.ToLowerInvariant() -ne $cueManifest.binary_sha256 -or
       [Text.Encoding]::ASCII.GetString($cueData,0,8) -ne 'IGCUE001' -or [BitConverter]::ToUInt32($cueData,28) -ne 1 -or
       [BitConverter]::ToUInt32($cueData,12) -ne $cueManifest.cues.Count){throw 'Only the verified real draft cue set may be packaged; synthetic fixtures are excluded'}
    $cues=[ordered]@{file='movie-cues.bin';sha256=$cueManifest.binary_sha256;count=$cueManifest.cues.Count;allow_draft=$true;timing_approved=$false;synthetic_allowed=$false}
}
$files=@('DSIgnitionPlay.exe','DSIgnitionPlay.pdb');$hashes=@{}
$rendererSource=[IO.File]::ReadAllText((Join-Path $root 'tools/ps3recomp/libs/video/rsx_d3d12_backend.c'))
$rendererEnvironment=@([regex]::Matches($rendererSource,'getenv\s*\(\s*"([A-Z0-9_]+)"') | ForEach-Object {$_.Groups[1].Value} | Sort-Object -Unique)
foreach($name in $files){$hashes[$name]=(Get-FileHash -LiteralPath (Join-Path $build $name) -Algorithm SHA256).Hash.ToLowerInvariant()}
$nativeResolutionProof=$null
if($NativeResolutionEvidence){
    $nativeResolutionProof=Get-Content -LiteralPath $NativeResolutionEvidence -Raw|ConvertFrom-Json
    if($nativeResolutionProof.executable_sha256 -cne $hashes['DSIgnitionPlay.exe'] -or $nativeResolutionProof.native_resolution.width -ne 3840 -or
       $nativeResolutionProof.native_resolution.height -ne 2160 -or $nativeResolutionProof.native_resolution.max_scale -ne 3 -or
       -not $nativeResolutionProof.native_resolution.geometry_rasterization -or $nativeResolutionProof.controls.api_version -ne 1 -or
       $nativeResolutionProof.gameplay.Count -ne 3){throw 'Native resolution evidence belongs to another renderer or lacks PC control validation'}
    foreach($row in $nativeResolutionProof.gameplay){
        if(-not $row.scene_verified -or $row.native_frames.Count -ne 2){throw 'Native resolution requires both accepted final gameplay frames'}
        foreach($frame in $row.native_frames){
            $path=[IO.Path]::GetFullPath($frame.source)
            if(-not $path.StartsWith((Join-Path $root 'artifacts')+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase) -or
               (Get-FileHash -LiteralPath $path).Hash.ToLowerInvariant() -cne $frame.sha256){throw 'Native resolution frame identity differs'}
            $stream=[IO.File]::OpenRead($path)
            try{$header=[byte[]]::new(26);$count=$stream.Read($header,0,26)}finally{$stream.Dispose()}
            if($count -ne 26 -or $header[0] -ne 66 -or $header[1] -ne 77 -or [BitConverter]::ToInt32($header,18) -ne 3840 -or [Math]::Abs([BitConverter]::ToInt32($header,22)) -ne 2160){throw 'Native resolution frame is not an actual 3840x2160 backbuffer'}
        }
    }
}
$kernelValidation=$null
if($GuardedKernel){
    if(-not $GameplayEvidence){throw 'Guarded kernel requires explicit three-game evidence'}
    $kernelValidation=& (Join-Path $PSScriptRoot 'validate-guarded-kernel-release.ps1') -Evidence $KernelEvidence -ExecutableSha256 $hashes['DSIgnitionPlay.exe'] -GameplayEvidence $GameplayEvidence|ConvertFrom-Json
}
$audioProof=$null
if($AudioPeakLimiter){
    if(-not $AudioEvidence){throw 'Peak protection requires native audio validation for this executable'}
    $audioProof=Get-Content -LiteralPath $AudioEvidence -Raw | ConvertFrom-Json
    $audioSource=Get-Content -LiteralPath $audioProof.source -Raw | ConvertFrom-Json
    if($audioProof.audio_peak_limiter -ne 1 -or -not $audioProof.owned_processes_joined -or
       (Get-FileHash -LiteralPath $audioProof.source).Hash.ToLowerInvariant() -cne $audioProof.source_sha256 -or
       $audioSource.session.executable_sha256 -cne $hashes['DSIgnitionPlay.exe']){throw 'Audio proof does not identify this completed enabled executable run'}
    if($audioProof.phases.Count -ne 3 -or
       (@($audioProof.phases.phase | Sort-Object) -join ',') -cne 'dense1,dense2,quiet30'){throw 'Expected quiet and two dense native audio windows'}
    foreach($phase in $audioProof.phases){
        if($phase.pcm_seconds -lt 25 -or $phase.at_full_scale_samples -ne 0 -or $phase.nonfinite_samples -ne 0 -or
           $phase.underruns_logged -ne 0 -or $phase.max_dropped_frames_per_sec -ne 0 -or $phase.rms -lt 0.01 -or
           $phase.peak -gt 0.99901){throw 'Native audio validation has clipping, silence or queue failures'}
        if($phase.phase -like 'dense*' -and ($phase.interior_raw_peak -le 1 -or $phase.native_peak_total_units -lt 30)){throw 'Dense audio validation lacks actual overlapping game sounds and native units'}
    }
}elseif($AudioEvidence){throw 'Audio evidence supplied without selecting output protection'}
$isa=$null
if($CpuTarget -eq 'avx2'){
    $isa=Get-Content -LiteralPath $CpuIsaAudit -Raw | ConvertFrom-Json
    if($isa.executable_sha256 -cne $hashes['DSIgnitionPlay.exe'] -or $isa.avx512_candidate_count -ne 0 -or $isa.decoded_instructions -lt 100000){throw 'Linked AVX2 audit does not match this candidate'}
}
$sourceRoot=(& git -C $root rev-parse HEAD).Trim()
$sourceSdk=(& git -C (Join-Path $root tools/ps3recomp) rev-parse HEAD).Trim()
$frozenIdentity=$null
if($FrozenBuildManifest){
    $frozen=Get-Content -LiteralPath $FrozenBuildManifest -Raw | ConvertFrom-Json
    foreach($extension in @('.exe','.pdb')){
        $records=@($frozen.files | Where-Object {[IO.Path]::GetExtension($_.file) -ceq $extension})
        if($records.Count -ne 1 -or $records[0].sha256 -cne $hashes[('DSIgnitionPlay'+$extension)]){throw 'Frozen build executable/PDB identity differs'}
    }
    $cacheRecord=@($frozen.files | Where-Object file -CEQ 'CMakeCache.txt')
    if($cacheRecord.Count -ne 1 -or (Get-FileHash -LiteralPath (Join-Path $build 'CMakeCache.txt')).Hash.ToLowerInvariant() -cne $cacheRecord[0].sha256){throw 'Frozen build options identity differs'}
    if($frozen.root_before -notmatch '^[a-f0-9]{40}$' -or $frozen.sdk_commit -notmatch '^[a-f0-9]{40}$'){throw 'Frozen build source commits missing'}
    $sourceRoot=$frozen.root_before;$sourceSdk=$frozen.sdk_commit
    $frozenIdentity=[ordered]@{file=[IO.Path]::GetFullPath($FrozenBuildManifest);sha256=(Get-FileHash -LiteralPath $FrozenBuildManifest).Hash.ToLowerInvariant();source_hashes=$frozen.sources}
}
New-Item -ItemType Directory -Path $release | Out-Null
foreach($name in $files){
    Copy-Item -LiteralPath (Join-Path $build $name) -Destination (Join-Path $release $name)
    if((Get-FileHash -LiteralPath (Join-Path $release $name) -Algorithm SHA256).Hash.ToLowerInvariant() -ne $hashes[$name] -or
       (Get-FileHash -LiteralPath (Join-Path $build $name) -Algorithm SHA256).Hash.ToLowerInvariant() -ne $hashes[$name]){throw 'Binary changed while freezing the release'}
}
if($isa){Copy-Item -LiteralPath $CpuIsaAudit -Destination (Join-Path $release 'cpu-isa-audit.json')}
$manifest=[ordered]@{kind='optimized-native-play-test';version=$ReleaseName;executable='DSIgnitionPlay.exe';executable_sha256=$hashes['DSIgnitionPlay.exe'];pdb_sha256=$hashes['DSIgnitionPlay.pdb'];
    source_root_commit=$sourceRoot;source_sdk_commit=$sourceSdk;build_options=$options;
    geometry_mode=180;mask_inputs=0;dynamic_kernel=$(if($GuardedKernel){2}else{0});vertex_decode=0;fp_env_cache=1;vsync=0;max_fps=30;logic_speed=1;hdd0=$hdd0;native_resource_hashes=$native.resources;
    gameplay_measurements=$samples;renderer_environment=$rendererEnvironment;native_scene_review_pending=$true;scope='Windowed optimized Chinese test build. 1x logic cap30, separate native save profile and owner-bound backups. New frames numerically checked; manual/foreground validation pending. Previous release retained.'}
$manifest['play_profile']=$PlayProfile;$manifest['source_profile']=$SourceProfile
$manifest['spu_lookup_address_filter']=$LookupAddressFilter
if($frozenIdentity){$manifest['frozen_build_identity']=$frozenIdentity;$manifest['renderer_environment_source']='Current source superset for environment sanitization; not an assertion that every key exists in the older frozen executable'}
if($proof){$manifest['gameplay_evidence']=[IO.Path]::GetFullPath($GameplayEvidence)}
if($cues){
    Copy-Item -LiteralPath $cueFile -Destination (Join-Path $release $cues.file)
    if((Get-FileHash -LiteralPath (Join-Path $release $cues.file) -Algorithm SHA256).Hash.ToLowerInvariant() -ne $cues.sha256){throw 'Frozen video cue copy differs'}
    $manifest['movie_cues']=$cues
    $manifest['scope']='Optional video machine-translation preview: native TEXT Chinese plus ten supplementary video draft labels. 1x cap30 and independent native saves. Timing and foreground/manual acceptance pending; original V2 retained.'
}
if($ShaderCacheRoot){
    $seed=Get-Content -LiteralPath (Join-Path $ShaderCacheRoot 'manifest.json') -Raw | ConvertFrom-Json
    if($seed.kind -ne 'verified local shader preload seed' -or $seed.shaders -lt 1 -or $seed.psos -lt 1){throw 'Validated shader seed is required'}
    $seedDest=Join-Path $release 'shader-cache-seed';$null=New-Item -ItemType Directory -Path $seedDest
    foreach($record in $seed.records){
        if($record.file -notmatch '^[a-f0-9]{32}\.rsxc$'){throw 'Invalid cache seed filename'}
        $source=Join-Path $ShaderCacheRoot $record.file
        if((Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant() -ne $record.sha256){throw 'Cache seed differs'}
        Copy-Item -LiteralPath $source -Destination (Join-Path $seedDest $record.file)
    }
    Copy-Item -LiteralPath (Join-Path $ShaderCacheRoot 'manifest.json') -Destination (Join-Path $seedDest 'manifest.json')
    $preload=[ordered]@{enabled=$true;seed_directory='shader-cache-seed';seed_manifest_sha256=(Get-FileHash (Join-Path $seedDest 'manifest.json')).Hash.ToLowerInvariant();shaders=$seed.shaders;psos=$seed.psos;coverage=$seed.coverage}
    if($LoadingFontFile){
        Copy-Item -LiteralPath $LoadingFontFile -Destination (Join-Path $release 'loading-swei.ttf')
        $preload.loading_font='loading-swei.ttf';$preload.loading_font_sha256=(Get-FileHash (Join-Path $release 'loading-swei.ttf')).Hash.ToLowerInvariant()
    }
    $manifest['shader_preload']=$preload;$manifest['spu_decode_cache']=1
    $manifest['scope']='Optional startup shader-loading preview. Known shader and pipeline objects prepared before gameplay, Swei Chinese progress, 1x cap30, separate saves. Occasional non-compilation stalls and foreground visual acceptance remain unresolved.'
    if($cues){$manifest['scope']='Optional combined Chinese video-label and startup shader-loading preview. Ten draft labels with interval coverage extended from per-frame OCR; known shaders/pipelines preloaded, 1x cap30 and independent saves. Timing boundaries, foreground acceptance and occasional non-compilation stalls remain unresolved.'}
}
$manifest['cpu_target']=$CpuTarget
if($isa){
    $manifest['cpu_instruction_audit']=[ordered]@{file='cpu-isa-audit.json';sha256=(Get-FileHash -LiteralPath (Join-Path $release 'cpu-isa-audit.json')).Hash.ToLowerInvariant()}
    $manifest['scope']='Optional AVX2/FMA compatibility preview, 1x/cap30 and independent saves. Existing Chinese text, video-label draft and shader loading are retained. Tested on the current host through the AVX2 path; i3-12100/RTX2060 performance and long foreground play are not validated.'
}
if($audioProof){
    Copy-Item -LiteralPath $AudioEvidence -Destination (Join-Path $release 'audio-validation.json')
    $manifest['audio_output_protection']=[ordered]@{enabled=$true;lookahead_frames=256;sample_rate=48000;ceiling=0.999;release_ms=150;stereo_linked=$true;
        validation_file='audio-validation.json';validation_sha256=(Get-FileHash -LiteralPath (Join-Path $release 'audio-validation.json')).Hash.ToLowerInvariant();
        scope='Native dense-spawn hard clipping removed in captured windows. Quiet signal unity tested. Adds 5.333 ms output delay; subjective listening and whole-campaign audio acceptance pending.'}
}
if($kernelValidation){
    Copy-Item -LiteralPath $KernelEvidence -Destination (Join-Path $release $kernelValidation.validation_file)
    if((Get-FileHash -LiteralPath (Join-Path $release $kernelValidation.validation_file)).Hash.ToLowerInvariant() -cne $kernelValidation.validation_sha256){throw 'Kernel validation copy differs'}
    $manifest['guarded_kernel']=$kernelValidation
}
if($nativeResolutionProof){
    Copy-Item -LiteralPath $NativeResolutionEvidence -Destination (Join-Path $release 'native-resolution-validation.json')
    $resolution=$nativeResolutionProof.native_resolution
    $resolution|Add-Member validation_file 'native-resolution-validation.json' -Force
    $resolution|Add-Member validation_sha256 (Get-FileHash -LiteralPath (Join-Path $release 'native-resolution-validation.json')).Hash.ToLowerInvariant() -Force
    $manifest['native_resolution']=$resolution;$manifest['pc_controls']=$nativeResolutionProof.controls
    $manifest['native_scene_review_pending']=$false
}
Write-ProbeSessionJson (Join-Path $release manifest.json) $manifest
Write-ProbeSessionJson $evidence $manifest
[ordered]@{release=$release;evidence=$evidence;sha256=$manifest.executable_sha256;resources=$native.resources.Count;gameplay=$samples} | ConvertTo-Json -Depth 4 -Compress
