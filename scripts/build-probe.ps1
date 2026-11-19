param([int]$Parallel=4,
      [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$BuildName='build',
      [ValidateSet('','Debug','Release','RelWithDebInfo')][string]$Configuration='',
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
      [switch]$SpuVbmi,
      [switch]$SpuVbmiRuntime,
      [switch]$SpuWideRepair,
      [switch]$SpursJobEnvCache,
      [switch]$SpursJobDirectStage,
      [switch]$SpursJobContextReuse,
      [switch]$SpuWorkloadCompareCache,
      [switch]$SpuWorkloadCompareCacheForce,
      [switch]$SpuInterpAddressInline,
      [switch]$PreciseGuestSleep,
      [switch]$RsxVertexSimd,
      [switch]$DynamicKernel,
      [switch]$DynamicKernelHook,
      [string]$DynamicKernelManifest='',
      [string]$DynamicKernelSnapshot='')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
try {
    $options=@{Parallel=$Parallel;OutputName='DSIgnitionProbe';BuildName=$BuildName;Configuration=$Configuration}
    if($PSBoundParameters.ContainsKey('SpuAvx512Rz')){$options.SpuAvx512Rz=$SpuAvx512Rz}
    if($PSBoundParameters.ContainsKey('GeometryLeafRegisters')){$options.GeometryLeafRegisters=$GeometryLeafRegisters}
    if($PSBoundParameters.ContainsKey('SpuRuntimeSimd')){$options.SpuRuntimeSimd=$SpuRuntimeSimd}
    if($PSBoundParameters.ContainsKey('SpuLsSimd')){$options.SpuLsSimd=$SpuLsSimd}
    if($PSBoundParameters.ContainsKey('SpuX86FloatRz')){$options.SpuX86FloatRz=$SpuX86FloatRz}
    if($PSBoundParameters.ContainsKey('SpuX86FloatRzForce')){$options.SpuX86FloatRzForce=$SpuX86FloatRzForce}
    if($PSBoundParameters.ContainsKey('SpuShufbHostOrder')){$options.SpuShufbHostOrder=$SpuShufbHostOrder}
    if($PSBoundParameters.ContainsKey('GeometryLeafRzHoist')){$options.GeometryLeafRzHoist=$GeometryLeafRzHoist}
    if($PSBoundParameters.ContainsKey('PerfO3')){$options.PerfO3=$PerfO3}
    if($PSBoundParameters.ContainsKey('PerfLto')){$options.PerfLto=$PerfLto}
    if($PSBoundParameters.ContainsKey('SpuVbmi')){$options.SpuVbmi=$SpuVbmi}
    if($PSBoundParameters.ContainsKey('SpuVbmiRuntime')){$options.SpuVbmiRuntime=$SpuVbmiRuntime}
    if($PSBoundParameters.ContainsKey('SpuWideRepair')){$options.SpuWideRepair=$SpuWideRepair}
    if($PSBoundParameters.ContainsKey('SpursJobEnvCache')){$options.SpursJobEnvCache=$SpursJobEnvCache}
    if($PSBoundParameters.ContainsKey('SpursJobDirectStage')){$options.SpursJobDirectStage=$SpursJobDirectStage}
    if($PSBoundParameters.ContainsKey('SpursJobContextReuse')){$options.SpursJobContextReuse=$SpursJobContextReuse}
    if($PSBoundParameters.ContainsKey('SpuWorkloadCompareCache')){$options.SpuWorkloadCompareCache=$SpuWorkloadCompareCache}
    if($PSBoundParameters.ContainsKey('SpuWorkloadCompareCacheForce')){$options.SpuWorkloadCompareCacheForce=$SpuWorkloadCompareCacheForce}
    if($PSBoundParameters.ContainsKey('SpuInterpAddressInline')){$options.SpuInterpAddressInline=$SpuInterpAddressInline}
    if($PSBoundParameters.ContainsKey('PreciseGuestSleep')){$options.PreciseGuestSleep=$PreciseGuestSleep}
    if($PSBoundParameters.ContainsKey('RsxVertexSimd')){$options.RsxVertexSimd=$RsxVertexSimd}
    if($PSBoundParameters.ContainsKey('DynamicKernel')){$options.DynamicKernel=$DynamicKernel}
    if($PSBoundParameters.ContainsKey('DynamicKernelHook')){$options.DynamicKernelHook=$DynamicKernelHook}
    if($DynamicKernelManifest){$options.DynamicKernelManifest=$DynamicKernelManifest}
    if($DynamicKernelSnapshot){$options.DynamicKernelSnapshot=$DynamicKernelSnapshot}
    if($BuildName -ne 'build'){$options.ProfileRuntime=$true;$options.OptimizeGuest=$true;$options.SpuAvx2=$true}
    & (Join-Path $PSScriptRoot 'build-port.ps1') @options
}
finally {
    # Restore the normal build's filename without linking over a running game.
    $cmake=Get-Command cmake -ErrorAction SilentlyContinue
    if($cmake -and $BuildName -eq 'build'){
        & $cmake.Source -S (Join-Path $root 'port/ds-ignition') -B (Join-Path $root 'port/ds-ignition/build') `
            -DPORT_EXECUTABLE_NAME=DSIgnitionRecomp *> (Join-Path $root 'artifacts/probe-restore-config.log')
        if($LASTEXITCODE -ne 0){throw 'Could not restore the normal executable name; see probe-restore-config.log'}
    }
}
