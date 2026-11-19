param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing selective SIMD guard evidence preserved'}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Existing game preserved'}
$null=New-Item -ItemType Directory -Path $output
$unexpected=Join-Path $output 'unexpected-cohort';$reason=''
try {
    & ./scripts/run-vertex-compute-game-cohort.ps1 -Case HardwareCrack -Mode ControlClean -Suffix vxz `
        -OutputDirectory $unexpected -FrozenBuild artifacts/vertex-compute-game-avx2-20261113-r17 `
        -UseFrozenExecutable -FrameLineage -FlipMarkerIdentity -FifoSubmitScope -SpuFloatRz 1 -VertexSimd 1 -MaxFps 120
} catch {$reason=$_.Exception.Message}
if($reason -notlike '*Selective vertex SIMD requires a frozen SSSE3 research build*' -or (Test-Path -LiteralPath $unexpected)){
    throw ('Old frozen build accepted or wrong rejection: '+$reason)
}
$rows=@(@{case='r17-with-runtime-simd1';reason=$reason;output_not_created=$true})
$name='selective-vertex-synthetic-launch-guard-20261113-01';$fixture=Join-Path $root ('artifacts/'+$name)
if(Test-Path -LiteralPath $fixture){throw 'Existing synthetic manifest preserved'}
$null=New-Item -ItemType Directory -Path $fixture
@{kind='Merged performance preview; not a play release';name=$name;research_vertex_fetch_simd=$true;
  build_options=@{PORT_RSX_VERTEX_SIMD='True'}}|ConvertTo-Json|Set-Content (Join-Path $fixture 'manifest.json')
$reason=''
try {& ./scripts/start-merged-performance-preview.ps1 -Name $name -PrepareOnly}catch{$reason=$_.Exception.Message}
if($reason -notlike '*Selective vertex SIMD requires the isolated research cohort*'){throw ('Ordinary launcher guard failed '+$reason)}
$rows+=@{case='synthetic-simd-only-ordinary-launch';reason=$reason;fixture=$fixture;contains_game_executable=$false}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Unexpected game launch'}
@{rejected=$rows;no_game_launched=$true;performance_validated=$false}|ConvertTo-Json -Depth 5|Set-Content (Join-Path $output 'report.json')
