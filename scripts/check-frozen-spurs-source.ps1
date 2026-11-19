$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$powershell=@('scripts/run-vertex-compute-game-cohort.ps1','scripts/start-local-probe.ps1','scripts/check-frozen-spurs-source.ps1')
$python=@('scripts/prepare-frozen-research-build.py','scripts/test-frozen-research-build.py','scripts/verify-frozen-spurs-pair.py')
foreach($file in $powershell){
    $tokens=$null;$parseErrors=$null
    $null=[Management.Automation.Language.Parser]::ParseFile((Join-Path $root $file),[ref]$tokens,[ref]$parseErrors)
    if($parseErrors.Count){throw ($file+': '+($parseErrors.Message -join ', '))}
}
& .venv/Scripts/python.exe -c 'import ast,pathlib,sys; [ast.parse(pathlib.Path(p).read_text(encoding="utf-8-sig")) for p in sys.argv[1:]]; print("Python parsers passed:",len(sys.argv)-1)' @python
if($LASTEXITCODE){throw 'Python parser failed'}
& git diff --check -- scripts/start-local-probe.ps1 HANDOFF.md ACTIVE_WORK.md
if($LASTEXITCODE){throw 'Targeted diff failed'}
foreach($file in @($powershell)+@($python)+@('docs/performance/120hz-research/FROZEN_SPURS_PAIR.md')){
    if(Select-String -LiteralPath $file -Pattern '[ \t]+$' -Quiet){throw ('Trailing whitespace: '+$file)}
}
Write-Output ('PowerShell parsers passed: '+$powershell.Count+'; targeted whitespace checks passed')
