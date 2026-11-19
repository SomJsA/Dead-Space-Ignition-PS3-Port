param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing submit guards preserved'}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Existing game preserved'}
$null=New-Item -ItemType Directory -Path $output;$rows=@()
foreach($case in @(@{name='old-r15';revision='r15';collect=$true},@{name='not-collecting';revision='r17';collect=$false})){
    $unexpected=Join-Path $output ($case.name+'-unexpected-output');$reason=''
    try {
        & ./scripts/run-vertex-compute-game-cohort.ps1 -Case HardwareCrack -Mode ControlClean -Suffix vsz `
            -OutputDirectory $unexpected -FrozenBuild ('artifacts/vertex-compute-game-avx2-20261113-'+$case.revision) `
            -UseFrozenExecutable -FrameLineage:$case.collect -FlipMarkerIdentity:$case.collect -FifoSubmitScope -SpuFloatRz 1 -MaxFps 120
    } catch {$reason=$_.Exception.Message}
    if($reason -notlike '*FIFO submit scope requires a frozen submit lineage build*' -or (Test-Path -LiteralPath $unexpected)){throw ('Submit guard failed '+$case.name+' '+$reason)}
    $rows+=@{case=$case.name;reason=$reason;output_not_created=$true}
}
$name='fifo-kick-synthetic-launch-guard-20261113-01';$fixture=Join-Path $root ('artifacts/'+$name)
if(Test-Path -LiteralPath $fixture){throw 'Existing synthetic manifest preserved'}
$null=New-Item -ItemType Directory -Path $fixture
@{kind='Merged performance preview; not a play release';name=$name;research_fifo_kick_wait=$true;
  build_options=@{PORT_RSX_FIFO_KICK_WAIT='True'}}|ConvertTo-Json|Set-Content (Join-Path $fixture 'manifest.json')
$reason=''
try {& ./scripts/start-merged-performance-preview.ps1 -Name $name -PrepareOnly}catch{$reason=$_.Exception.Message}
if($reason -notlike '*FIFO kick wait research requires the isolated research cohort*'){throw ('Ordinary launcher guard failed '+$reason)}
$rows+=@{case='synthetic-kick-only-ordinary-launch';reason=$reason;fixture=$fixture;contains_game_executable=$false}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Unexpected game launch'}
@{rejected=$rows;no_game_launched=$true;performance_validated=$false}|ConvertTo-Json -Depth 5|Set-Content (Join-Path $output 'report.json')
