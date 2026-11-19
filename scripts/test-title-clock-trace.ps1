param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing clock observer correctness evidence is preserved'}
$null=New-Item -ItemType Directory -Path $output
& (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'extract-title-clock-oracle.py') --output $output
if($LASTEXITCODE){throw 'Clock function extraction failed'}
(Get-Process -Id $PID).PriorityClass='BelowNormal'
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$sdk=Join-Path $root 'tools/ps3recomp'
$rows=@()
foreach($mode in @(0,1)){
    $exe=Join-Path $output ('clock-'+$mode+'.exe')
    $args=@('/nologo','/TP','/std:c++20','/O2','/clang:-O3','/Gy','/Gw','/Z7',('/DRSX_FRAME_LINEAGE='+$mode),
        ('/I'+$output),
        ('/I'+(Join-Path $sdk include)),('/I'+(Join-Path $sdk 'runtime/ppu')),('/I'+(Join-Path $sdk 'libs/video')),
        ('/I'+(Join-Path $root 'port/ds-ignition/recompiled')),
        ('/Fe'+$exe),('/Fo'+(Join-Path $output ('clock-'+$mode+'.obj'))),(Join-Path $PSScriptRoot 'fixtures/test-title-clock-trace.cpp'),
        '/link','/DEBUG','/OPT:REF','/INCREMENTAL:NO',('/PDB:'+(Join-Path $output ('clock-'+$mode+'.pdb'))))
    $args|ConvertTo-Json|Set-Content (Join-Path $output ('clock-'+$mode+'-command.json'))
    & $clang '-###' @args *> (Join-Path $output ('clock-'+$mode+'-driver.log'))
    if($LASTEXITCODE){throw 'Clock compiler inspection failed'}
    & $clang @args *> (Join-Path $output ('clock-'+$mode+'-compile.log'))
    if($LASTEXITCODE){throw ('Clock fixture compile failed: '+$mode)}
    & $exe *> (Join-Path $output ('clock-'+$mode+'-result.json'))
    if($LASTEXITCODE){throw ('Clock fixture failed: '+$mode)}
    $r=Get-Content (Join-Path $output ('clock-'+$mode+'-result.json')) -Raw|ConvertFrom-Json
    $rows+=@{mode=$mode;result=$r;executable_sha256=(Get-FileHash $exe).Hash.ToLowerInvariant()}
}
[ordered]@{cases=$rows;performance_validated=$false;unique_game_frames_proven=$false;goal_complete=$false}|
    ConvertTo-Json -Depth 8|Set-Content (Join-Path $output 'report.json')
Write-Output 'Actual clock HLE full-context observer checks passed in default-off and research-on builds'
