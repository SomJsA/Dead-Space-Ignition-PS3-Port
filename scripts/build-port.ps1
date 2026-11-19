param(
    [int]$Parallel = 6,
    [switch]$Reconfigure,
    [switch]$ProfileRuntime,
    [switch]$OptimizeGuest,
    [switch]$SpuAvx2,
    [switch]$SpuAvx512Rz,
    [switch]$GeometryLeafRegisters,
    [switch]$SpuRuntimeSimd,
    [switch]$SpuLsSimd,
    [switch]$SpuX86FloatRz,
    [switch]$SpuX86FloatRzForce,
    [switch]$SpuShufbHostOrder,
    [switch]$GeometryLeafRzHoist,
    [switch]$PerfO3,
    [switch]$PerfLto,
    [switch]$PerfPgoGenerate,
    [switch]$PerfPgoUse,
    [switch]$PerfPgoUsePpu,
    [string]$PerfPgoProfile='',
    [switch]$PerfNativeArch,
    [ValidatePattern('^[A-Za-z0-9._+-]*$')][string]$PerfMarch='',
    [switch]$DisablePpuProfiling,
    [switch]$SpuVbmi,
    [switch]$SpuVbmiRuntime,
    [switch]$SpuWideRepair,
    [switch]$SpursJobEnvCache,
    [switch]$SpursJobDirectStage,
    [switch]$DisableSpursJobLsSnapshot,
    [switch]$SpursJobContextReuse,
    [switch]$SpursJobReuseLsMemset,
    [switch]$SpuWorkloadCompareCache,
    [switch]$SpuWorkloadCompareCacheForce,
    [switch]$SpuInterpAddressInline,
    [switch]$SpuInterpStatsDiagnostic,
    [switch]$SpuInterpDecodeCacheForce,
    [switch]$SpuMfcLookupCacheForce,
    [switch]$PreciseGuestSleep,
    [switch]$RsxVertexSimd,
    [switch]$RsxVertexPackedSimd,
    [switch]$VertexPacketCapture,
    [switch]$VertexCompute,
    [switch]$FrameLineage,
    [switch]$FifoKickWait,
    [switch]$DynamicKernel,
    [switch]$DynamicKernelHook,
    [string]$DynamicKernelManifest='',
    [string]$DynamicKernelSnapshot='',
    [switch]$GuestObjectsOnly,
    [ValidatePattern('^[A-Za-z0-9_-]*$')][string]$OutputName='',
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$BuildName='build',
    [ValidateSet('','Debug','Release','RelWithDebInfo')][string]$Configuration=''
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$project = Join-Path $root "port\ds-ignition"
$build = Join-Path $project $BuildName
$spuDir = Join-Path $project "spu\lifted"
$logDir = Join-Path $root "artifacts"
$logSuffix=if($BuildName -eq 'build'){''}else{'-'+$BuildName}
$configureLog = Join-Path $logDir "ds-ignition-configure$logSuffix.log"
$buildLog = Join-Path $logDir "ds-ignition-build$logSuffix.log"

$vswhere = "C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path -LiteralPath $vswhere)) {
    throw "vswhere not found: $vswhere"
}
$vsPath = (& $vswhere -latest -products * `
    -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 `
    -property installationPath).Trim()
if (-not $vsPath) {
    throw "Visual Studio C++ tools not found"
}

$devShell = Join-Path $vsPath "Common7\Tools\Launch-VsDevShell.ps1"
$ninjaCandidates = @(
    (Join-Path $vsPath "Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe"),
    "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe"
)
$cmakeCandidates = @(
    (Get-Command cmake -ErrorAction SilentlyContinue).Source,
    (Join-Path $vsPath "Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe")
)
$clangCandidates = @(
    (Join-Path $env:LOCALAPPDATA "Programs\LLVM\bin\clang-cl.exe"),
    "C:\Program Files\LLVM\bin\clang-cl.exe",
    (Join-Path $vsPath "VC\Tools\Llvm\x64\bin\clang-cl.exe")
)
# A managed shell can have a different LOCALAPPDATA/PATH from the user who
# configured this build. Reuse its recorded compiler before declaring it absent.
$existingCache=Join-Path $build 'CMakeCache.txt'
if(Test-Path -LiteralPath $existingCache){
    $recordedCompiler=Get-Content -LiteralPath $existingCache | Where-Object {$_ -match '^CMAKE_C_COMPILER:[^=]+='} | Select-Object -First 1
    if($recordedCompiler){$clangCandidates=@(($recordedCompiler -split '=',2)[1])+$clangCandidates}
}

function Find-Existing {
    param([string[]]$Candidates)
    foreach ($candidate in $Candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) { return $candidate }
    }
    return $null
}

