# ABBA throughput comparison; normal scenes run only after reviewing headroom.
# Neither phase replaces a user release or writes gameplay memory.
param([ValidateSet('Headroom','OtherGames','Normal')][string]$Phase='Headroom')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location -LiteralPath $root
$baseline='artifacts/avx2-compat-frozen-build-20261103.json'
$candidate='artifacts/avx2-runtime-simd-frozen-build-20261103.json'
$baselineIsa='artifacts/avx2-compat-linked-isa-20261103.json'
$candidateIsa='artifacts/avx2-runtime-simd-linked-isa-20261103.json'
$cases=if($Phase -eq 'Headroom'){
 @(@('HardwareCrack','hc-stress-60-x-20261103',$baseline,$baselineIsa),
   @('HardwareCrack','hc-stress-60-y-20261103',$candidate,$candidateIsa),
   @('HardwareCrack','hc-stress-60-z-20261103',$candidate,$candidateIsa),
   @('HardwareCrack','hc-stress-60-aa-20261103',$baseline,$baselineIsa))
}elseif($Phase -eq 'OtherGames'){
 @(@('SystemOverride','so-stress-60-w-20261103',$baseline,$baselineIsa),
   @('SystemOverride','so-stress-60-x-20261103',$candidate,$candidateIsa),
   @('TraceRoute','tr-stress-60-w-20261103',$baseline,$baselineIsa),
   @('TraceRoute','tr-stress-60-x-20261103',$candidate,$candidateIsa))
}else{
 @(@('HardwareCrack','hc-stress-30-s-20261103',$candidate,$candidateIsa),
   @('SystemOverride','so-stress-30-q-20261103',$candidate,$candidateIsa),
   @('TraceRoute','tr-stress-30-r-20261103',$candidate,$candidateIsa))
}
$summary=Join-Path $root ('artifacts/avx2-runtime-simd-'+$Phase.ToLowerInvariant()+'-20261103.json')
if(Test-Path -LiteralPath $summary){throw 'Existing comparison evidence is preserved'}
foreach($case in $cases){
 if(Test-Path -LiteralPath (Join-Path $root ('artifacts/profiles/'+$case[1]))){throw ('Private profile already exists: '+$case[1])}
 $manifest=Get-Content -LiteralPath $case[2] -Raw|ConvertFrom-Json
 $isa=Get-Content -LiteralPath $case[3] -Raw|ConvertFrom-Json
 if((Get-FileHash -LiteralPath $manifest.executable).Hash.ToLowerInvariant() -cne $manifest.executable_sha256 -or
    $isa.executable_sha256 -cne $manifest.executable_sha256 -or $isa.avx512_candidate_count -ne 0){throw 'Frozen comparison binary or ISA evidence differs'}
}
$cap=if($Phase -eq 'Normal'){30}else{60}
$rows=@()
foreach($case in $cases){
 $profile=$case[1];$manifest=Get-Content -LiteralPath $case[2] -Raw|ConvertFrom-Json
 & ./scripts/fixtures/gameplay-stress-cohort-20261102.ps1 -Case $case[0] -Profile $profile -MaxFps $cap -Seconds 30 -Executable $manifest.executable -DiskCache artifacts/prepared-vertex-runtime-cache-20261103 -ShaderPreload -AsyncFileControls -CpuTimeline -GpuTimestamps -FrameGapMs 50 -LookupAddressFilter 1 -InlineAddressFilter 0 *> ('artifacts/'+$profile+'-driver.log')
 $analysis='artifacts/'+$profile+'-avx2-analysis.json'
 & ./.venv/Scripts/python.exe scripts/analyze-probe-avx2.py ('artifacts/'+$profile+'-measurement/report.json') --frozen-build $case[2] --isa-audit $case[3] --out $analysis
 if($LASTEXITCODE){throw ('Native AVX2 runtime comparison failed: '+$profile)}
 $row=Get-Content -LiteralPath $analysis -Raw|ConvertFrom-Json
 $rows+=@($row.trials)
}
@{kind='AVX2 interpreter SIMD native comparison; provisional, selected hidden scenes only';phase=$Phase;trials=$rows}|ConvertTo-Json -Depth 15|Set-Content -LiteralPath $summary -Encoding utf8
