param([ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='fp-snapshot-guard-20261103')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing snapshot oracle is preserved'}
$null=New-Item -ItemType Directory -Path $folder
$vs=& 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe' -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
& (Join-Path $vs.Trim() 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$line=Get-Content (Join-Path $root 'port/ds-ignition/build-release-probe/CMakeCache.txt') | Where-Object {$_ -match '^CMAKE_C_COMPILER:[^=]+='} | Select-Object -First 1
$compiler=($line -split '=',2)[1]
$video=Join-Path $root 'tools/ps3recomp/libs/video'
$source=Join-Path $PSScriptRoot 'fixtures/test-fp-snapshot-guard.c'
$exe=Join-Path $folder 'fp-snapshot-guard.exe'
& $compiler /nologo /TC /std:c11 /O2 "/I$video" "/I$root/tools/ps3recomp/include" $source (Join-Path $video 'rsx_fp_decompiler.c') "/Fo$folder/" "/Fe$exe" *> (Join-Path $folder 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $folder 'build.log') -Tail 12;throw 'Snapshot guard build failed'}
$manifest=Get-Content -LiteralPath (Join-Path $root 'artifacts/rtsc-extracted-20261103/manifest.json') -Raw | ConvertFrom-Json
$largest=$manifest.sources.records | Where-Object {$_.stage -eq 'fp'} | Sort-Object ucode_bytes -Descending | Select-Object -First 1
$oracle=Get-Content -LiteralPath (Join-Path $root 'artifacts/fp-snapshot-corpus-20261103.json') -Raw | ConvertFrom-Json
$terminal=$oracle.actual_terminal_constant_programs[0][0]
& $exe (Join-Path $root ('artifacts/rtsc-extracted-20261103/'+$largest.decoder_file)) (Join-Path $root ('artifacts/rtsc-extracted-20261103/'+$terminal)) *> (Join-Path $folder 'guard.log')
if($LASTEXITCODE){Get-Content (Join-Path $folder 'guard.log') -Tail 8;throw 'Guard-page snapshot test failed'}
# The existing portable test uses the POSIX environment API. Map that API to
# the native CRT for this Windows-only build; do not change any assertions.
$compat=Join-Path $folder 'test-env-compat.h'
@'
#include <stdlib.h>
static int setenv(const char* name,const char* value,int overwrite) {
    if(!overwrite && getenv(name))return 0;
    return _putenv_s(name,value);
}
static int unsetenv(const char* name) {return _putenv_s(name,"");}
'@ | Set-Content -LiteralPath $compat -Encoding utf8
$unit=Join-Path $folder 'fp-decompiler-regression.exe'
& $compiler /nologo /TC /std:c11 /O2 "/I$video" "/I$root/tools/ps3recomp/include" "/FI$compat" (Join-Path $video 'tests/test_fp_decompiler.c') (Join-Path $video 'rsx_fp_decompiler.c') "/Fo$folder/" "/Fe$unit" *> (Join-Path $folder 'regression-build.log')
if($LASTEXITCODE){Get-Content (Join-Path $folder 'regression-build.log') -Tail 12;throw 'FP regression build failed'}
& $unit *> (Join-Path $folder 'regression.log')
if($LASTEXITCODE){Get-Content (Join-Path $folder 'regression.log') -Tail 12;throw 'FP decompiler regression failed'}
Get-Content (Join-Path $folder 'guard.log') -Tail 1
Get-Content (Join-Path $folder 'regression.log') -Tail 2
