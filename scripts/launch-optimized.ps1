# Legacy Windows PowerShell entry point: find a real PowerShell 7.4+ runtime.
param([switch]$PrepareOnly,
    [ValidatePattern('^optimized-play-release(?:-[A-Za-z0-9_-]+)?$')][string]$ReleaseName='optimized-play-release-v2-20261102',
    [ValidateSet(1,2,3)][int]$RenderScale=1,
    [ValidateSet(30,60)][int]$MaxFps=30,
    [ValidateSet('windowed','borderless')][string]$WindowMode='windowed',
    [ValidateSet('auto','keyboard','gamepad')][string]$InputMode='auto')
$ErrorActionPreference='Stop'
$candidates=New-Object 'System.Collections.Generic.List[string]'
$command=Get-Command pwsh.exe -ErrorAction SilentlyContinue
if($command -and $command.Source){$candidates.Add($command.Source)}
foreach($base in @($env:ProgramFiles,$env:LOCALAPPDATA)){
    foreach($relative in @('PowerShell/7/pwsh.exe','Programs/PowerShell/7/pwsh.exe')){
        $candidates.Add((Join-Path $base $relative))
    }
}
if(Get-Command Get-AppxPackage -ErrorAction SilentlyContinue){
    foreach($package in Get-AppxPackage -Name 'OpenAI.CodexPrimaryRuntime*' -ErrorAction SilentlyContinue | Sort-Object Version -Descending){
        if($package.InstallLocation){$candidates.Add((Join-Path $package.InstallLocation 'dependencies/native/powershell/pwsh.exe'))}
    }
}
$runtime=$null
foreach($candidate in $candidates | Select-Object -Unique){
    if(-not(Test-Path -LiteralPath $candidate)){continue}
    $version=(Get-Item -LiteralPath $candidate).VersionInfo.FileVersion
    if($version -and [version]$version -ge [version]'7.4'){$runtime=$candidate;break}
}
if(-not $runtime){throw 'PowerShell 7.4+ was not found; the game launcher requires the installed native runtime.'}
$arguments=@('-NoProfile','-ExecutionPolicy','Bypass','-File',(Join-Path $PSScriptRoot 'play-optimized.ps1'),'-ReleaseName',$ReleaseName,
    '-RenderScale',[string]$RenderScale,'-MaxFps',[string]$MaxFps,'-WindowMode',$WindowMode,'-InputMode',$InputMode)
if($PrepareOnly){$arguments+='-PrepareOnly'}
& $runtime @arguments
exit $LASTEXITCODE
