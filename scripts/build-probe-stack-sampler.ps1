param([ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='probe-stack-sampler-20261102')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing sampler build is preserved'}
$null=New-Item -ItemType Directory -Path $folder
$vs=& 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe' -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
& (Join-Path $vs.Trim() 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$line=Get-Content (Join-Path $root 'port/ds-ignition/build-release-probe/CMakeCache.txt') | Where-Object {$_ -match '^CMAKE_CXX_COMPILER:[^=]+='} | Select-Object -First 1
$compiler=($line -split '=',2)[1]
$source=Join-Path $PSScriptRoot 'fixtures/probe_stack_sampler.cpp'
$exe=Join-Path $folder 'probe_stack_sampler.exe';$pdb=Join-Path $folder 'probe_stack_sampler.pdb';$object=Join-Path $folder 'probe_stack_sampler.obj'
& $compiler /nologo /std:c++17 /EHsc /O2 /Zi /DUNICODE /D_UNICODE /DNOMINMAX $source "/Fo$object" "/Fe$exe" /link /DEBUG:FULL "/PDB:$pdb" dbghelp.lib kernel32.lib *> (Join-Path $folder 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $folder 'build.log') -Tail 18;throw 'Stack sampler build failed'}
& $exe --self-test *> (Join-Path $folder 'self-test.log')
if($LASTEXITCODE){Get-Content (Join-Path $folder 'self-test.log') -Tail 8;throw 'Snapshot unwind self-test failed'}
Get-Content (Join-Path $folder 'self-test.log') -Raw
