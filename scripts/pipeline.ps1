param(
    [Parameter(Mandatory)]
    [ValidateSet("Load", "Lift", "Spu")]
    [string]$Action,

    [Parameter(Mandatory)]
    [string]$Elf
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$toolkit = Join-Path $root "tools\ps3recomp"
$elfPath = (Resolve-Path -LiteralPath $Elf).Path
$analysisDir = Join-Path $root "analysis"
$recompiledDir = Join-Path $root "port\ds-ignition\recompiled"
$spuDir = Join-Path $root "port\ds-ignition\spu"

if (-not (Test-Path -LiteralPath $python)) {
    throw "Python venv missing. Run: python -m venv .venv"
}

New-Item -ItemType Directory -Force -Path $analysisDir, $recompiledDir, $spuDir | Out-Null
$base = [IO.Path]::GetFileNameWithoutExtension($elfPath)

switch ($Action) {
    "Load" {
        & $python (Join-Path $toolkit "tools\ppu_loader.py") $elfPath -o $analysisDir
    }
    "Lift" {
        $functions = Join-Path $analysisDir "$base.functions.json"
        $imports = Join-Path $analysisDir "$base.imports.json"
        if (-not (Test-Path -LiteralPath $functions) -or -not (Test-Path -LiteralPath $imports)) {
            throw "Run -Action Load first; expected $functions and $imports"
        }
        & $python (Join-Path $toolkit "tools\ppu_lifter.py") $elfPath `
            --functions $functions `
            --hle-stubs $imports `
            --output $recompiledDir
    }
    "Spu" {
        & $python (Join-Path $toolkit "tools\extract_spu_images.py") $elfPath `
            --output (Join-Path $spuDir "images")
    }
}

if ($LASTEXITCODE -ne 0) {
    throw "$Action failed with exit code $LASTEXITCODE"
}

