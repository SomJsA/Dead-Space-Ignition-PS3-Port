# Same frozen executable and original SO scene; no suspended-thread samplers.
# 0 / 2 / 1 / 0 separates return-only observation from DXGI statistic getters.
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location -LiteralPath $root
$manifest='artifacts/present-return-only-frozen-build-20261103.json'
$audit='artifacts/present-return-only-linked-isa-20261103.json'
$build=Get-Content -LiteralPath $manifest -Raw|ConvertFrom-Json
$isa=Get-Content -LiteralPath $audit -Raw|ConvertFrom-Json
if((Get-FileHash -LiteralPath $build.executable).Hash.ToLowerInvariant() -cne $build.executable_sha256 -or
   $isa.executable_sha256 -cne $build.executable_sha256 -or $isa.avx512_candidate_count -ne 0){throw 'Frozen diagnostic binary or ISA audit differs'}
$cases=@(@('so-stress-30-s-20261103','0'),@('so-stress-30-t-20261103','2'),@('so-stress-30-u-20261103','1'),@('so-stress-30-v-20261103','0'))
$summary='artifacts/present-return-only-cohort-20261103.json'
if(Test-Path -LiteralPath $summary){throw 'Existing diagnostic cohort is preserved'}
foreach($case in $cases){if(Test-Path -LiteralPath ('artifacts/profiles/'+$case[0])){throw ('Private profile already exists: '+$case[0])}}
$rows=@()
foreach($case in $cases){
 $profile=$case[0];$mode=$case[1]
 $requested=if($mode -eq '0'){'1'}else{$mode}
 & ./scripts/fixtures/gameplay-stress-cohort-20261102.ps1 -Case SystemOverride -Profile $profile -MaxFps 30 -Seconds 30 -Executable $build.executable -DiskCache artifacts/prepared-vertex-runtime-cache-20261103 -ShaderPreload -AsyncFileControls -CpuTimeline -GpuTimestamps -FrameGapMs 50 -LookupAddressFilter 1 -InlineAddressFilter 0 -PresentStats:($mode -ne '0') -PresentStatsMode $requested *> ('artifacts/'+$profile+'-driver.log')
 $report='artifacts/'+$profile+'-measurement/report.json'
 $analysis='artifacts/'+$profile+'-avx2-analysis.json'
 & ./.venv/Scripts/python.exe scripts/analyze-probe-avx2.py $report --frozen-build $manifest --isa-audit $audit --out $analysis
 if($LASTEXITCODE){throw ('Native observation scene failed: '+$profile)}
 $present='artifacts/'+$profile+'-present-analysis.json'
 $args=@('scripts/analyze-probe-present.py','--measurement',$report,'--out',$present)
 if($mode -eq '0'){$args+='--expect-disabled'}
 & ./.venv/Scripts/python.exe @args
 if($LASTEXITCODE){throw ('Present observation validation failed: '+$profile)}
 $rows+=@{profile=$profile;mode=$mode;native=(Get-Content -LiteralPath $analysis -Raw|ConvertFrom-Json).trials[0];observation=(Get-Content -LiteralPath $present -Raw|ConvertFrom-Json)}
}
@{kind='Same-binary SO diagnostics0/2/1/0; no thread suspension; not a fix or foreground validation';trials=$rows}|ConvertTo-Json -Depth 20|Set-Content -LiteralPath $summary -Encoding utf8
