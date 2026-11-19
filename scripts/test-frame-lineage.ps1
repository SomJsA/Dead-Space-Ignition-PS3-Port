param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing observer evidence is preserved'}
$null=New-Item -ItemType Directory -Path $output
(Get-Process -Id $PID).PriorityClass='BelowNormal'
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$exe=Join-Path $output 'observer.exe'
$args=@('/nologo','/TC','/std:c17','/O2','/clang:-O3','/Z7',('/I'+(Join-Path $root 'tools/ps3recomp/libs/video')),
    ('/Fe'+$exe),('/Fo'+(Join-Path $output 'observer.obj')),(Join-Path $PSScriptRoot 'fixtures/test-frame-lineage.c'),
    '/link','/DEBUG','/INCREMENTAL:NO',('/PDB:'+(Join-Path $output 'observer.pdb')))
$args|ConvertTo-Json|Set-Content (Join-Path $output 'compile-command.json')
& $clang '-###' @args *> (Join-Path $output 'compiler-driver.log')
if($LASTEXITCODE){throw 'Compiler frontend inspection failed'}
& $clang @args *> (Join-Path $output 'compile.log')
if($LASTEXITCODE){throw 'Observer fixture compile failed'}
& (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'test-frame-lineage.py') --executable $exe --output (Join-Path $output runs)
if($LASTEXITCODE){throw 'Observer fixture verification failed'}
