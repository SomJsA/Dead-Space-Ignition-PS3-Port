param([ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='gpu-timing-oracle-20261103')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing GPU oracle is preserved'}
$null=New-Item -ItemType Directory -Path $folder
$vs=& 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe' -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
& (Join-Path $vs.Trim() 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$line=Get-Content (Join-Path $root 'port/ds-ignition/build-release-probe/CMakeCache.txt') | Where-Object {$_ -match '^CMAKE_C_COMPILER:[^=]+='} | Select-Object -First 1
$compiler=($line -split '=',2)[1]
$source=Join-Path $PSScriptRoot 'fixtures/test-d3d12-gpu-timing.c'
$exe=Join-Path $folder 'gpu-timing-oracle.exe'
& $compiler /nologo /TC /std:c11 /O2 "/I$root/tools/ps3recomp/libs/video" $source "/Fo$folder/fixture.obj" "/Fe$exe" /link d3d12.lib dxgi.lib *> (Join-Path $folder 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $folder 'build.log') -Tail 14;throw 'GPU oracle build failed'}
& $exe *> (Join-Path $folder 'test.log')
if($LASTEXITCODE){Get-Content (Join-Path $folder 'test.log') -Tail 14;throw 'GPU oracle test failed'}
Get-Content (Join-Path $folder 'test.log') -Tail 5
