param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing title clock guard evidence is preserved'}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Run launch guards after games stop'}
$null=New-Item -ItemType Directory -Path $output
$rows=@()
foreach($case in @(@{name='old-build';build='r11';lineage=$true;game='HardwareCrack'},
                  @{name='not-collecting';build='r13';lineage=$false;game='HardwareCrack'},
                  @{name='wrong-game';build='r13';lineage=$true;game='TraceRoute'})){
    $unexpected=Join-Path $output ($case.name+'-unexpected-output')
    $reason=''
    try {
        & (Join-Path $PSScriptRoot 'run-vertex-compute-game-cohort.ps1') -Case $case.game -Mode ControlClean -Suffix vtz `
            -OutputDirectory $unexpected -FrozenBuild ('artifacts/vertex-compute-game-avx2-20261113-'+$case.build) `
            -UseFrozenExecutable -FrameLineage:$case.lineage -TitleClockObservation -SpuFloatRz 1 -MaxFps 120
    } catch {$reason=$_.Exception.Message}
    if($reason -notlike '*frozen title-clock lineage build*' -or (Test-Path -LiteralPath $unexpected)){throw ('Title clock guard failed: '+$case.name+' '+$reason)}
    $rows+=@{case=$case.name;reason=$reason;no_output_created=$true}
}
$prepared=@()
foreach($revision in @('r11','r13')){
    $result=& ./.venv/Scripts/python.exe scripts/prepare-frozen-research-build.py --frozen-build ('artifacts/vertex-compute-game-avx2-20261113-'+$revision) --stage-name ('probe-freeze-vertex-compute-game-avx2-20261113-'+$revision)
    if($LASTEXITCODE){throw 'Frozen title clock/baseline preparation failed'}
    $prepared+=@{revision=$revision;identity=($result|ConvertFrom-Json)}
}
$bad=& ./.venv/Scripts/python.exe scripts/prepare-frozen-research-build.py --frozen-build artifacts/vertex-compute-game-avx2-20261113-r12 --stage-name probe-freeze-vertex-compute-game-avx2-20261113-r12 2> (Join-Path $output 'rejected-r12.stderr.log')
if($LASTEXITCODE -eq 0 -or -not(Select-String -LiteralPath (Join-Path $output 'rejected-r12.stderr.log') -Pattern 'Frozen title clock compile proof missing' -Quiet)){throw 'Incomplete r12 was not rejected'}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Unexpected game launch'}
[ordered]@{rejected=$rows;prepared=$prepared;no_game_launched=$true;performance_validated=$false}|
    ConvertTo-Json -Depth 12|Set-Content (Join-Path $output 'report.json')
Write-Output 'Three title-clock launch guards and frozen r11/r13 preparation passed'
