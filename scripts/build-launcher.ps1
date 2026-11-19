param([string]$OutputDirectory='artifacts/launcher',[switch]$Ensure)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$out=[IO.Path]::GetFullPath((Join-Path $root $OutputDirectory))
New-Item -ItemType Directory -Force -Path $out|Out-Null
$compiler=Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
$exe=Join-Path $out 'IgnitionLauncher.exe'
$buildRecord=Join-Path $out 'build.json'
if($Ensure -and (Test-Path -LiteralPath $exe) -and (Test-Path -LiteralPath $buildRecord)){
    $previous=Get-Content -LiteralPath $buildRecord -Raw|ConvertFrom-Json
    if($previous.source_sha256 -ceq (Get-FileHash (Join-Path $root 'launcher/IgnitionLauncher.cs')).Hash.ToLowerInvariant() -and
       $previous.sha256 -ceq (Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant()){Write-Output $exe;return}
}
& $compiler /nologo /target:winexe /optimize+ /platform:x64 /utf8output /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Core.dll `
    "/out:$exe" (Join-Path $root 'launcher/IgnitionLauncher.cs') *> (Join-Path $out 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $out 'build.log') -Tail 15;throw 'Launcher compilation failed'}
[ordered]@{executable=$exe;sha256=(Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant();source_sha256=(Get-FileHash (Join-Path $root 'launcher/IgnitionLauncher.cs')).Hash.ToLowerInvariant()}|ConvertTo-Json|Set-Content (Join-Path $out 'build.json') -Encoding utf8
Write-Output $exe
