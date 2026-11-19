param([ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='present-diagnostics-oracle-20261103')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing Present oracle is preserved'}
$null=New-Item -ItemType Directory -Path $folder
$vs=& 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe' -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
& (Join-Path $vs.Trim() 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$line=Get-Content (Join-Path $root 'port/ds-ignition/build-release-probe/CMakeCache.txt') | Where-Object {$_ -match '^CMAKE_C_COMPILER:[^=]+='} | Select-Object -First 1
$compiler=($line -split '=',2)[1]
$source=Join-Path $PSScriptRoot 'fixtures/test-d3d12-present-diagnostics.c'
$exe=Join-Path $folder 'present-diagnostics-oracle.exe'
& $compiler /nologo /TC /std:c17 /O2 "/I$root/tools/ps3recomp/libs/video" $source "/Fo$folder/fixture.obj" "/Fe$exe" /link user32.lib *> (Join-Path $folder 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $folder 'build.log') -Tail 12;throw 'Present oracle build failed'}
& $exe (Join-Path $folder 'emitted-records.log') *> (Join-Path $folder 'test.log')
if($LASTEXITCODE){Get-Content (Join-Path $folder 'test.log') -Tail 12;throw 'Present oracle failed'}
Get-Content (Join-Path $folder 'test.log') -Tail 2
