param([ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='rtsc-shader-oracle-20261103')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing oracle build is preserved'}
$null=New-Item -ItemType Directory -Path $folder
$vs=& 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe' -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
& (Join-Path $vs.Trim() 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$line=Get-Content (Join-Path $root 'port/ds-ignition/build-release-probe/CMakeCache.txt') | Where-Object {$_ -match '^CMAKE_C_COMPILER:[^=]+='} | Select-Object -First 1
$compiler=($line -split '=',2)[1]
$video=Join-Path $root 'tools/ps3recomp/libs/video'
$source=Join-Path $PSScriptRoot 'fixtures/rtsc-shader-oracle.c'
$dll=Join-Path $folder 'rtsc-shader-oracle.dll'
Push-Location $folder
try {
    & $compiler /nologo /TC /std:c11 /O2 /LD "/I$video" "/I$root/tools/ps3recomp/include" $source (Join-Path $video 'rsx_fp_decompiler.c') (Join-Path $video 'rsx_vp_decompiler.c') "/Fe$dll" *> (Join-Path $folder 'build.log')
    if($LASTEXITCODE){Get-Content (Join-Path $folder 'build.log') -Tail 12;throw 'RTSC oracle build failed'}
} finally {Pop-Location}
$sources=@($source,(Join-Path $video 'rsx_fp_decompiler.c'),(Join-Path $video 'rsx_vp_decompiler.c'))
$manifest=[ordered]@{compiler=$compiler;dll=$dll;sha256=(Get-FileHash -LiteralPath $dll -Algorithm SHA256).Hash.ToLowerInvariant();sources=@($sources | ForEach-Object {@{path=$_;sha256=(Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash.ToLowerInvariant()}})}
$manifest | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $folder 'build-manifest.json') -Encoding utf8
[pscustomobject]$manifest | Select-Object dll,sha256
