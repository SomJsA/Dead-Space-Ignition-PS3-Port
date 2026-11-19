$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$scripts=@('scripts/test-vertex-fresh-budget.ps1','scripts/check-vertex-fresh-source.ps1','scripts/check-vertex-runtime-build.ps1',
    'scripts/run-vertex-compute-game-cohort.ps1','scripts/sample-probe-stack.ps1')
foreach($file in $scripts){
    $tokens=$null;$parseErrors=$null
    $null=[Management.Automation.Language.Parser]::ParseFile((Join-Path $root $file),[ref]$tokens,[ref]$parseErrors)
    if($parseErrors.Count){throw ($file+': '+($parseErrors.Message -join ', '))}
}
& .venv/Scripts/python.exe -c 'import ast,pathlib; files=["scripts/verify-vertex-fresh-evidence.py","scripts/archive-vertex-compute-session.py","scripts/analyze-probe-stack-gaps.py"]; [ast.parse(pathlib.Path(p).read_text(encoding="utf-8-sig")) for p in files]; print("Python AST passed:",len(files))'
if($LASTEXITCODE){throw 'Python parse failed'}
& git -C tools/ps3recomp diff --check -- libs/video/rsx_vertex_batch.c libs/video/rsx_vertex_batch.h libs/video/rsx_d3d12_vertex_producer.inc
if($LASTEXITCODE){throw 'SDK diff whitespace check failed'}
$native=@('tools/ps3recomp/libs/video/rsx_vertex_batch.c','tools/ps3recomp/libs/video/rsx_vertex_batch.h',
    'tools/ps3recomp/libs/video/rsx_d3d12_vertex_producer.inc','scripts/fixtures/test-vertex-fresh-budget.c')
foreach($file in @($scripts)+$native){if(Select-String -LiteralPath $file -Pattern '[ 	]+$' -Quiet){throw ('Trailing whitespace: '+$file)}}
Write-Output ('PowerShell parse passed: '+$scripts.Count+'; targeted SDK and untracked source whitespace checks passed.')
