param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
& ./.venv/Scripts/python.exe scripts/test-selective-vertex-simd.py --out $OutputDirectory
if($LASTEXITCODE){throw 'Selective SIMD oracle failed; actual compiler and native logs are preserved'}
