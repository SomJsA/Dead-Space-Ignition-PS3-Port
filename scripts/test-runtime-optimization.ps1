param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$ninja=Join-Path $vs 'Common7/IDE/CommonExtensions/Microsoft/CMake/Ninja/ninja.exe'
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$cmake=(Get-Command cmake.exe -ErrorAction Stop).Source
& (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'test-runtime-optimization.py') `
    --cmake $cmake --ninja $ninja --clang $clang --out $OutputDirectory
if($LASTEXITCODE){throw 'Actual project optimization configuration audit failed; retained build/logs identify the stage'}
