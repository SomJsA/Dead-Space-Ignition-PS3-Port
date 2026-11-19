# Same mathematical/runtime configuration as V5, with AVX-512/VBMI disabled.
# This exercises the AVX2 path on the host and is not a simulated i3-12100.
param([ValidateSet('Headroom','Normal')][string]$Phase='Headroom')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location -LiteralPath $root
$frozen=Get-Content artifacts/avx2-compat-frozen-build-20261103.json -Raw|ConvertFrom-Json
$exe='port/ds-ignition/build-release-avx2-compat-profile-20261103/DSIgnitionProbe.exe'
if((Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant() -ne $frozen.executable_sha256){throw 'AVX2 executable differs'}
$cap=if($Phase -eq 'Headroom'){60}else{30}
$cases=if($Phase -eq 'Headroom'){@(@('HardwareCrack','hc-stress-60-v-20261103'),@('SystemOverride','so-stress-60-v-20261103'),@('TraceRoute','tr-stress-60-v-20261103'))}else{@(@('HardwareCrack','hc-stress-30-r-20261103'),@('SystemOverride','so-stress-30-p-20261103'),@('TraceRoute','tr-stress-30-p-20261103'))}
$reports=@()
foreach($case in $cases){
 $profile=$case[1]
 & ./scripts/fixtures/gameplay-stress-cohort-20261102.ps1 -Case $case[0] -Profile $profile -MaxFps $cap -Seconds 30 -Executable $exe -DiskCache artifacts/prepared-vertex-runtime-cache-20261103 -ShaderPreload -AsyncFileControls -CpuTimeline -GpuTimestamps -FrameGapMs 50 -LookupAddressFilter 1 -InlineAddressFilter 0 *> ('artifacts/'+$profile+'-driver.log')
 $report='artifacts/'+$profile+'-measurement/report.json'
 & ./.venv/Scripts/python.exe scripts/analyze-probe-avx2.py $report --out ('artifacts/'+$profile+'-avx2-analysis.json')
 if($LASTEXITCODE){throw ('Native AVX2 compatibility cohort failed: '+$profile)}
 $reports+=@($report)
}
& ./.venv/Scripts/python.exe scripts/analyze-probe-avx2.py @reports --out ('artifacts/avx2-compat-'+$Phase.ToLowerInvariant()+'-20261103.json')
if($LASTEXITCODE){throw 'Combined AVX2 scene validation failed'}
