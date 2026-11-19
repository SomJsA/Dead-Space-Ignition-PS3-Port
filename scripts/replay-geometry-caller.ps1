param(
    [Parameter(Mandatory=$true)][string]$Capture,
    [Parameter(Mandatory=$true)][string]$Generated,
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [switch]$SpuVbmi,
    [switch]$WideRepair,
    [ValidateRange(0,15)][int]$GeometryMode=0,
    [ValidateSet('avx512','avx2')][string]$CpuTarget='avx512',
    [switch]$ScopedFloatRz,
    [switch]$ShufbHostOrder,
    [switch]$LeafRzHoist,
    [switch]$PerfO3,
    [ValidateRange(0,8192)][int]$CostRounds=0
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
if(($GeometryMode -band 8) -and -not $WideRepair){throw 'Mode bit 8 requires the explicit wide-repair build switch'}
if($CpuTarget -eq 'avx512' -and (-not [System.Runtime.Intrinsics.X86.Avx512F]::IsSupported -or -not [System.Runtime.Intrinsics.X86.Avx512F+VL]::IsSupported)){throw 'AVX-512F/VL is required'}
if($CpuTarget -eq 'avx2' -and (-not [System.Runtime.Intrinsics.X86.Avx2]::IsSupported -or -not [System.Runtime.Intrinsics.X86.Fma]::IsSupported)){throw 'AVX2/FMA is required'}
if($CpuTarget -eq 'avx2' -and ($SpuVbmi -or $WideRepair)){throw 'AVX2 replay cannot select AVX-512 helpers'}
if($ScopedFloatRz -and $CpuTarget -ne 'avx2'){throw 'Scoped x86 float replay requires the AVX2 candidate'}
if($ShufbHostOrder -and $CpuTarget -ne 'avx2'){throw 'Host-order shuffle replay keeps the existing AVX2 target'}
if($LeafRzHoist -and ($CpuTarget -ne 'avx2' -or -not $ScopedFloatRz)){throw 'Leaf guard experiment requires the existing AVX2/RZ build'}
if($CostRounds -and $CostRounds -lt 32){throw 'Fixed-input cost screening requires at least 32 rounds'}
if($SpuVbmi -and (-not [System.Runtime.Intrinsics.X86.Avx512Vbmi]::IsSupported -or -not [System.Runtime.Intrinsics.X86.Avx512Vbmi+VL]::IsSupported)){throw 'AVX-512VBMI/VL is required'}
$root=Split-Path -Parent $PSScriptRoot
$sdk=Join-Path $root 'tools/ps3recomp';$spu=Join-Path $sdk 'runtime/spu'
$Capture=[IO.Path]::GetFullPath($Capture);$Generated=[IO.Path]::GetFullPath($Generated);$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing replay evidence is preserved; choose a new directory'}
$before=Get-Content -LiteralPath ($Capture+'.json') -Raw | ConvertFrom-Json
$after=Get-Content -LiteralPath ($Capture+'.after.json') -Raw | ConvertFrom-Json
if($before.entry -ne 0x8770 -or $before.image -ne 202 -or $before.guest_state_modified -or $after.phase -ne 'return'){throw 'Expected a native unchanged 8770 entry/return pair'}
$expectedHash=(Get-Content -LiteralPath (Join-Path $root 'port/ds-ignition/geometry-extra-entries.json') -Raw | ConvertFrom-Json).payload_sha256
foreach($phase in @('','.after')){
    $ls=$Capture+$phase+'.ls.bin';$gpr=$Capture+$phase+'.gpr.bin'
    if((Get-Item -LiteralPath $ls).Length -ne 262144 -or (Get-Item -LiteralPath $gpr).Length -ne 2048){throw 'Incomplete native entry/return bytes'}
    $bytes=[IO.File]::ReadAllBytes($ls);$payload=[byte[]]::new(56320);[Array]::Copy($bytes,0x4000,$payload,0,56320)
    if([Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($payload)).ToLowerInvariant() -ne $expectedHash){throw 'Native geometry code differs from the verified original'}
}
$generation=Get-Content -LiteralPath (Join-Path $Generated 'generation-report.json') -Raw | ConvertFrom-Json
if($LeafRzHoist -and -not $generation.rz_leaf_prototype){throw 'Leaf guard switch requires an explicitly generated isolated prototype'}
if($generation.rz_leaf_prototype){
    $knownHeader=Join-Path $Generated 'geometry-leaf-rz-known-active.h'
    if((Get-FileHash -LiteralPath $knownHeader).Hash.ToLowerInvariant() -cne $generation.rz_leaf_prototype.known_active_header_sha256){throw 'Known-active helper header identity differs'}
}
if((Get-FileHash -LiteralPath (Join-Path $Generated 'spu_recomp.c') -Algorithm SHA256).Hash.ToLowerInvariant() -ne $generation.generated_sha256){throw 'Generated source hash differs'}
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
if(-not $vs){throw 'Visual Studio C++ tools are required'}
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$compiler='C:/Users/somjs/AppData/Local/Programs/LLVM/bin/clang-cl.exe'
$objects=Join-Path $output 'obj';New-Item -ItemType Directory -Path $objects -Force | Out-Null
$exe=Join-Path $output 'replay-caller.exe'
$units=@('spu_drain','spu_lockstep','spu_coherency','spu_workload','spurs_policy','spurs_job','spu_tsp_weak','spu_vm_pagemap','spurs_policy_blob_weak','spu_interp')
$args=@('/nologo','/O2','/Ob1','/std:c17','/D_CRT_SECURE_NO_WARNINGS','/clang:-ffp-contract=off','/clang:-finline-functions','/clang:-fno-strict-aliasing','/clang:-fwrapv',('/Fo'+$objects+'/'),('/Fe'+$exe))
if($PerfO3){$args+=@('/clang:-O3','/Z7')}
if($CpuTarget -eq 'avx512'){$args+=@('/DSPU_AVX512_RZ=1','/clang:-mavx512f','/clang:-mavx512vl')}else{$args+=@('/clang:-mavx2','/clang:-mfma')}
if($ScopedFloatRz){$args+='/DSPU_X86_FLOAT_RZ=1'}
if($ShufbHostOrder){$args+='/DSPU_SHUFB_HOST_ORDER=1'}
if($LeafRzHoist){$args+='/DDSIGN_GEOMETRY_RZ_HOIST=1'}
if(($generation.PSObject.Properties.Name -contains 'cached_callers') -and $generation.cached_callers.Count){$args+='/DDSIGN_CALLER_CACHE_TEST=1'}
if($SpuVbmi){$args+=@('/clang:-mavx512vbmi','/clang:-mavx512bw')}
if($WideRepair){$args+=@('/DSPU_AVX512_WIDE_FIX=1','/DSPU_WIDE_FIX_RUNTIME=1')}
foreach($include in @((Join-Path $sdk 'include'),$spu,(Join-Path $spu 'tests'),(Join-Path $sdk 'runtime/platform'),(Join-Path $root 'port/ds-ignition'))){$args+=('/I'+$include)}
$driver=if($CostRounds){'replay-geometry-cost.c'}else{'replay-geometry-caller.c'}
$args+=@((Join-Path $PSScriptRoot ('fixtures/'+$driver)),(Join-Path $PSScriptRoot 'fixtures/spu-channels-no-io.c'),(Join-Path $Generated 'spu_recomp.c'))
foreach($unit in $units){$args+=Join-Path $spu ($unit+'.c')}
$args+=@((Join-Path $sdk 'runtime/platform/guest_clock.c'),(Join-Path $sdk 'runtime/platform/win32_compat.c'),'/link','Synchronization.lib')
if($PerfO3){$args+=@('/DEBUG','/INCREMENTAL:NO',('/PDB:'+(Join-Path $output 'replay-caller.pdb')))}
$args | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $output 'compile-command.json')
if($PerfO3){
    & $compiler '-###' @args *> (Join-Path $output 'compiler-driver.log')
    if($LASTEXITCODE){throw 'Compiler frontend inspection failed'}
    $frontends=@(Get-Content (Join-Path $output 'compiler-driver.log')|Where-Object {$_ -match '"-cc1"'})
    if(-not $frontends.Count){throw 'Compiler frontend command absent'}
    foreach($line in $frontends){$levels=@([regex]::Matches($line,'"(-O[0-3sz])"')|ForEach-Object {$_.Groups[1].Value});if(-not $levels.Count -or $levels[-1] -ne '-O3'){throw 'Expected actual O3 frontend'}}
}
& $compiler @args *> (Join-Path $output 'compile.log')
if($LASTEXITCODE){throw 'Native caller replay compile failed; inspect compile.log'}
$saved=@{};foreach($item in Get-ChildItem Env: | Where-Object {$_.Name -match '^(SPU_|SPURS_|DSIGN_|YDKJ_|LBP_|GH3_)'}){$saved[$item.Name]=$item.Value}
try {
    foreach($key in $saved.Keys){Set-NativeProcessEnvironment $key $null}
    $env:DSIGN_GEOMETRY_LEAF=[string]$GeometryMode
    $env:SPU_FLOAT_RZ=if($ScopedFloatRz){'1'}else{'0'}
    $replayArgs=@('"'+$Capture+'"')
    if($CostRounds){$replayArgs+=@([string]$CostRounds,('"'+(Join-Path $output 'cost.json')+'"'))}
    $process=Start-Process -FilePath $exe -ArgumentList $replayArgs -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $output 'stdout.log') -RedirectStandardError (Join-Path $output 'stderr.log')
    if(-not $process.WaitForExit(15000)){
        $owned=Get-Process -Id $process.Id -ErrorAction SilentlyContinue
        if($owned -and $owned.Path -eq $exe){Stop-Process -Id $owned.Id -Force}
        throw 'Native CPU caller exceeded its explicit 15-second execution watchdog'
    }
    if($process.ExitCode -ne 0){throw "Native caller reached external I/O or mismatched return state (exit $($process.ExitCode)); inspect replay logs"}
}
finally {
    Remove-Item Env:DSIGN_GEOMETRY_LEAF,Env:SPU_FLOAT_RZ -ErrorAction SilentlyContinue
    foreach($key in $saved.Keys){Set-NativeProcessEnvironment $key $saved[$key]}
}
$result=Get-Content -LiteralPath (Join-Path $output 'stdout.log') -Raw | ConvertFrom-Json
if($result.register_byte_differences -or $result.local_store_byte_differences -or $result.control_field_differences -or $result.additional_case_byte_differences -or $result.external_channels_allowed){throw 'Native caller oracle comparison failed'}
if(($GeometryMode -band 4) -and -not (Select-String -LiteralPath (Join-Path $output 'stderr.log') -SimpleMatch 'geometry caller cache=1')){throw 'Caller cache was not actually selected'}
if($ScopedFloatRz -and ($result.scoped_float_rz -ne 1 -or $result.host_float_state_restored -ne 1 -or -not (Select-String -LiteralPath (Join-Path $output 'stderr.log') -SimpleMatch '[geometry-replay-rz] active=1'))){throw 'Native replay did not actually enter and restore the selected float scope'}
$hashes=[ordered]@{};foreach($suffix in @('.json','.ls.bin','.gpr.bin','.after.json','.after.ls.bin','.after.gpr.bin')){$hashes[$suffix]=(Get-FileHash -LiteralPath ($Capture+$suffix) -Algorithm SHA256).Hash.ToLowerInvariant()}
[ordered]@{capture_before=$before;capture_after=$after;hashes=$hashes;result=$result;generation=$generation;cpu_target=$CpuTarget;scoped_float_rz=[bool]$ScopedFloatRz;shufb_host_order=[bool]$ShufbHostOrder;leaf_rz_hoist=[bool]$LeafRzHoist;helper_sha256=(Get-FileHash -LiteralPath (Join-Path $spu "spu_helpers.h")).Hash.ToLowerInvariant();spu_vbmi=[bool]$SpuVbmi;wide_repair=[bool]$WideRepair;geometry_mode=$GeometryMode;scope='Selected 8770 path against actual native return: all 128 GPR, full 256KB LS and nine control fields. Any external channel access exits immediately.'} | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $output 'report.json')
$result | ConvertTo-Json -Compress
