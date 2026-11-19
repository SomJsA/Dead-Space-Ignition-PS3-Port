param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing guard evidence is preserved'}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Run launch guards after gameplay ends'}
$null=New-Item -ItemType Directory -Path $output
$rows=@()
function Reject-Cohort([string]$Name,[string]$Frozen,[string]$Expected){
    $unexpected=Join-Path $output ($Name+'-unexpected-output')
    $reason=''
    try {
        & (Join-Path $PSScriptRoot 'run-vertex-compute-game-cohort.ps1') -Case HardwareCrack -Mode ControlClean -Suffix vlz `
            -OutputDirectory $unexpected -FrozenBuild $Frozen -UseFrozenExecutable -FrameLineage -SpuFloatRz 1 -MaxFps 120
    } catch {$reason=$_.Exception.Message}
    if($reason -notlike ('*'+$Expected+'*') -or (Test-Path -LiteralPath $unexpected)){throw ('Guard did not reject before output: '+$Name+' '+$reason)}
    [ordered]@{name=$Name;reason=$reason;no_output=$true}
}
$rows+=Reject-Cohort 'r10-no-observer' 'artifacts/vertex-compute-game-avx2-20261113-r10' 'no frame lineage observer'
$manifest=Get-Content 'artifacts/vertex-compute-game-avx2-20261113-r11/manifest.json' -Raw | ConvertFrom-Json
$manifest.research_frame_lineage=$false
$bad=Join-Path $output 'manifest-mismatch';$null=New-Item -ItemType Directory -Path $bad
$manifest|ConvertTo-Json -Depth 30|Set-Content (Join-Path $bad 'manifest.json')
$rows+=Reject-Cohort 'manifest-mismatch' $bad 'Frame lineage build mode differs'
# Deliberately no executable: even a broken guard cannot launch this fixture.
$name='frame-lineage-preview-guard-20261113-01'
$preview=Join-Path $root ('artifacts/'+$name)
if(Test-Path -LiteralPath $preview){throw 'Synthetic preview evidence already exists'}
$null=New-Item -ItemType Directory -Path $preview
$manifest.name=$name
foreach($key in @('research_vertex_compute','research_spurs_memset_reuse','research_geometry_rz_hoist')){$manifest.$key=$false}
foreach($key in @('PORT_RSX_VERTEX_COMPUTE','PORT_SPURS_JOB_CONTEXT_REUSE','PORT_GEOMETRY_LEAF_RZ_HOIST')){$manifest.build_options.$key='False'}
$manifest.research_frame_lineage=$true
$manifest|ConvertTo-Json -Depth 30|Set-Content (Join-Path $preview 'manifest.json')
$reason=''
try {& (Join-Path $PSScriptRoot 'start-merged-performance-preview.ps1') -Name $name -PrepareOnly}catch{$reason=$_.Exception.Message}
if($reason -notlike '*Frame lineage diagnostics require*'){throw ('Ordinary preview guard failed: '+$reason)}
$rows+=@{name='ordinary-preview';reason=$reason;no_executable=$true}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Unexpected game launched'}
[ordered]@{rejected=$rows;no_game_started=$true;synthetic_manifest_only=$preview;performance_validated=$false}|
    ConvertTo-Json -Depth 8|Set-Content (Join-Path $output 'report.json')
Write-Output 'Three lineage launch guards passed before output or game launch'
