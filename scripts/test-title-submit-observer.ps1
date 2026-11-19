param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing submit observer oracle is preserved'}
$null=New-Item -ItemType Directory -Path $output
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe';$exe=Join-Path $output 'submit.exe'
$args=@('/nologo','/TP','/std:c++20','/O2','/clang:-O3','/Z7',('/I'+(Join-Path $root 'tools/ps3recomp/libs/video')),
    ('/Fe'+$exe),('/Fo'+(Join-Path $output 'submit.obj')),(Join-Path $PSScriptRoot 'fixtures/test-title-submit-observer.cpp'),
    '/link','/DEBUG','/INCREMENTAL:NO',('/PDB:'+(Join-Path $output 'submit.pdb')))
$args|ConvertTo-Json|Set-Content (Join-Path $output 'command.json')
& $clang '-###' @args *> (Join-Path $output 'compiler-driver.log')
& $clang @args *> (Join-Path $output 'compile.log')
if($LASTEXITCODE){throw 'Submit oracle compile failed'}
& $exe *> (Join-Path $output 'report.json')
if($LASTEXITCODE){throw 'Submit observer full-context oracle failed'}
