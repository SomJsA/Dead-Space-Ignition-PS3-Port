param([ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='prepared-vertex-oracle-20261103')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing vertex oracle is preserved'}
$null=New-Item -ItemType Directory -Path $folder
$vs=& 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe' -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
& (Join-Path $vs.Trim() 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$line=Get-Content (Join-Path $root 'port/ds-ignition/build-release-probe/CMakeCache.txt') | Where-Object {$_ -match '^CMAKE_C_COMPILER:[^=]+='} | Select-Object -First 1
$compiler=($line -split '=',2)[1]
$video=Join-Path $root 'tools/ps3recomp/libs/video'
$source=Join-Path $PSScriptRoot 'fixtures/test-prepared-vertex-fetch.c'
$exe=Join-Path $folder 'prepared-vertex-oracle.exe'
& $compiler /nologo /TC /std:c17 /O2 /Ob1 /clang:-msse4.1 /clang:-ffp-contract=off "/I$video" "/I$root/tools/ps3recomp/include" $source (Join-Path $video 'rsx_vertex_fetch.c') "/Fo$folder/" "/Fe$exe" *> (Join-Path $folder 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $folder 'build.log') -Tail 14;throw 'Vertex oracle build failed'}
$saved=[Environment]::GetEnvironmentVariable('VP_NOFREQ','Process')
try{
    Remove-Item Env:VP_NOFREQ -ErrorAction SilentlyContinue
    & $exe *> (Join-Path $folder 'normal.log')
    if($LASTEXITCODE){Get-Content (Join-Path $folder 'normal.log') -Tail 12;throw 'Prepared vertex comparison failed'}
    $env:VP_NOFREQ='1'
    & $exe *> (Join-Path $folder 'nofreq.log')
    if($LASTEXITCODE){Get-Content (Join-Path $folder 'nofreq.log') -Tail 12;throw 'NOFREQ vertex comparison failed'}
}finally{
    if($null -eq $saved){Remove-Item Env:VP_NOFREQ -ErrorAction SilentlyContinue}else{$env:VP_NOFREQ=$saved}
}
Get-Content (Join-Path $folder 'normal.log') -Tail 4
Get-Content (Join-Path $folder 'nofreq.log') -Tail 1
