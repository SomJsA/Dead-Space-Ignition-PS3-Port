# Run existing exact per-lane SPU arithmetic oracles with the AVX2-only
# compiler target. This is a code-path check on this host, not an i3 benchmark.
param([Parameter(Mandatory=$true)][string]$OutputDirectory,[string]$HelperHeaderOverride='',
 [ValidateSet('Disabled','Nearest','TowardZero')][string]$FloatMode='Disabled')
$ErrorActionPreference='Stop'
if(-not [System.Runtime.Intrinsics.X86.Avx2]::IsSupported -or -not [System.Runtime.Intrinsics.X86.Fma]::IsSupported){throw 'AVX2/FMA CPU and OS support required'}
$root=Split-Path -Parent $PSScriptRoot
$sdk=Join-Path $root 'tools/ps3recomp'
$out=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts/'))
if(-not $out.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $out)){throw 'Choose a fresh project artifacts directory'}
$helper=Join-Path $sdk 'runtime/spu/spu_helpers.h'
if($HelperHeaderOverride){
 if($FloatMode -ne 'Disabled'){throw 'The scoped-mode oracle requires the actual SDK helper header'}
 $helper=[IO.Path]::GetFullPath($HelperHeaderOverride)
 if(-not $helper.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase) -or -not(Test-Path -LiteralPath $helper -PathType Leaf)){throw 'Experimental header must be an existing project artifacts file'}
}
$null=New-Item -ItemType Directory -Path $out
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
if(-not $vs){throw 'Visual Studio C++ tools required'}
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$compiler='C:/Users/somjs/AppData/Local/Programs/LLVM/bin/clang-cl.exe'
$guard=Join-Path $out 'avx2-target-guard.h'
@'
#if !defined(__AVX2__) || !defined(__FMA__)
#error "Expected the actual AVX2/FMA compiler path"
#endif
#if defined(__AVX512F__) || defined(__AVX512VL__) || defined(__AVX512VBMI__)
#error "AVX-512 must not be selected by the compatibility oracle"
#endif
'@ | Set-Content -LiteralPath $guard -Encoding utf8
$modeHeader=$null
if($FloatMode -ne 'Disabled'){
 $modeHeader=Join-Path $out 'float-fixture-mode.h'
 $mode=if($FloatMode -eq 'TowardZero'){'SPU_X86_MXCSR_RZFZ'}else{'SPU_X86_MXCSR_RN'}
 $active=if($FloatMode -eq 'TowardZero'){'1'}else{'0'}
 @"
#include "spu_helpers.h"
#include <stdio.h>
#include <stdlib.h>
#ifndef SPU_X86_FLOAT_RZ_AVAILABLE
#error "Expected the actual experimental x86 floating-point helper path"
#endif
SPU_THREAD_LOCAL unsigned g_spu_x86_float_rz_active;
__attribute__((constructor)) static void spu_oracle_float_mode(void) {
    if (!spu_x86_float_mode_supported()) { fputs("MXCSR controls unsupported\n", stderr); abort(); }
    _mm_setcsr($mode);
    g_spu_x86_float_rz_active = $active;
    if (spu_x86_float_rz_active() != $active) abort();
    fprintf(stderr, "[x86-float-oracle] mode=$FloatMode active=$active mxcsr=%08X\n", _mm_getcsr());
}
"@ | Set-Content -LiteralPath $modeHeader -Encoding utf8
}
$results=@()
foreach($name in @('test_spu_float_neon','test_spu_float_exact','test_spu_helpers','test_spu_float_est')){
 $source=Join-Path $sdk ('runtime/spu/tests/'+$name+'.c')
 $exe=Join-Path $out ($name+'.exe')
 $compile=@('/nologo','/O2','/std:c17','/clang:-mavx2','/clang:-mfma','/clang:-ffp-contract=off',('/FI'+$guard),('/I'+(Join-Path $sdk 'include')),('/I'+(Join-Path $sdk 'runtime/spu')),('/Fo'+(Join-Path $out ($name+'.obj'))),('/Fe'+$exe),$source)
 if($HelperHeaderOverride){$compile+=('/FI'+$helper)}
 if($modeHeader){$compile+=@('/DSPU_X86_FLOAT_RZ=1',('/FI'+$modeHeader))}
 $compile | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out ($name+'-args.json')) -Encoding utf8
 & $compiler @compile *> (Join-Path $out ($name+'-build.log'))
 if($LASTEXITCODE){throw ('AVX2 oracle build failed: '+$name)}
 & $exe *> (Join-Path $out ($name+'-run.log'))
 if($LASTEXITCODE){throw ('AVX2 exact arithmetic mismatch: '+$name)}
 if($modeHeader -and -not (Select-String -LiteralPath (Join-Path $out ($name+'-run.log')) -SimpleMatch ('mode='+$FloatMode+' active='+$active))){throw 'The selected floating-point test path was not observed'}
 $results+=@{test=$name;float_mode=$FloatMode;source_sha256=(Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant();helpers_sha256=(Get-FileHash -LiteralPath $helper).Hash.ToLowerInvariant();helper_header_override=[bool]$HelperHeaderOverride;executable_sha256=(Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant();exit_code=$LASTEXITCODE;log=(Join-Path $out ($name+'-run.log'))}
 $results|ConvertTo-Json -Depth 5|Set-Content -LiteralPath (Join-Path $out 'report.json') -Encoding utf8
 Write-Output ($name+': AVX2-only target passed')
}
