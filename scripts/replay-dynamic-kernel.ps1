param(
    [Parameter(Mandatory=$true)][string]$Capture,
    [Parameter(Mandatory=$true)][string]$Generated,
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [switch]$SpuVbmi,
    [switch]$Inline,
    [ValidateSet('avx512','avx2')][string]$CpuTarget='avx512',
    [string]$KernelManifest='',
    [string]$Entry=''
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
if($CpuTarget -eq 'avx512' -and (-not [System.Runtime.Intrinsics.X86.Avx512F]::IsSupported -or -not [System.Runtime.Intrinsics.X86.Avx512F+VL]::IsSupported)){throw 'AVX-512F/VL is required'}
if($CpuTarget -eq 'avx2' -and (-not [System.Runtime.Intrinsics.X86.Avx2]::IsSupported -or -not [System.Runtime.Intrinsics.X86.Fma]::IsSupported -or $SpuVbmi)){throw 'AVX2/FMA is required and VBMI must stay disabled'}
if($SpuVbmi -and (-not [System.Runtime.Intrinsics.X86.Avx512Vbmi]::IsSupported -or -not [System.Runtime.Intrinsics.X86.Avx512Vbmi+VL]::IsSupported)){throw 'AVX-512VBMI/VL is required'}
$root=Split-Path -Parent $PSScriptRoot
$sdk=Join-Path $root 'tools/ps3recomp';$spu=Join-Path $sdk 'runtime/spu'
$Capture=[IO.Path]::GetFullPath($Capture);$Generated=[IO.Path]::GetFullPath($Generated);$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing replay evidence is preserved'}
if(-not $KernelManifest){$KernelManifest=Join-Path $root 'port/ds-ignition/dynamic-kernel.json'}
$manifest=Get-Content -LiteralPath $KernelManifest -Raw | ConvertFrom-Json
$codeStart=if($manifest.PSObject.Properties.Name -contains 'code_start'){[Convert]::ToInt32($manifest.code_start,16)}else{[Convert]::ToInt32($manifest.entry,16)}
$codeEnd=[Convert]::ToInt32($manifest.end,16)
$replayEntry=if($Entry){[Convert]::ToInt32($Entry,16)}else{[Convert]::ToInt32($manifest.entry,16)}
$before=Get-Content -LiteralPath ($Capture+'.json') -Raw | ConvertFrom-Json
$after=Get-Content -LiteralPath ($Capture+'.after.json') -Raw | ConvertFrom-Json
if($before.entry -ne $replayEntry -or $before.image -ne $manifest.image -or $before.phase -ne 'entry' -or $after.phase -ne 'return' -or $before.guest_state_modified){throw 'Expected a real unchanged selected kernel entry/return pair'}
foreach($phase in @('','.after')){
    $bytes=[IO.File]::ReadAllBytes($Capture+$phase+'.ls.bin')
    if($bytes.Length -ne 262144 -or (Get-Item -LiteralPath ($Capture+$phase+'.gpr.bin')).Length -ne 2048){throw 'Incomplete native snapshot'}
    $code=[byte[]]::new($codeEnd-$codeStart);[Array]::Copy($bytes,$codeStart,$code,0,$code.Length)
    if([Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($code)).ToLowerInvariant() -ne $manifest.code_sha256){throw 'Native kernel code differs or modified itself during execution'}
}
$generation=Get-Content -LiteralPath (Join-Path $Generated 'generation-report.json') -Raw | ConvertFrom-Json
if((Get-FileHash -LiteralPath (Join-Path $Generated 'spu_recomp.c') -Algorithm SHA256).Hash.ToLowerInvariant() -ne $generation.generated_sha256){throw 'Generated kernel source differs'}
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
if(-not $vs){throw 'Visual Studio C++ tools are required'}
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$compiler=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$objects=Join-Path $output 'obj';New-Item -ItemType Directory -Path $objects -Force | Out-Null
$exe=Join-Path $output 'replay-dynamic-kernel.exe'
$args=@('/nologo','/O2','/Ob1','/std:c17','/D_CRT_SECURE_NO_WARNINGS','/clang:-ffp-contract=off','/clang:-finline-functions','/clang:-fno-strict-aliasing','/clang:-fwrapv',('/Fo'+$objects+'/'),('/Fe'+$exe),('/DDSIGN_REPLAY_ENTRY='+('0x{0:X}' -f $replayEntry)),('/DDSIGN_REPLAY_IMAGE='+$manifest.image))
if($CpuTarget -eq 'avx512'){$args+=@('/DSPU_AVX512_RZ=1','/clang:-mavx512f','/clang:-mavx512vl')}else{$args+=@('/DSPU_AVX2=1','/clang:-mavx2','/clang:-mfma')}
if($SpuVbmi){$args+=@('/clang:-mavx512vbmi','/clang:-mavx512bw')}
foreach($include in @((Join-Path $sdk 'include'),$spu,(Join-Path $spu 'tests'),(Join-Path $sdk 'runtime/platform'),$Generated)){$args+=('/I'+$include)}
$args+=@((Join-Path $PSScriptRoot 'fixtures/replay-dynamic-kernel.c'),(Join-Path $PSScriptRoot 'fixtures/spu-channels-no-io.c'),(Join-Path $Generated 'spu_recomp.c'))
if($Inline){
    $args+=@('/DDSIGN_REPLAY_INLINE=1',('/I'+(Join-Path $root 'port/ds-ignition')),(Join-Path $root 'port/ds-ignition/dynamic_kernel.c'))
}
foreach($unit in @('spu_drain','spu_lockstep','spu_coherency','spu_workload','spurs_policy','spurs_job','spu_tsp_weak','spu_vm_pagemap','spurs_policy_blob_weak','spu_interp')){$args+=Join-Path $spu ($unit+'.c')}
$args+=@((Join-Path $sdk 'runtime/platform/guest_clock.c'),(Join-Path $sdk 'runtime/platform/win32_compat.c'),'/link','Synchronization.lib')
$args | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $output 'compile-command.json')
& $compiler @args *> (Join-Path $output 'compile.log')
if($LASTEXITCODE){throw 'Dynamic kernel CPU replay compile failed'}
$saved=@{};foreach($item in Get-ChildItem Env: | Where-Object {$_.Name -match '^(SPU_|SPURS_|DSIGN_|YDKJ_|LBP_|GH3_)'}){$saved[$item.Name]=$item.Value}
$results=@()
try {
    foreach($key in $saved.Keys){Set-NativeProcessEnvironment $key $null}
    foreach($variant in @('reference','compiled')){
        $stdout=Join-Path $output ($variant+'.stdout.log');$stderr=Join-Path $output ($variant+'.stderr.log')
        $process=Start-Process -FilePath $exe -ArgumentList @(('"'+$Capture+'"'),$variant) -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
        if(-not $process.WaitForExit(15000)){
            $owned=Get-Process -Id $process.Id -ErrorAction SilentlyContinue
            if($owned -and $owned.Path -eq $exe){Stop-Process -Id $owned.Id -Force}
            throw 'CPU kernel replay exceeded its explicit 15-second execution watchdog'
        }
        if($process.ExitCode){throw "$variant reached an uncaptured channel or mismatched native state; inspect replay logs"}
        $result=Get-Content -LiteralPath $stdout -Raw | ConvertFrom-Json
        if($result.register_byte_differences -or $result.local_store_byte_differences -or $result.control_field_differences -or $result.external_channels_allowed){throw 'Native kernel oracle mismatch'}
        $results+=$result
    }
}
finally {foreach($key in $saved.Keys){Set-NativeProcessEnvironment $key $saved[$key]}}
$hashes=[ordered]@{};foreach($suffix in @('.json','.ls.bin','.gpr.bin','.after.json','.after.ls.bin','.after.gpr.bin')){$hashes[$suffix]=(Get-FileHash -LiteralPath ($Capture+$suffix) -Algorithm SHA256).Hash.ToLowerInvariant()}
[ordered]@{before=$before;after=$after;hashes=$hashes;results=$results;generation=$generation;cpu_target=$CpuTarget;spu_vbmi=[bool]$SpuVbmi;inline=[bool]$Inline;replay_entry=('0x{0:X}' -f $replayEntry);scope='Both real interpreter and compiled kernel against actual native reference return: full LS, 128 GPR, ten control fields and trampoline state; external channels abort immediately.'} | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $output 'report.json')
$results | ConvertTo-Json -Compress
