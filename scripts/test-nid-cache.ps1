param([string]$OutputDirectory='artifacts/nid-cache-tests-20261105')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$output=[IO.Path]::GetFullPath((Join-Path $root $OutputDirectory))
$null=New-Item -ItemType Directory -Force -Path $output
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$sdk=Join-Path $root 'tools/ps3recomp'
$test=Join-Path $sdk 'runtime/ppu/tests/test_nid_cache.cpp'
foreach($mode in @('Od','O2')){
    $exe=Join-Path $output "test_nid_cache_$mode.exe"
    & $clang /nologo /std:c++17 /EHsc /W4 "/$mode" "/I$sdk/include" $test "/Fe:$exe" "/Fo:$output/test_nid_cache_$mode.obj" 2>&1 | Set-Content (Join-Path $output "compile-$mode.log")
    if($LASTEXITCODE){throw "NID $mode compilation failed"}
    & $exe 2>&1 | Tee-Object -FilePath (Join-Path $output "test-$mode.log")
    if($LASTEXITCODE){throw "NID $mode test failed"}
}
# The C11 header path has separate TLS syntax; compile and execute it too.
$c=Join-Path $output 'nid_c11.c'
@'
#include "ps3emu/nid.h"
int main(void) {
    ps3_nid_entry entries[2]; ps3_nid_table t;
    ps3_nid_table_init(&t, entries, 2);
    if (ps3_nid_table_find(&t, 42)) return 1;
    if (ps3_nid_table_add(&t, 42, "late", entries)) return 2;
    return ps3_nid_table_find(&t, 42) != entries;
}
'@ | Set-Content -LiteralPath $c
& $clang /nologo /TC /std:c11 /O2 "/I$sdk/include" $c "/Fe:$output/nid_c11.exe" "/Fo:$output/nid_c11.obj" 2>&1 | Set-Content (Join-Path $output 'compile-c11.log')
if($LASTEXITCODE){throw 'NID C11 compilation failed'}
& (Join-Path $output 'nid_c11.exe')
if($LASTEXITCODE){throw 'NID C11 test failed'}
Write-Output 'PASS: C11 cached miss invalidation'
$guest=Join-Path $root 'port/ds-ignition/recompiled'
$hle=Join-Path $sdk 'runtime/ppu/ppu_hle.cpp'
$hleTest=Join-Path $sdk 'runtime/ppu/tests/test_hle.cpp'
$hostFixture=Join-Path $PSScriptRoot 'fixtures/nid-hle-test-host.cpp'
Push-Location $output
try {
    # PowerShell 5.1 promotes native stderr (including clang-cl warnings) to
    # ErrorRecord objects.  With $ErrorActionPreference=Stop that used to
    # abort this harness before it could record the compile result.  Capture
    # the complete stream while keeping the compiler's real exit code.
    $compileLog=Join-Path $output 'compile-hle.log'
    $savedPreference=$ErrorActionPreference
    $ErrorActionPreference='Continue'
    & $clang /nologo /std:c++17 /EHsc /O2 "/I$sdk/include" "/I$guest" $hleTest $hle $hostFixture "/Fe:$output/test_hle.exe" /link /opt:ref *> $compileLog
    $compileExit=$LASTEXITCODE
    $ErrorActionPreference=$savedPreference
    if($compileExit){throw 'HLE dispatch test compilation failed; inspect compile-hle.log'}
    $runLog=Join-Path $output 'test-hle.log'
    $savedPreference=$ErrorActionPreference
    $ErrorActionPreference='Continue'
    & (Join-Path $output 'test_hle.exe') *> $runLog
    $runExit=$LASTEXITCODE
    $ErrorActionPreference=$savedPreference
    Get-Content -LiteralPath $runLog
    if($runExit){throw 'HLE dispatch test failed'}
} finally { Pop-Location }
