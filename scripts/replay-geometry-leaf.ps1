param(
    [Parameter(Mandatory=$true)][string]$Capture,
    [Parameter(Mandatory=$true)][string]$Generated,
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [ValidateRange(1,10000)][int]$Rounds=1000
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
if(-not [System.Runtime.Intrinsics.X86.Avx512F]::IsSupported -or -not [System.Runtime.Intrinsics.X86.Avx512F+VL]::IsSupported){throw 'AVX-512F/VL is required'}
$root=Split-Path -Parent $PSScriptRoot
$sdk=Join-Path $root 'tools/ps3recomp';$spu=Join-Path $sdk 'runtime/spu'
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Choose a new replay directory; existing evidence is preserved'}
$Capture=[IO.Path]::GetFullPath($Capture);$Generated=[IO.Path]::GetFullPath($Generated)
$meta=Get-Content -LiteralPath ($Capture+'.json') -Raw | ConvertFrom-Json
if($meta.image -ne 202 -or $meta.entry -ne 0x8318 -or $meta.guest_state_modified){throw 'Expected unchanged native geometry-8318 entry snapshot'}
if((Get-Item -LiteralPath ($Capture+'.ls.bin')).Length -ne 262144 -or (Get-Item -LiteralPath ($Capture+'.gpr.bin')).Length -ne 2048){throw 'Incomplete LS/GPR snapshot'}
$payloadSpec=Get-Content -LiteralPath (Join-Path $root 'port/ds-ignition/geometry-extra-entries.json') -Raw | ConvertFrom-Json
$snapshot=[IO.File]::ReadAllBytes($Capture+'.ls.bin');$payload=[byte[]]::new(56320)
[Array]::Copy($snapshot,0x4000,$payload,0,56320)
$digest=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($payload)).ToLowerInvariant()
if($digest -ne $payloadSpec.payload_sha256){throw 'Captured LS geometry code differs from the original verified module'}
$generation=Get-Content -LiteralPath (Join-Path $Generated 'generation-report.json') -Raw | ConvertFrom-Json
if((Get-FileHash -LiteralPath (Join-Path $Generated 'spu_recomp.c') -Algorithm SHA256).Hash.ToLowerInvariant() -ne $generation.generated_sha256){throw 'Generated module hash differs'}
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
if(-not $vs){throw 'Visual Studio C++ tools are required'}
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$compiler=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$objects=Join-Path $output 'obj';New-Item -ItemType Directory -Path $objects -Force | Out-Null
$exe=Join-Path $output 'replay.exe'
$units=@('spu_channels','spu_drain','spu_lockstep','spu_coherency','spu_workload','spurs_policy','spurs_job','spu_tsp_weak','spu_vm_pagemap','spurs_policy_blob_weak','spu_interp')
$args=@('/nologo','/O2','/Ob1','/std:c17','/D_CRT_SECURE_NO_WARNINGS','/DSPU_AVX512_RZ=1','/clang:-mavx512f','/clang:-mavx512vl','/clang:-ffp-contract=off','/clang:-finline-functions','/clang:-fno-strict-aliasing','/clang:-fwrapv',('/Fo'+$objects+'/'),('/Fe'+$exe))
foreach($include in @((Join-Path $sdk 'include'),$spu,(Join-Path $spu 'tests'),(Join-Path $sdk 'runtime/platform'),(Join-Path $root 'port/ds-ignition'))){$args+=('/I'+$include)}
$args+=@((Join-Path $PSScriptRoot 'fixtures/replay-geometry-leaf.c'),(Join-Path $Generated 'spu_recomp.c'))
foreach($unit in $units){$args+=Join-Path $spu ($unit+'.c')}
$args+=@((Join-Path $sdk 'runtime/platform/guest_clock.c'),(Join-Path $sdk 'runtime/platform/win32_compat.c'),'/link','Synchronization.lib')
$args | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $output 'compile-command.json')
& $compiler @args *> (Join-Path $output 'compile.log')
if($LASTEXITCODE){throw 'Native replay compile failed; see compile.log'}
$savedEnvironment=@{}
foreach($item in Get-ChildItem Env: | Where-Object {$_.Name -match '^(SPU_|SPURS_|DSIGN_|YDKJ_|LBP_|GH3_)'}){$savedEnvironment[$item.Name]=$item.Value}
try {
    foreach($key in $savedEnvironment.Keys){Set-NativeProcessEnvironment $key $null}
    $env:DSIGN_GEOMETRY_LEAF='1'
    & $exe ($Capture+'.ls.bin') ($Capture+'.gpr.bin') $meta.pc $meta.status $meta.host_depth $meta.int_enable $meta.event_status $meta.event_mask $Rounds (Join-Path $output 'timing.json') *> (Join-Path $output 'replay.log')
    if($LASTEXITCODE){throw 'Native replay state comparison failed; see replay.log'}
}
finally {
    Remove-Item Env:DSIGN_GEOMETRY_LEAF -ErrorAction SilentlyContinue
    foreach($key in $savedEnvironment.Keys){Set-NativeProcessEnvironment $key $savedEnvironment[$key]}
}
if(Select-String -LiteralPath (Join-Path $output 'replay.log') -Pattern '\[spu-dma\] SKIP ' -Quiet){throw 'Replay skipped external guest memory; this is not a complete leaf test'}
$cases=@(Get-Content -LiteralPath (Join-Path $output 'replay.log') | Where-Object {$_ -like '{*'} | ForEach-Object {$_ | ConvertFrom-Json})
if($cases.Count -ne 5 -or @($cases | Where-Object {$_.register_byte_differences -or $_.local_store_byte_differences}).Count){throw 'Native replay did not prove all five full-state cases'}
$timing=Get-Content -LiteralPath (Join-Path $output 'timing.json') -Raw | ConvertFrom-Json
[ordered]@{capture=$meta;generation=$generation;cases=$cases;timing=$timing;scope='Native Windows CPU replay; complete LS/GPR and control/return comparison. QPC wall time is not gameplay FPS.'} | ConvertTo-Json -Depth 9 | Set-Content -LiteralPath (Join-Path $output 'report.json')
$timing | ConvertTo-Json -Compress