# Windows PowerShell 5.1 runs on .NET Framework, which does not expose
# System.Runtime.Intrinsics.X86.*.  Keep the feature guard when the CLR knows
# about the intrinsic, but do not make an otherwise valid CMake/clang build
# fail before configuration just because the probe type is unavailable.
function Test-IntrinsicSupported([string]$TypeName) {
    $type=$TypeName -as [type]
    if($null -eq $type){return $null}
    $property=$type.GetProperty('IsSupported',[Reflection.BindingFlags]::Public -bor [Reflection.BindingFlags]::Static)
    if($null -eq $property){return $null}
    return [bool]$property.GetValue($null,$null)
}
function Assert-Intrinsics([string]$Feature,[string[]]$Types) {
    $unknown=$false
    foreach($type in $Types){
        $supported=Test-IntrinsicSupported $type
        if($null -eq $supported){$unknown=$true}
        elseif(-not $supported){throw "This host does not support $Feature"}
    }
    if($unknown){Write-Warning "CLR cannot report $Feature on this PowerShell host; CMake/clang will validate the selected target"}
}

$ninja = Find-Existing $ninjaCandidates
$cmake = Find-Existing $cmakeCandidates
$clang = Find-Existing $clangCandidates

foreach ($path in @($clang, $ninja, $cmake, $devShell)) {
    if (-not $path -or -not (Test-Path -LiteralPath $path)) {
        throw "Required build tool not found: $path"
    }
}

& $devShell -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$env:PATH = "$(Split-Path -Parent $clang);$(Split-Path -Parent $ninja);$(Split-Path -Parent $cmake);$env:PATH"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

