param(
    [switch]$RequireClang
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$checks = [System.Collections.Generic.List[object]]::new()

function Add-Check {
    param(
        [string]$Name,
        [bool]$Ok,
        [string]$Detail,
        [bool]$Required = $true
    )
    $checks.Add([pscustomobject]@{
        Name = $Name
        Status = if ($Ok) { "OK" } elseif ($Required) { "MISSING" } else { "WARN" }
        Detail = $Detail
        Required = $Required
        Ok = $Ok
    })
}

function Find-Tool {
    param([string]$Name, [string[]]$Candidates = @())
    $command = Get-Command $Name -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    foreach ($candidate in $Candidates) {
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    return $null
}

$python = Join-Path $root ".venv\Scripts\python.exe"
Add-Check "Python venv" (Test-Path -LiteralPath $python) $python

if (Test-Path -LiteralPath $python) {
    $version = & $python -c "import sys; print('.'.join(map(str, sys.version_info[:3])))"
    Add-Check "Python version" ($LASTEXITCODE -eq 0) $version
    & $python -c "import Crypto, capstone, construct, tabulate, tqdm, tomli" 2>$null
    Add-Check "Python deps" ($LASTEXITCODE -eq 0) "Crypto/capstone/construct/tabulate/tqdm/tomli"
}

$cmake = Find-Tool "cmake"
Add-Check "CMake" ([bool]$cmake) ($(if ($cmake) { $cmake } else { "not on PATH" }))

$vswhere = "C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
$vsPath = $null
if (Test-Path -LiteralPath $vswhere) {
    $vsPath = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
}
Add-Check "Visual Studio C++ tools" ([bool]$vsPath) ($(if ($vsPath) { $vsPath } else { "VC x64 tools not found" }))

$ninjaCandidates = @(
    "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe",
    "C:\Program Files\Microsoft Visual Studio\2022\BuildTools\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe"
)
$ninja = Find-Tool "ninja" $ninjaCandidates
Add-Check "Ninja" ([bool]$ninja) ($(if ($ninja) { $ninja } else { "not found" }))

$clangCandidates = @(
    "C:\Program Files\LLVM\bin\clang-cl.exe",
    "$env:LOCALAPPDATA\Programs\LLVM\bin\clang-cl.exe",
    "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Tools\Llvm\x64\bin\clang-cl.exe"
)
$clang = Find-Tool "clang-cl" $clangCandidates
Add-Check "clang-cl" ([bool]$clang) ($(if ($clang) { $clang } else { "required for lifted-game build" })) ([bool]$RequireClang)

$sdk = Join-Path $root "tools\ps3recomp-sdk\ps3recomp-v0.18.0-win-x64"
$sdkOk = Test-Path -LiteralPath (Join-Path $sdk "lib\ps3recomp_runtime.lib")
Add-Check "ps3recomp SDK" $sdkOk $sdk

$source = Join-Path $root "tools\ps3recomp\tools\ppu_lifter.py"
Add-Check "ps3recomp source" (Test-Path -LiteralPath $source) $source

$game = Join-Path $root "game\PS3导火索.zip"
Add-Check "Game archive" (Test-Path -LiteralPath $game) $game

$pkg = Join-Path $root "game\extracted\PS3导火索\PS3导火索\1游戏本体.pkg"
Add-Check "Base PKG" (Test-Path -LiteralPath $pkg) $pkg

$elf = Join-Path $root "game\work\NPUB30269\EBOOT.ELF"
Add-Check "Decrypted EBOOT.ELF" (Test-Path -LiteralPath $elf) $elf $false

$checks | Format-Table Name,Status,Detail -AutoSize

$missingRequired = @($checks | Where-Object { $_.Required -and -not $_.Ok })
if ($missingRequired.Count -gt 0) {
    Write-Host ""
    Write-Host "$($missingRequired.Count) required prerequisite(s) missing." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Required prerequisites are present." -ForegroundColor Green

