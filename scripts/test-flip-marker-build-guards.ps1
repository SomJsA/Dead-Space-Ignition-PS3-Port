param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing marker guard evidence is preserved'}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Existing game is preserved'}
$null=New-Item -ItemType Directory -Path $output
$rows=@()
foreach($case in @(@{name='old-r14';revision='r14';collect=$true},@{name='not-collecting';revision='r15';collect=$false})){
    $unexpected=Join-Path $output ($case.name+'-unexpected-output');$reason=''
    try {
        & ./scripts/run-vertex-compute-game-cohort.ps1 -Case HardwareCrack -Mode ControlClean -Suffix vmz `
            -OutputDirectory $unexpected -FrozenBuild ('artifacts/vertex-compute-game-avx2-20261113-'+$case.revision) `
            -UseFrozenExecutable -FrameLineage:$case.collect -FlipMarkerIdentity -SpuFloatRz 1 -MaxFps 120
    } catch {$reason=$_.Exception.Message}
    if($reason -notlike '*Flip marker identity requires a frozen marker lineage build*' -or (Test-Path -LiteralPath $unexpected)){throw ('Marker guard failed: '+$case.name+' '+$reason)}
    $rows+=@{case=$case.name;reason=$reason;output_not_created=$true}
}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Unexpected game launch'}
@{rejected=$rows;no_game_launched=$true;performance_validated=$false}|ConvertTo-Json -Depth 5|Set-Content (Join-Path $output 'report.json')
