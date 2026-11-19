$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$powershell=@('scripts/run-vertex-compute-game-cohort.ps1','scripts/recheck-scoped-rz-o3.ps1','scripts/check-scoped-rz-source.ps1')
$python=@('scripts/freeze-scoped-rz-source.py','scripts/verify-scoped-rz-recheck.py')
foreach($file in $powershell){
    $tokens=$null;$parseErrors=$null
    $null=[Management.Automation.Language.Parser]::ParseFile((Join-Path $root $file),[ref]$tokens,[ref]$parseErrors)
    if($parseErrors.Count){throw ($file+': '+($parseErrors.Message -join ', '))}
}
& .venv/Scripts/python.exe -c 'import ast,pathlib,sys; [ast.parse(pathlib.Path(p).read_text(encoding="utf-8-sig")) for p in sys.argv[1:]]; print("Python parsers passed:",len(sys.argv)-1)' @python
if($LASTEXITCODE){throw 'Python parser failed'}
& git diff --check -- HANDOFF.md ACTIVE_WORK.md
if($LASTEXITCODE){throw 'Targeted diff failed'}
foreach($file in @($powershell)+@($python)+@('docs/performance/120hz-research/SCOPED_RZ_RECHECK.md')){
    if(Select-String -LiteralPath $file -Pattern '[ \t]+$' -Quiet){throw ('Trailing whitespace: '+$file)}
}
Write-Output ('PowerShell parsers passed: '+$powershell.Count+'; targeted whitespace checks passed')
