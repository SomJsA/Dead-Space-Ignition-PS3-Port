param()
$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$cohort='artifacts/packed-normalized-hc-20261113-01'
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Existing game preserved'}
& ./scripts/validate-vertex-compute-cohort.ps1 -OutputDirectory $cohort -FrozenBuild artifacts/vertex-compute-game-avx2-20261113-r19
& ./.venv/Scripts/python.exe scripts/analyze-flip-marker-lineage.py --trace ($cohort+'/frame-lineage.jsonl') --window-analysis ($cohort+'/frame-lineage-analysis.json') --require-complete --out ($cohort+'/flip-marker-analysis.json')
if($LASTEXITCODE){throw 'Offline HC marker analysis failed'}
& ./.venv/Scripts/python.exe scripts/analyze-fifo-submit-scope.py --trace ($cohort+'/frame-lineage.jsonl') --marker-analysis ($cohort+'/flip-marker-analysis.json') --out ($cohort+'/fifo-submit-analysis.json')
if($LASTEXITCODE){throw 'Offline HC submit analysis failed'}
