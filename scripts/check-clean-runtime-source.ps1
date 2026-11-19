$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$scripts=@('scripts/run-vertex-compute-game-cohort.ps1','scripts/test-spu-ls-reset-model.ps1','scripts/check-clean-runtime-source.ps1')
foreach($file in $scripts){
    $tokens=$null;$parseErrors=$null
    $null=[Management.Automation.Language.Parser]::ParseFile((Join-Path $root $file),[ref]$tokens,[ref]$parseErrors)
    if($parseErrors.Count){throw ($file+': '+($parseErrors.Message -join ', '))}
}
& .venv/Scripts/python.exe -c 'import ast,pathlib; files=["scripts/verify-native-path-baseline.py","scripts/archive-vertex-compute-session.py","scripts/test-renderer-debug-scope.py","scripts/research-experiment.py"]; [ast.parse(pathlib.Path(p).read_text(encoding="utf-8-sig")) for p in files]; print("Python AST passed:",len(files))'
if($LASTEXITCODE){throw 'Python parse failed'}
& git diff --check -- scripts/run-vertex-compute-game-cohort.ps1 scripts/archive-vertex-compute-session.py scripts/research-experiment.py
if($LASTEXITCODE){throw 'Project targeted diff failed'}
foreach($file in @($scripts)+@('scripts/fixtures/test-spu-ls-reset-model.c','scripts/verify-native-path-baseline.py')){if(Select-String -LiteralPath $file -Pattern '[ 	]+$' -Quiet){throw ('Trailing whitespace: '+$file)}}
Write-Output ('PowerShell parse passed: '+$scripts.Count+'; targeted and untracked source whitespace checks passed.')
