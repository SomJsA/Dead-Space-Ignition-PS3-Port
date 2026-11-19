# User-requested cap60/cap120 comparison of the actual V5 user binary.
# This does not change the play entry, guest speed, profiles, or its cap30.
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location -LiteralPath $root
$exe='port/ds-ignition/build-release-address-filter-profile-20261103/DSIgnitionProbe.exe'
if((Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant() -ne '506961642dbb6e84de850d6d13a3f1a789a6d0cbba9a430d2d46b0c747d6b00c'){throw 'V5 baseline executable differs'}
$cases=@(
 @('HardwareCrack','hc-stress-60-u-20261103',60),@('HardwareCrack','hc-stress-120-a-20261103',120),
 @('SystemOverride','so-stress-60-u-20261103',60),@('SystemOverride','so-stress-120-a-20261103',120),
 @('TraceRoute','tr-stress-60-u-20261103',60),@('TraceRoute','tr-stress-120-a-20261103',120)
)
foreach($case in $cases){if(Test-Path -LiteralPath ('artifacts/profiles/'+$case[1])){throw ('Existing native profile/evidence is preserved: '+$case[1])}}
$reports=@()
foreach($case in $cases){
 $profile=$case[1]
 & ./scripts/fixtures/gameplay-stress-cohort-20261102.ps1 -Case $case[0] -Profile $profile -MaxFps $case[2] -Seconds 30 -Executable $exe -DiskCache artifacts/prepared-vertex-runtime-cache-20261103 -ShaderPreload -AsyncFileControls -CpuTimeline -GpuTimestamps -FrameGapMs 50 -LookupAddressFilter 1 -InlineAddressFilter 0 *> ('artifacts/'+$profile+'-driver.log')
 $report='artifacts/'+$profile+'-measurement/report.json'
 & ./.venv/Scripts/python.exe scripts/analyze-probe-caps.py $report --out ('artifacts/'+$profile+'-caps-analysis.json')
 if($LASTEXITCODE){throw ('V5 high-cap cohort failed validation: '+$profile)}
 $reports+=@($report)
}
& ./.venv/Scripts/python.exe scripts/analyze-probe-caps.py @reports --out artifacts/gameplay-caps-v5-20261103.json
if($LASTEXITCODE){throw 'Combined V5 cap comparison failed validation'}