$explicitConfigure=$false
foreach($key in @('ProfileRuntime','OptimizeGuest','SpuAvx2','SpuAvx512Rz','GeometryLeafRegisters','SpuRuntimeSimd','SpuLsSimd','SpuX86FloatRz','SpuX86FloatRzForce','SpuShufbHostOrder','GeometryLeafRzHoist','PerfO3','PerfLto','PerfPgoGenerate','PerfPgoUse','PerfPgoUsePpu','PerfPgoProfile','PerfNativeArch','PerfMarch','DisablePpuProfiling','SpuVbmi','SpuVbmiRuntime','SpuWideRepair','SpursJobEnvCache','SpursJobDirectStage','DisableSpursJobLsSnapshot','SpursJobContextReuse','SpuWorkloadCompareCache','SpuWorkloadCompareCacheForce','SpuInterpAddressInline','SpuInterpStatsDiagnostic','SpuInterpDecodeCacheForce','SpuMfcLookupCacheForce','PreciseGuestSleep','RsxVertexSimd','DynamicKernel','DynamicKernelHook','DynamicKernelManifest','DynamicKernelSnapshot')){
    if($PSBoundParameters.ContainsKey($key)){$explicitConfigure=$true}
}
if($PSBoundParameters.ContainsKey('VertexPacketCapture')){$explicitConfigure=$true}
if($PSBoundParameters.ContainsKey('VertexCompute')){$explicitConfigure=$true}
if($PSBoundParameters.ContainsKey('SpursJobReuseLsMemset')){$explicitConfigure=$true}
if ($Reconfigure -or $OutputName -or $Configuration -or $explicitConfigure -or -not (Test-Path -LiteralPath (Join-Path $build "build.ninja"))) {
    $spuArgs = @()
    if ($OutputName) { $spuArgs += "-DPORT_EXECUTABLE_NAME=$OutputName" }
    if ($Configuration) { $spuArgs += "-DCMAKE_BUILD_TYPE=$Configuration" }
    if ($PSBoundParameters.ContainsKey("ProfileRuntime")) {
        $spuArgs += "-DPORT_PROFILE_RUNTIME=$($ProfileRuntime.IsPresent)"
    }
    if ($PSBoundParameters.ContainsKey("OptimizeGuest")) {
        $spuArgs += "-DPORT_OPTIMIZE_GUEST=$($OptimizeGuest.IsPresent)"
    }
    if ($PSBoundParameters.ContainsKey("SpuAvx2")) {
        if($SpuAvx2){Assert-Intrinsics 'AVX2' @('System.Runtime.Intrinsics.X86.Avx2')}
        $spuArgs += "-DPORT_SPU_AVX2=$($SpuAvx2.IsPresent)"
    }
    if ($PSBoundParameters.ContainsKey("SpuAvx512Rz")) {
        if($SpuAvx512Rz){Assert-Intrinsics 'AVX-512F/VL' @('System.Runtime.Intrinsics.X86.Avx512F','System.Runtime.Intrinsics.X86.Avx512F+VL')}
        $spuArgs += "-DPORT_SPU_AVX512_RZ=$($SpuAvx512Rz.IsPresent)"
    }
    if ($PSBoundParameters.ContainsKey("GeometryLeafRegisters")) {
        $spuArgs += "-DPORT_GEOMETRY_LEAF_REGS=$($GeometryLeafRegisters.IsPresent)"
    }
    if ($PSBoundParameters.ContainsKey("SpuRuntimeSimd")) {
        $spuArgs += "-DPORT_SPU_RUNTIME_SIMD=$($SpuRuntimeSimd.IsPresent)"
    }
    if ($PSBoundParameters.ContainsKey("SpuLsSimd")) {
        $spuArgs += "-DPORT_SPU_LS_SIMD=$($SpuLsSimd.IsPresent)"
    }
    if ($PSBoundParameters.ContainsKey("SpuX86FloatRz")) {
        $spuArgs += "-DPORT_SPU_X86_FLOAT_RZ=$($SpuX86FloatRz.IsPresent)"
    }
    if ($PSBoundParameters.ContainsKey("SpuX86FloatRzForce")) {
        $spuArgs += "-DPORT_SPU_X86_FLOAT_RZ_FORCE=$($SpuX86FloatRzForce.IsPresent)"
    }
    if ($PSBoundParameters.ContainsKey('SpuShufbHostOrder')) {$spuArgs += "-DPORT_SPU_SHUFB_HOST_ORDER=$($SpuShufbHostOrder.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('GeometryLeafRzHoist')) {$spuArgs += "-DPORT_GEOMETRY_LEAF_RZ_HOIST=$($GeometryLeafRzHoist.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('FrameLineage')) {$spuArgs += "-DPORT_RSX_FRAME_LINEAGE=$($FrameLineage.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('FifoKickWait')) {$spuArgs += "-DPORT_RSX_FIFO_KICK_WAIT=$($FifoKickWait.IsPresent)"}
    if ($PSBoundParameters.ContainsKey("PerfO3")) {$spuArgs += "-DPORT_PERF_O3=$($PerfO3.IsPresent)"}
    if ($PSBoundParameters.ContainsKey("PerfLto")) {$spuArgs += "-DPORT_PERF_LTO=$($PerfLto.IsPresent)"}
    if ($PSBoundParameters.ContainsKey("PerfPgoGenerate")) {$spuArgs += "-DPORT_PERF_PGO_GENERATE=$($PerfPgoGenerate.IsPresent)"}
    if ($PSBoundParameters.ContainsKey("PerfPgoUse")) {$spuArgs += "-DPORT_PERF_PGO_USE=$($PerfPgoUse.IsPresent)"}
    if ($PSBoundParameters.ContainsKey("PerfPgoUsePpu")) {$spuArgs += "-DPORT_PERF_PGO_USE_PPU=$($PerfPgoUsePpu.IsPresent)"}
    if ($PerfPgoProfile) {$spuArgs += "-DPORT_PERF_PGO_PROFILE=$((Resolve-Path -LiteralPath $PerfPgoProfile -ErrorAction Stop).Path)"}
    if ($PSBoundParameters.ContainsKey("PerfNativeArch")) {$spuArgs += "-DPORT_PERF_NATIVE_ARCH=$($PerfNativeArch.IsPresent)"}
    if ($PerfMarch) {$spuArgs += "-DPORT_PERF_MARCH=$PerfMarch"}
    if ($PSBoundParameters.ContainsKey("DisablePpuProfiling")) {$spuArgs += "-DPORT_PPU_PROFILING=$((-$DisablePpuProfiling.IsPresent))"}
    if ($PSBoundParameters.ContainsKey('SpuVbmi')) {
        if($SpuVbmi){Assert-Intrinsics 'AVX-512VBMI/VL' @('System.Runtime.Intrinsics.X86.Avx512Vbmi','System.Runtime.Intrinsics.X86.Avx512Vbmi+VL')}
        $spuArgs += "-DPORT_SPU_VBMI=$($SpuVbmi.IsPresent)"
    }
    if ($PSBoundParameters.ContainsKey('SpuVbmiRuntime')) {$spuArgs += "-DPORT_SPU_VBMI_RUNTIME=$($SpuVbmiRuntime.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('SpuWideRepair')) {$spuArgs += "-DPORT_SPU_WIDE_REPAIR=$($SpuWideRepair.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('SpursJobEnvCache')) {$spuArgs += "-DPORT_SPURS_JOB_ENV_CACHE=$($SpursJobEnvCache.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('SpursJobDirectStage')) {$spuArgs += "-DPORT_SPURS_JOB_DIRECT_STAGE=$($SpursJobDirectStage.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('DisableSpursJobLsSnapshot')) {$spuArgs += "-DPORT_SPURS_JOB_LS_SNAPSHOT=$((-not $DisableSpursJobLsSnapshot.IsPresent))"}
    if ($PSBoundParameters.ContainsKey('SpursJobContextReuse')) {$spuArgs += "-DPORT_SPURS_JOB_CONTEXT_REUSE=$($SpursJobContextReuse.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('SpursJobReuseLsMemset')) {$spuArgs += "-DPORT_SPURS_JOB_REUSE_LS_MEMSET=$($SpursJobReuseLsMemset.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('SpuWorkloadCompareCache')) {$spuArgs += "-DPORT_SPU_WORKLOAD_COMPARE_CACHE=$($SpuWorkloadCompareCache.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('SpuWorkloadCompareCacheForce')) {$spuArgs += "-DPORT_SPU_WORKLOAD_COMPARE_CACHE_FORCE=$($SpuWorkloadCompareCacheForce.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('SpuInterpAddressInline')) {$spuArgs += "-DPS3RECOMP_SPU_INTERP_ADDRESS_INLINE=$($SpuInterpAddressInline.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('SpuInterpStatsDiagnostic')) {$spuArgs += "-DPS3RECOMP_SPU_INTERP_STATS_DIAGNOSTIC=$($SpuInterpStatsDiagnostic.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('SpuInterpDecodeCacheForce')) {$spuArgs += "-DPS3RECOMP_SPU_INTERP_DECODE_CACHE_FORCE=$($SpuInterpDecodeCacheForce.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('SpuMfcLookupCacheForce')) {$spuArgs += "-DPS3RECOMP_SPU_MFC_LOOKUP_CACHE_FORCE=$($SpuMfcLookupCacheForce.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('PreciseGuestSleep')) {$spuArgs += "-DPORT_PRECISE_GUEST_SLEEP=$($PreciseGuestSleep.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('RsxVertexSimd')) {
        if($RsxVertexSimd){Assert-Intrinsics 'SSSE3' @('System.Runtime.Intrinsics.X86.Ssse3')}
        $spuArgs += "-DPORT_RSX_VERTEX_SIMD=$($RsxVertexSimd.IsPresent)"
        $spuArgs += "-DPORT_RSX_VERTEX_PACKED_SIMD=$($RsxVertexPackedSimd.IsPresent)"
    }
    if ($PSBoundParameters.ContainsKey('VertexPacketCapture')) {$spuArgs += "-DPORT_RSX_PACKET_CAPTURE=$($VertexPacketCapture.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('VertexCompute')) {$spuArgs += "-DPORT_RSX_VERTEX_COMPUTE=$($VertexCompute.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('DynamicKernel')) {$spuArgs += "-DPORT_DYNAMIC_KERNEL=$($DynamicKernel.IsPresent)"}
    if ($PSBoundParameters.ContainsKey('DynamicKernelHook')) {$spuArgs += "-DPORT_DYNAMIC_KERNEL_HOOK=$($DynamicKernelHook.IsPresent)"}
    if ($DynamicKernelManifest) {$spuArgs += "-DPORT_DYNAMIC_KERNEL_MANIFEST=$((Resolve-Path -LiteralPath $DynamicKernelManifest -ErrorAction Stop).Path)"}
    if ($DynamicKernelSnapshot) {$spuArgs += "-DPORT_DYNAMIC_KERNEL_SNAPSHOT=$((Resolve-Path -LiteralPath $DynamicKernelSnapshot -ErrorAction Stop).Path)"}
    if (Test-Path -LiteralPath (Join-Path $spuDir "spu_workloads.c")) {
        $spuArgs += @("-DPORT_ENABLE_SPU=ON", "-DSPU_DIR=$spuDir")
    }
    & $cmake -S $project -B $build -G Ninja `
        "-DCMAKE_C_COMPILER=$clang" `
        "-DCMAKE_CXX_COMPILER=$clang" `
        "-DCMAKE_MAKE_PROGRAM=$ninja" `
        "-DPS3RECOMP_DIR=$(Join-Path $root 'tools\ps3recomp')" `
        "-DRECOMP_DIR=$(Join-Path $project 'recompiled')" `
        @spuArgs *> $configureLog
    Get-Content $configureLog -Tail 40
    if ($LASTEXITCODE -ne 0) {
        throw "CMake configure failed with exit code $LASTEXITCODE"
    }
}

$targets = @()
if ($GuestObjectsOnly) {
    $targets = @('--target')
    $targets += @(Get-ChildItem -LiteralPath (Join-Path $project 'recompiled') -File |
        Where-Object {$_.Extension -in '.cpp','.c'} |
        ForEach-Object {"CMakeFiles/DSIgnitionRecomp.dir/recompiled/$($_.Name).obj"})
}
& $cmake --build $build --parallel $Parallel @targets *> $buildLog
$buildExit = $LASTEXITCODE
Get-Content $buildLog -Tail 80
if ($buildExit -ne 0) {
    throw "CMake build failed with exit code $buildExit"
}

