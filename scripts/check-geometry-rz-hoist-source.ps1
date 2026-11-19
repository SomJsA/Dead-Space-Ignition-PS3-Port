$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$ps=@('scripts/replay-geometry-caller.ps1','scripts/test-geometry-rz-leaf.ps1','scripts/test-geometry-rz-build-guards.ps1',
    'scripts/build-merged-performance-preview.ps1','scripts/start-merged-performance-preview.ps1',
    'scripts/run-vertex-compute-game-cohort.ps1','scripts/check-geometry-rz-hoist-source.ps1')
$py=@('scripts/prepare-frozen-research-build.py','scripts/inspect-geometry-hoist-codegen.py','scripts/verify-geometry-rz-hoist.py')
foreach($file in $ps){
    $tokens=$null;$parseErrors=$null
    $null=[Management.Automation.Language.Parser]::ParseFile((Join-Path $root $file),[ref]$tokens,[ref]$parseErrors)
    if($parseErrors.Count){throw ($file+': '+($parseErrors.Message -join ', '))}
}
& .venv/Scripts/python.exe -c 'import ast,pathlib,sys; [ast.parse(pathlib.Path(p).read_text(encoding="utf-8-sig")) for p in sys.argv[1:]]; print("Python parsers passed:",len(sys.argv)-1)' @py
if($LASTEXITCODE){throw 'Python parser failed'}
& git diff --check -- scripts/replay-geometry-caller.ps1 HANDOFF.md ACTIVE_WORK.md
if($LASTEXITCODE){throw 'Targeted diff failed'}
foreach($file in @($ps)+@($py)+@('docs/performance/120hz-research/GEOMETRY_RZ_HOIST.md','docs/performance/120hz-research/SCOPED_RZ_RECHECK.md')){
    if(Select-String -LiteralPath $file -Pattern '[ \t]+$' -Quiet){throw ('Trailing whitespace: '+$file)}
}
Write-Output ('PowerShell parsers passed: '+$ps.Count+'; targeted whitespace checks passed')
