param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing packed guard evidence preserved'}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Existing game preserved'}
$null=New-Item -ItemType Directory -Path $output;$rows=@()
$unexpected='packed-normalized-missing-base-guard-20261113-01';$reason=''
try {& ./scripts/build-merged-performance-preview.ps1 -Name $unexpected -ResearchVertexPackedSimd}catch{$reason=$_.Exception.Message}
if($reason -notlike '*Packed normalization requires the selective SIMD research build*' -or (Test-Path ('artifacts/'+$unexpected)) -or (Test-Path ('port/ds-ignition/build-'+$unexpected))){throw 'Missing base mode accepted or output created'}
$rows+=@{case='packed-without-base-simd';reason=$reason;output_not_created=$true}
$name='packed-normalized-synthetic-launch-guard-20261113-01';$fixture=Join-Path $root ('artifacts/'+$name)
if(Test-Path -LiteralPath $fixture){throw 'Existing synthetic manifest preserved'}
$null=New-Item -ItemType Directory -Path $fixture
@{kind='Merged performance preview; not a play release';name=$name;research_vertex_packed_simd=$true;
  build_options=@{PORT_RSX_VERTEX_PACKED_SIMD='True'}}|ConvertTo-Json|Set-Content (Join-Path $fixture 'manifest.json')
$reason='';try{& ./scripts/start-merged-performance-preview.ps1 -Name $name -PrepareOnly}catch{$reason=$_.Exception.Message}
if($reason -notlike '*Packed normalization requires the isolated research cohort*'){throw ('Ordinary launcher failed guard: '+$reason)}
$rows+=@{case='synthetic-packed-only-ordinary-launch';reason=$reason;contains_game_executable=$false}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Unexpected game launch'}
@{rejected=$rows;no_game_launched=$true;performance_validated=$false}|ConvertTo-Json -Depth 5|Set-Content (Join-Path $output 'report.json')
