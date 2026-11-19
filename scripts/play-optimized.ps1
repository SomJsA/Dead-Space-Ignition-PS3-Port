#requires -Version 7.4
param([switch]$PrepareOnly,[ValidatePattern('^[A-Za-z0-9_-]+$')][string]$SourceProfile='first-win-verified',
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$PlayProfile='',
    [ValidateSet(1,2,3)][int]$RenderScale=1,
    [ValidateSet(30,60)][int]$MaxFps=30,
    [ValidateSet('windowed','borderless','exclusive')][string]$WindowMode='windowed',
    [ValidateSet('auto','keyboard','gamepad')][string]$InputMode='auto',
    [string]$KeyBindingsFile='',
    [switch]$BootToGameplay,
    [ValidatePattern('^optimized-play-release(?:-[A-Za-z0-9_-]+)?$')][string]$ReleaseName='optimized-play-release-v2-20261102')
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
$release=Join-Path $root ('artifacts/'+$ReleaseName)
$manifest=Get-Content -LiteralPath (Join-Path $release 'manifest.json') -Raw | ConvertFrom-Json
$performancePreview=$false
if($manifest.PSObject.Properties.Name -contains 'performance_preview'){$performancePreview=[bool]$manifest.performance_preview}
$exe=Join-Path $release 'DSIgnitionPlay.exe'
if($manifest.kind -ne 'optimized-native-play-test' -or $manifest.executable -ne 'DSIgnitionPlay.exe' -or
   (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant() -ne $manifest.executable_sha256){throw 'Optimized build identity differs; rebuild and verify the play package'}
if($RenderScale -gt 1 -and (-not ($manifest.PSObject.Properties.Name -contains 'native_resolution') -or
    $manifest.native_resolution.max_scale -lt $RenderScale -or
    $manifest.native_resolution.executable_sha256 -cne $manifest.executable_sha256)){
    throw 'This frozen release has no verified native high-resolution renderer'}
if($RenderScale -gt 1){
    $nativeProof=$manifest.native_resolution
    if($nativeProof.validation_file -cne 'native-resolution-validation.json' -or
        (Get-FileHash -LiteralPath (Join-Path $release $nativeProof.validation_file)).Hash.ToLowerInvariant() -cne $nativeProof.validation_sha256){throw 'Native resolution validation identity differs'}
    $proof=Get-Content -LiteralPath (Join-Path $release $nativeProof.validation_file) -Raw|ConvertFrom-Json
    if($proof.executable_sha256 -cne $manifest.executable_sha256 -or $proof.native_resolution.width -ne 3840 -or $proof.native_resolution.height -ne 2160){throw 'Native resolution validation belongs to another build'}
}
if(($KeyBindingsFile -or $WindowMode -ne 'windowed' -or $InputMode -ne 'auto') -and
    (-not ($manifest.PSObject.Properties.Name -contains 'pc_controls') -or $manifest.pc_controls.api_version -ne 1)){
    throw 'This release does not support configurable PC input/window modes'}
if($KeyBindingsFile){$KeyBindingsFile=(Resolve-Path -LiteralPath $KeyBindingsFile -ErrorAction Stop).Path}
if($manifest.dynamic_kernel -notin @(0,2)){throw 'Unselected dynamic kernel mode in play manifest'}
if($manifest.dynamic_kernel -eq 2){
    if($performancePreview){
        if($manifest.performance_preview_audio_scope -cne 'expanded-guarded-kernel-carried-forward-audio-not-revalidated' -or
           $manifest.build_options.PORT_DYNAMIC_KERNEL_HOOK -notin @('True','ON','1')){throw 'Performance preview audio-kernel provenance differs'}
    }else{
        $kernel=$manifest.guarded_kernel
        if($kernel.validation_file -cne 'guarded-kernel-validation.json' -or $kernel.runtime_mode -ne 2 -or
            $manifest.build_options.PORT_DYNAMIC_KERNEL_HOOK -notin @('True','ON','1') -or
            (Get-FileHash -LiteralPath (Join-Path $release $kernel.validation_file)).Hash.ToLowerInvariant() -cne $kernel.validation_sha256){throw 'Guarded kernel validation identity differs'}
        $kernelProof=Get-Content -LiteralPath (Join-Path $release $kernel.validation_file) -Raw|ConvertFrom-Json
        if($kernelProof.kind -cne 'guarded-expanded-kernel-audio-fix-v1' -or $kernelProof.executable_sha256 -cne $manifest.executable_sha256 -or $kernelProof.runtime_mode -ne 2){throw 'Guarded kernel proof belongs to another candidate'}
    }
}
if(-not $PrepareOnly -and @(Get-Process DSIgnitionPlay,DSIgnitionProbe,DSIgnitionRecomp -ErrorAction SilentlyContinue).Count){throw 'A native game is already running; preserve its session'}
$cpuTarget=if($manifest.PSObject.Properties.Name -contains 'cpu_target'){[string]$manifest.cpu_target}else{'avx512'}
$spuFloatRz=if($manifest.PSObject.Properties.Name -contains 'spu_float_rz'){[int]$manifest.spu_float_rz}else{0}
$spuMfcLookupCache=if($manifest.PSObject.Properties.Name -contains 'spu_mfc_lookup_cache'){[int]$manifest.spu_mfc_lookup_cache}else{0}
$geometryExtra=if($performancePreview -and $manifest.PSObject.Properties.Name -contains 'performance_preview_geometry_extra'){[int]$manifest.performance_preview_geometry_extra}else{0}
if($spuFloatRz -notin @(0,1) -or $spuMfcLookupCache -notin @(0,1) -or $geometryExtra -notin @(0,1)){throw 'Unsupported runtime performance flags'}
if($performancePreview){
    if($spuFloatRz -ne 1 -or $manifest.spu_runtime_simd -ne 1 -or
       $manifest.build_options.PORT_SPU_RUNTIME_SIMD -notin @('True','ON','1') -or
       $manifest.build_options.PORT_SPU_X86_FLOAT_RZ -notin @('True','ON','1')){throw 'Performance preview requires the validated runtime SIMD and scoped RZ build'}
}elseif($manifest.build_options.PSObject.Properties.Name -contains 'PORT_SPU_X86_FLOAT_RZ' -and $manifest.build_options.PORT_SPU_X86_FLOAT_RZ -notin @('False','OFF','0')){throw 'Experimental scoped x86 float build is not a selected play release'}
$cpuAvx512Supported=([System.Runtime.Intrinsics.X86.Avx512F]::IsSupported -and
    [System.Runtime.Intrinsics.X86.Avx512F+VL]::IsSupported -and
    [System.Runtime.Intrinsics.X86.Avx512Vbmi]::IsSupported -and
    [System.Runtime.Intrinsics.X86.Avx512Vbmi+VL]::IsSupported)
$cpuCompatibilityNotice=$null
if($cpuTarget -eq 'avx2'){
    if(-not [System.Runtime.Intrinsics.X86.Sse41]::IsSupported -or -not [System.Runtime.Intrinsics.X86.Avx2]::IsSupported -or -not [System.Runtime.Intrinsics.X86.Fma]::IsSupported){throw 'This compatibility preview requires SSE4.1/AVX2/FMA CPU and OS support'}
    $forbidden=@('PORT_SPU_AVX512_RZ','PORT_SPU_VBMI','PS3RECOMP_SPU_INTERP_ADDRESS_INLINE')
    if(-not $performancePreview){$forbidden+=@('PORT_SPU_RUNTIME_SIMD')}
    foreach($key in $forbidden){
        if($manifest.build_options.$key -notin @('False','OFF','0')){throw 'Compatibility manifest does not describe the validated AVX2-only build'}
    }
    if($manifest.cpu_instruction_audit.file -cne 'cpu-isa-audit.json'){throw 'Compatibility instruction audit missing'}
    $isaPath=Join-Path $release 'cpu-isa-audit.json'
    if((Get-FileHash -LiteralPath $isaPath).Hash.ToLowerInvariant() -cne $manifest.cpu_instruction_audit.sha256){throw 'Compatibility instruction audit changed'}
    $isa=Get-Content -LiteralPath $isaPath -Raw | ConvertFrom-Json
    if($isa.executable_sha256 -cne $manifest.executable_sha256 -or $isa.avx512_candidate_count -ne 0 -or $isa.decoded_instructions -lt 100000){throw 'Compatibility instruction audit belongs to another executable'}
    if(-not $cpuAvx512Supported){
        $cpuCompatibilityNotice='未检测到本游戏所需的 AVX-512 支持。将使用 AVX2 兼容版，性能可能有所下降，部分小游戏更明显。'
    }
}elseif($cpuTarget -eq 'avx512'){
    if(-not $cpuAvx512Supported){throw 'This local optimized build requires AVX-512F/VL/VBMI CPU and OS support'}
}else{throw 'Unknown native CPU target'}
$hdd0=Join-Path $root $manifest.hdd0
if(-not(Test-Path -LiteralPath (Join-Path $hdd0 'game/NPUB30269/USRDIR/resource/sumotool/frontend_en.stz'))){throw 'Native Chinese resources are missing from the staged HDD0'}
$nativeFiles=0
if($manifest.PSObject.Properties.Name -contains 'native_resource_hashes'){
    foreach($resource in $manifest.native_resource_hashes){
        $path=Join-Path (Join-Path $hdd0 'game/NPUB30269/USRDIR') $resource.resource
        if((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $resource.sha256){throw "Staged Chinese resource identity differs: $($resource.resource)"}
        ++$nativeFiles
    }
}
$fpCache=if($manifest.PSObject.Properties.Name -contains 'fp_env_cache'){[int]$manifest.fp_env_cache}else{0}
$vertexDecode=if($manifest.PSObject.Properties.Name -contains 'vertex_decode'){[int]$manifest.vertex_decode}else{0}
$vsync=if($manifest.PSObject.Properties.Name -contains 'vsync'){[int]$manifest.vsync}else{1}
$lookupAddressFilter=if($manifest.PSObject.Properties.Name -contains 'spu_lookup_address_filter'){[int]$manifest.spu_lookup_address_filter}else{0}
if($lookupAddressFilter -notin @(0,1)){throw 'Unsupported SPU lookup address filter mode'}
$audioPeakLimiter=0
if($performancePreview -and $manifest.PSObject.Properties.Name -contains 'performance_preview_audio_peak_limiter'){
    if([int]$manifest.performance_preview_audio_peak_limiter -ne 1){throw 'Performance preview audio protection setting differs'}
    $audioPeakLimiter=1
}elseif($manifest.PSObject.Properties.Name -contains 'audio_output_protection'){
    $audioProtection=$manifest.audio_output_protection
    if($audioProtection.enabled -isnot [bool] -or -not $audioProtection.enabled -or
       $audioProtection.lookahead_frames -ne 256 -or $audioProtection.sample_rate -ne 48000 -or
       $audioProtection.ceiling -ne 0.999 -or $audioProtection.release_ms -ne 150 -or
       $audioProtection.stereo_linked -ne $true -or $audioProtection.validation_file -cne 'audio-validation.json'){throw 'Unexpected audio output protection configuration'}
    if((Get-FileHash -LiteralPath (Join-Path $release 'audio-validation.json')).Hash.ToLowerInvariant() -cne $audioProtection.validation_sha256){throw 'Audio output validation differs'}
    $audioPeakLimiter=1
}
$profile=if($PlayProfile){$PlayProfile}elseif($manifest.PSObject.Properties.Name -contains 'play_profile'){[string]$manifest.play_profile}else{'optimized-play'}
if($profile -notmatch '^[A-Za-z0-9_-]+$'){throw 'Invalid independent play profile name'}
if($BootToGameplay -and $profile -notlike 'player-trace-*'){throw 'Automatic gameplay boot requires a new private Trace Route test profile'}
if(-not $PSBoundParameters.ContainsKey('SourceProfile') -and $manifest.PSObject.Properties.Name -contains 'source_profile'){$SourceProfile=[string]$manifest.source_profile}
if($SourceProfile -notmatch '^[A-Za-z0-9_-]+$'){throw 'Invalid native source profile name'}
$movieCues=$null
if($manifest.PSObject.Properties.Name -contains 'movie_cues'){
    $movieCues=$manifest.movie_cues
    if($movieCues.file -notmatch '^[A-Za-z0-9_-]+\.bin$'){throw 'Invalid video cue filename'}
    $cuePath=Join-Path $release $movieCues.file
    if((Get-FileHash -LiteralPath $cuePath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $movieCues.sha256){throw 'Video cue data differs from the frozen preview'}
}
$profileRoot=Join-Path $root "artifacts/profiles/$profile"
$python=Join-Path $root '.venv/Scripts/python.exe'
$env:PYTHONIOENCODING='utf-8'
if(-not(Test-Path -LiteralPath $profileRoot)){
    $snapshot=& $python (Join-Path $PSScriptRoot 'save-checkpoint.py') save --profile $SourceProfile --label optimized-bootstrap | ConvertFrom-Json
    if($LASTEXITCODE){throw 'Could not snapshot the existing native progress'}
    & $python (Join-Path $PSScriptRoot 'save-checkpoint.py') restore --profile $profile --checkpoint $snapshot.checkpoint | Out-Null
    if($LASTEXITCODE){throw 'Could not create the separate optimized-play save profile'}
}
$save=Join-Path $profileRoot 'dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA/PROFILE.DAT'
if(-not(Test-Path -LiteralPath $save) -or (Get-Item -LiteralPath $save).Length -ne 2048){throw 'The independent play profile is incomplete; original saves remain untouched'}
$prepared=[ordered]@{kind='optimized-play-ready';executable=$exe;executable_sha256=$manifest.executable_sha256;
    profile=$profile;profile_sha256=(Get-FileHash -LiteralPath $save -Algorithm SHA256).Hash.ToLowerInvariant();
    hdd0=$hdd0;geometry_mode=$manifest.geometry_mode;max_fps=$MaxFps;logic_speed=1;render_scale=$RenderScale;render_width=(1280*$RenderScale);render_height=(720*$RenderScale);release=$ReleaseName;fp_env_cache=$fpCache;vertex_decode=$vertexDecode;vsync=$vsync;native_files_verified=$nativeFiles}
$prepared['movie_cues_enabled']=($null -ne $movieCues)
$prepared['cpu_target']=$cpuTarget
$prepared['cpu_avx512_supported']=$cpuAvx512Supported
$prepared['cpu_compatibility_notice']=$cpuCompatibilityNotice
$shaderPreload=$null;$shaderCache=$null;$loadingFont=$null
if($manifest.PSObject.Properties.Name -contains 'shader_preload'){
    $shaderPreload=$manifest.shader_preload
    if(-not $shaderPreload.enabled -or $shaderPreload.seed_directory -ne 'shader-cache-seed'){throw 'Invalid shader preload manifest'}
    $seedRoot=Join-Path $release 'shader-cache-seed';$seedFile=Join-Path $seedRoot 'manifest.json'
    if((Get-FileHash $seedFile).Hash.ToLowerInvariant() -ne $shaderPreload.seed_manifest_sha256){throw 'Shader seed manifest differs'}
    $seed=Get-Content $seedFile -Raw | ConvertFrom-Json
    $shaderCache=Join-Path $profileRoot 'shader-cache'
    if(-not(Test-Path -LiteralPath $shaderCache)){$null=New-Item -ItemType Directory -Path $shaderCache}
    foreach($record in $seed.records){
        if($record.file -notmatch '^[a-f0-9]{32}\.rsxc$'){throw 'Invalid shader cache filename'}
        $from=Join-Path $seedRoot $record.file
        if((Get-FileHash $from).Hash.ToLowerInvariant() -ne $record.sha256){throw 'Shader seed file differs'}
        $target=Join-Path $shaderCache $record.file
        if(-not(Test-Path -LiteralPath $target)){Copy-Item -LiteralPath $from -Destination $target}
    }
    if($shaderPreload.PSObject.Properties.Name -contains 'loading_font'){
        if($shaderPreload.loading_font -ne 'loading-swei.ttf'){throw 'Invalid loading font filename'}
        $loadingFont=Join-Path $release $shaderPreload.loading_font
        if((Get-FileHash $loadingFont).Hash.ToLowerInvariant() -ne $shaderPreload.loading_font_sha256){throw 'Loading font differs'}
    }
}
$prepared['shader_preload_enabled']=($null -ne $shaderPreload)
$prepared['audio_peak_limiter_enabled']=($audioPeakLimiter -eq 1)
$prepared['dynamic_kernel_mode']=[int]$manifest.dynamic_kernel
$prepared['performance_preview']=$performancePreview
$prepared['spu_float_rz']=$spuFloatRz
$prepared['spu_mfc_lookup_cache']=$spuMfcLookupCache
$prepared['geometry_extra']=$geometryExtra
if($shaderPreload){$prepared['shader_cache']=$shaderCache;$prepared['shader_seed_count']=$seed.records.Count}
if($movieCues){$prepared['movie_cues_sha256']=$movieCues.sha256;$prepared['movie_cues_timing_approved']=[bool]$movieCues.timing_approved}
Write-ProbeSessionJson (Join-Path $root 'artifacts/optimized-play-ready.json') $prepared
$existing=@(Get-Process DSIgnitionPlay -ErrorAction SilentlyContinue)
if(-not $PrepareOnly -and $existing.Count){Write-Output '优化汉化测试版已经在运行。';return}
$stamp=Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$sessionFile=Join-Path $root 'artifacts/optimized-play-current.json'
$speed=Join-Path $root 'artifacts/optimized-play-speed.txt'
$stdout=Join-Path $root "artifacts/optimized-play-$stamp.stdout.log"
$stderr=Join-Path $root "artifacts/optimized-play-$stamp.stderr.log"
$startupPad=if($BootToGameplay){Join-Path $root "artifacts/play-startup-pad-$stamp.txt"}else{''}
$saved=@{}
$names=@('DSIGN_GEOMETRY_LEAF','DSIGN_GEOMETRY_EXTRA','DSIGN_DYNAMIC_KERNEL','DSIGN_MOVIE_CUE_FILE','DSIGN_MOVIE_CUE_ALLOW_DRAFT','DSIGN_MOVIE_CUE_ALLOW_SYNTHETIC','D3D12_MASK_INPUTS','D3D12_VERTEX_SIMD','D3D12_FP_ENV_CACHE','D3D12_VSYNC','D3D12_MAX_FPS','GCM_SEGMENT_BYTES','PERF')
$names+=@('D3D12_DISK_CACHE','D3D12_SHADER_PRELOAD','D3D12_LOADING_FONT_FILE','D3D12_PRELOAD_DEBUG','D3D12_GPU_TIMESTAMPS','D3D12_FRAME_GAP_MS','D3D12_PRESENT_STATS','D3D12_VERTEX_PLAN','D3D12_VERTEX_PLAN_CHECK')
$names+=@('SPU_LOOKUP_ADDRESS_FILTER','SPU_INTERP_ADDRESS_INLINE','SPU_INTERP_DECODE_CACHE','SPU_DISPATCH_CACHE','SPU_DISPATCH_NEGATIVE_CACHE','SPU_MFC_LOOKUP_CACHE','SPU_FLOAT_RZ')
$names+=@('AUDIO_PEAK_LIMITER','AUDIO_MIX_STATS','AUDIO_RATE','AUDIO_PEAK','AUDIO_WAV','D3D12_IGNITION_SCALE','D3D12_WINDOW_MODE','D3D12_WINDOW_WIDTH','D3D12_WINDOW_HEIGHT','PAD_INPUT_MODE','PAD_BINDINGS_FILE','PAD_FILE_ASYNC')
if($manifest.PSObject.Properties.Name -contains 'renderer_environment'){$names+=@($manifest.renderer_environment)}
$names+=@(Get-ChildItem Env: | Where-Object {$_.Name -match '^(AUDIO_|PAD_|SPU_|SPURS_|DSIGN_|RSX_|GCM_|DRAW_|FP_|VP_|PS3_SAMPLE)|^(D3D12_WINDOW_HIDDEN|PS3_MUTE|D3D12_MASK_INPUTS_CONTROL|D3D12_VERTEX_SIMD|D3D12_VERTEX_SIMD_CONTROL|D3D12_FP_ENV_CACHE|D3D12_FP_ENV_CACHE_CONTROL|D3D12_PACE_STATS)$'} | Select-Object -ExpandProperty Name)
foreach($key in $names | Select-Object -Unique){$saved[$key]=[Environment]::GetEnvironmentVariable($key,'Process')}
try{
    foreach($key in $saved.Keys){Set-NativeProcessEnvironment $key $null}
    $env:DSIGN_GEOMETRY_LEAF=[string]$manifest.geometry_mode
    $env:DSIGN_GEOMETRY_EXTRA=[string]$geometryExtra
    $env:DSIGN_DYNAMIC_KERNEL=[string]$manifest.dynamic_kernel
    $env:D3D12_MASK_INPUTS=[string]$manifest.mask_inputs
    $env:D3D12_VERTEX_SIMD=[string]$vertexDecode;$env:D3D12_FP_ENV_CACHE=[string]$fpCache;$env:D3D12_VSYNC=[string]$vsync
    $env:D3D12_MAX_FPS=[string]$MaxFps;$env:GCM_SEGMENT_BYTES='4194304';$env:PERF='1'
    $env:D3D12_IGNITION_SCALE=[string]$RenderScale
    # Keep the OS window in step with the selected native render size. The
    # backend otherwise falls back to the guest 1280x720 window even when the
    # internal target is 3840x2160.
    $env:D3D12_WINDOW_WIDTH=[string](1280*$RenderScale)
    $env:D3D12_WINDOW_HEIGHT=[string](720*$RenderScale)
    $env:D3D12_WINDOW_MODE=$WindowMode.ToLowerInvariant()
    $env:PAD_INPUT_MODE=$InputMode.ToLowerInvariant()
    if($KeyBindingsFile){$env:PAD_BINDINGS_FILE=$KeyBindingsFile}
    $env:SPU_LOOKUP_ADDRESS_FILTER=[string]$lookupAddressFilter
    $env:AUDIO_PEAK_LIMITER=[string]$audioPeakLimiter
    if($shaderPreload){
        $env:D3D12_DISK_CACHE=$shaderCache;$env:D3D12_SHADER_PRELOAD='1';$env:D3D12_LOADING_FONT_FILE=$loadingFont
        $env:SPU_INTERP_DECODE_CACHE=[string]$manifest.spu_decode_cache
        $env:SPU_DISPATCH_CACHE='1';$env:SPU_DISPATCH_NEGATIVE_CACHE='0'
    }
    $env:SPU_FLOAT_RZ=[string]$spuFloatRz
    $env:SPU_MFC_LOOKUP_CACHE=[string]$spuMfcLookupCache
    if($movieCues){
        $env:DSIGN_MOVIE_CUE_FILE=$cuePath
        $env:DSIGN_MOVIE_CUE_ALLOW_DRAFT=if($movieCues.allow_draft){'1'}else{'0'}
        $env:DSIGN_MOVIE_CUE_ALLOW_SYNTHETIC='0'
    }
    if($PrepareOnly){
        $prepared['renderer_defaults_verified']=(@('FP_FORCE','FP_OFF','VP_OFF','VP_DUMP','D3D12_WINDOW_HIDDEN','PAD_NO_HOST','D3D12_VERTEX_PLAN','D3D12_VERTEX_PLAN_CHECK','D3D12_PRESENT_STATS','SPU_INTERP_ADDRESS_INLINE') | Where-Object {Test-Path -LiteralPath ('Env:'+$_)}).Count -eq 0 -and
            $env:SPU_FLOAT_RZ -eq [string]$spuFloatRz
        $prepared['renderer_environment_keys']=$saved.Count
        $prepared['render_scale_environment_verified']=$env:D3D12_IGNITION_SCALE -eq [string]$RenderScale
        $prepared['window_mode']=$WindowMode
        $prepared['input_mode']=$InputMode
        $prepared['key_bindings_file']=$KeyBindingsFile
        $prepared['lookup_address_filter_environment_verified']=$env:SPU_LOOKUP_ADDRESS_FILTER -eq [string]$lookupAddressFilter
        $prepared['audio_output_environment_verified']=($env:AUDIO_PEAK_LIMITER -eq [string]$audioPeakLimiter -and
            @('AUDIO_MIX_STATS','AUDIO_RATE','AUDIO_PEAK','AUDIO_WAV' | Where-Object {Test-Path -LiteralPath ('Env:'+$_)}).Count -eq 0)
        $prepared['shader_preload_environment_verified']=if($shaderPreload){$env:D3D12_DISK_CACHE -eq $shaderCache -and $env:D3D12_SHADER_PRELOAD -eq '1' -and $env:SPU_INTERP_DECODE_CACHE -eq '1'}else{-not $env:D3D12_DISK_CACHE -and -not $env:D3D12_SHADER_PRELOAD}
        $prepared['movie_cues_environment_verified']=if($movieCues){$env:DSIGN_MOVIE_CUE_FILE -eq $cuePath -and $env:DSIGN_MOVIE_CUE_ALLOW_SYNTHETIC -eq '0'}else{-not $env:DSIGN_MOVIE_CUE_FILE}
        Write-ProbeSessionJson (Join-Path $root 'artifacts/optimized-play-ready.json') $prepared
        $prepared | ConvertTo-Json -Compress
        return
    }
    if($cpuCompatibilityNotice){
        Write-Host $cpuCompatibilityNotice -ForegroundColor Yellow
        Write-Host '3 秒后自动继续，无需确认。'
        Start-Sleep -Seconds 3
    }
    $arguments=@('-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+(Join-Path $PSScriptRoot 'run-port.ps1')+'"'),
        '-Executable',('"'+$exe+'"'),'-Hdd0Root',('"'+$hdd0+'"'),'-GameDataRoot',('"'+$profileRoot+'"'),
        '-Hdd1Root',('"'+(Join-Path $profileRoot 'hdd1')+'"'),'-SpeedFile',('"'+$speed+'"'),'-Speed','1','-MaxFps',[string]$MaxFps,'-PersistentDisplay')
    if($startupPad){$env:PAD_FILE_ASYNC='1';Write-NativePadReport $startupPad '';$arguments+=@('-PadFile',('"'+$startupPad+'"'))}
    $runner=Start-Process -FilePath (Get-Process -Id $PID).Path -ArgumentList $arguments -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
}finally{foreach($key in $saved.Keys){Set-NativeProcessEnvironment $key $saved[$key]}}
$watch=[Diagnostics.Stopwatch]::StartNew();$child=$null
while($watch.Elapsed.TotalSeconds -lt 15 -and -not $runner.HasExited){
    $child=Get-CimInstance Win32_Process -Filter "ParentProcessId=$($runner.Id)" | Where-Object {$_.Name -eq 'DSIgnitionPlay.exe' -and $_.ExecutablePath -eq $exe} | Select-Object -First 1
    if($child){break};Start-Sleep -Milliseconds 100
}
if(-not $child){throw "Game process was not found; inspect $stderr"}
$session=[ordered]@{kind='optimized-native-user-play';stamp=$stamp;pid=$child.ProcessId;launcher=$runner.Id;
    executable=$exe;executable_sha256=$manifest.executable_sha256;profile=$profile;stdout=$stdout;stderr=$stderr;speed=$speed;max_fps=$MaxFps;logic_speed=1;render_scale=$RenderScale;render_width=(1280*$RenderScale);render_height=(720*$RenderScale);audio_peak_limiter=($audioPeakLimiter -eq 1)}
Write-ProbeSessionJson $sessionFile $session
$session['window_mode']=$WindowMode;$session['input_mode']=$InputMode;$session['key_bindings_file']=$KeyBindingsFile
$session['dynamic_kernel_mode']=[int]$manifest.dynamic_kernel
$session['performance_preview']=$performancePreview
$session['spu_float_rz']=$spuFloatRz
$session['spu_mfc_lookup_cache']=$spuMfcLookupCache
$session['geometry_extra']=$geometryExtra
if($KeyBindingsFile){$session['key_bindings_sha256']=(Get-FileHash -LiteralPath $KeyBindingsFile).Hash.ToLowerInvariant()}
if($startupPad){$session['pad']=$startupPad}
$watchArgs=@('-u',('"'+(Join-Path $PSScriptRoot 'watch-native-saves.py')+'"'),'--profile',$profile,
    '--session-stamp',$stamp,'--session-file',('"'+$sessionFile+'"'),'--pid',[string]$child.ProcessId,'--seconds','43200')
$watcher=Start-Process -FilePath $python -ArgumentList $watchArgs -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $root "artifacts/optimized-saves-$stamp.jsonl") -RedirectStandardError (Join-Path $root "artifacts/optimized-saves-$stamp.stderr.log")
$session['save_watcher']=$watcher.Id;Write-ProbeSessionJson $sessionFile $session
if($BootToGameplay){
    try{& (Join-Path $PSScriptRoot 'boot-owned-play.ps1') -SessionFile $sessionFile|Out-Null}
    catch{Write-Warning $_.Exception.Message;$session['boot_error']=$_.Exception.Message;Write-ProbeSessionJson $sessionFile $session}
}
Write-Output "已启动优化汉化测试版：1× 游戏逻辑，$MaxFps 帧上限，渲染分辨率 $($prepared.render_width)×$($prepared.render_height)，使用独立存档并自动备份。"
