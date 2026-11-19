param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing kick oracle is preserved'}
$null=New-Item -ItemType Directory -Path $output
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$exe=Join-Path $output 'kick.exe'
$args=@('/nologo','/TC','/std:c17','/O2','/clang:-O3','/Gy','/Gw','/Z7',('/I'+(Join-Path $root 'tools/ps3recomp/include')),
    ('/I'+(Join-Path $root 'tools/ps3recomp/libs/video')),('/Fe'+$exe),('/Fo'+(Join-Path $output 'kick.obj')),
    (Join-Path $PSScriptRoot 'fixtures/test-fifo-kick-wait-windows.c'),'/link','/DEBUG','/OPT:REF','/INCREMENTAL:NO',('/PDB:'+(Join-Path $output 'kick.pdb')))
$args|ConvertTo-Json|Set-Content (Join-Path $output 'command.json')
& $clang '-###' @args *> (Join-Path $output 'compiler-driver.log')
& $clang @args *> (Join-Path $output 'compile.log')
if($LASTEXITCODE){throw 'Kick oracle compile failed'}
$saved=$env:GCM_FIFO_KICK;$rows=@()
try {
    foreach($mode in @('0','1')){
        $env:GCM_FIFO_KICK=$mode;$log=Join-Path $output ('mode-'+$mode+'.log')
        & $exe *> $log
        if($LASTEXITCODE){throw ('Kick oracle failed: '+$mode)}
        $result=(Select-String -LiteralPath $log -Pattern '^\[kick-oracle\] (.+)$').Matches.Groups[1].Value|ConvertFrom-Json
        if($result.checks -ne 9 -or $result.failed -ne 0 -or @(Select-String -LiteralPath $log -Pattern '^\[PASS\]').Count -ne 22){throw 'Kick oracle coverage differs'}
        $rows+=$result
    }
} finally {$env:GCM_FIFO_KICK=$saved}
@{modes=$rows;executable_sha256=(Get-FileHash $exe).Hash.ToLowerInvariant();performance_validated=$false;goal_complete=$false}|
    ConvertTo-Json -Depth 6|Set-Content (Join-Path $output 'report.json')
