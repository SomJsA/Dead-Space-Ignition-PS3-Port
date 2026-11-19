$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$files=@('scripts/test-spurs-memset-reuse.ps1','scripts/build-port.ps1','scripts/build-merged-performance-preview.ps1',
    'scripts/run-vertex-compute-game-cohort.ps1','scripts/start-merged-performance-preview.ps1','scripts/check-spurs-memset-source.ps1')
foreach($file in $files){
    $tokens=$null;$parseErrors=$null
    $null=[Management.Automation.Language.Parser]::ParseFile((Join-Path $root $file),[ref]$tokens,[ref]$parseErrors)
    if($parseErrors.Count){throw ($file+': '+($parseErrors.Message -join ', '))}
}
& .venv/Scripts/python.exe -c 'import ast,pathlib; ast.parse(pathlib.Path("scripts/verify-spurs-memset-evidence.py").read_text(encoding="utf-8-sig")); print("Evidence verifier AST passed")'
if($LASTEXITCODE){throw 'Python parser failed'}
& git diff --check -- port/ds-ignition/CMakeLists.txt scripts/build-port.ps1 HANDOFF.md ACTIVE_WORK.md
if($LASTEXITCODE){throw 'Project targeted diff failed'}
& git -C tools/ps3recomp diff --check -- runtime/spu/spurs_job.c
if($LASTEXITCODE){throw 'SDK targeted diff failed'}
foreach($file in @($files)+@('scripts/fixtures/test-spurs-memset-reuse.c','scripts/verify-spurs-memset-evidence.py',
    'docs/performance/120hz-research/SPURS_MEMSET_REUSE.md')){
    if(Select-String -LiteralPath $file -Pattern '[ \t]+$' -Quiet){throw ('Trailing whitespace: '+$file)}
}
Write-Output ('PowerShell parsers passed: '+$files.Count+'; targeted whitespace checks passed')
