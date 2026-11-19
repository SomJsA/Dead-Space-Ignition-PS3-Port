param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $output)){throw 'Choose a fresh artifacts directory'}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Keep guard tests separate from gameplay'}
$null=New-Item -ItemType Directory -Path $output
$rejected=$false;$negative=Join-Path $output 'must-not-launch'
try{
    & ./scripts/run-vertex-compute-game-cohort.ps1 -Case HardwareCrack -Mode ControlClean -Suffix vzz `
        -OutputDirectory $negative -FrozenBuild artifacts/vertex-compute-game-avx2-20261113-r10 `
        -UseFrozenExecutable -SpuFloatRz 0 -PrepareMode shared -MaxFps 120 -Seconds 10
}catch{
    if($_.Exception.Message -ne 'Geometry hoist game comparisons require the RZ1 baseline'){throw}
    $rejected=$true
}
if(-not $rejected -or (Test-Path -LiteralPath $negative) -or (Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue)){throw 'Incorrect RZ0 rejection/side effects'}
$baseline=& ./.venv/Scripts/python.exe scripts/prepare-frozen-research-build.py `
    --frozen-build artifacts/vertex-compute-game-avx2-20261113-r9 `
    --stage-name probe-freeze-vertex-compute-game-avx2-20261113-r9
if($LASTEXITCODE){throw 'Frozen r9 baseline revalidation failed'}
$baseline|Set-Content (Join-Path $output 'r9-baseline.json') -Encoding utf8
$identity=$baseline|ConvertFrom-Json
if($identity.executable_sha256 -ne '54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160'){throw 'Frozen baseline changed'}
[ordered]@{state='geometry_research_guard_checks_passed';rz0_rejected_before_launch=$true;
    no_game_or_output_created=$true;frozen_r9_baseline_revalidated=$true;performance_validated=$false}|
    ConvertTo-Json|Set-Content (Join-Path $output 'report.json') -Encoding utf8
Write-Output 'RZ0 rejected before launch; frozen r9 baseline identity unchanged'
