# Same frozen binary for both sides. Headroom is cap60 only in isolated
# profiles; normal play and the three acceptance scenes remain 1x/cap30.
param([Parameter(Mandatory=$true)][ValidateSet('Headroom','Normal')][string]$Phase)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location -LiteralPath $root
$frozen=Get-Content artifacts/spu-inline-address-frozen-build-20261103.json -Raw | ConvertFrom-Json
$exe='port/ds-ignition/build-release-inline-address-profile-20261103/DSIgnitionProbe.exe'
if((Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant() -ne $frozen.executable_sha256){throw 'Frozen inline-address executable differs'}
$cases=if($Phase -eq 'Headroom'){
 @(@('HardwareCrack','hc-stress-60-q-20261103','0'),@('HardwareCrack','hc-stress-60-r-20261103','1'),@('HardwareCrack','hc-stress-60-s-20261103','1'),@('HardwareCrack','hc-stress-60-t-20261103','0'))
}else{
 @(@('HardwareCrack','hc-stress-30-q-20261103','1'),@('SystemOverride','so-stress-30-o-20261103','1'),@('TraceRoute','tr-stress-30-o-20261103','1'))
}
$cap=if($Phase -eq 'Headroom'){60}else{30}
$reports=@()
foreach($case in $cases){
 $profile=$case[1]
 & ./scripts/fixtures/gameplay-stress-cohort-20261102.ps1 -Case $case[0] -Profile $profile -MaxFps $cap -Seconds 30 -Executable $exe -DiskCache artifacts/prepared-vertex-runtime-cache-20261103 -ShaderPreload -AsyncFileControls -CpuTimeline -GpuTimestamps -PresentStats -FrameGapMs 50 -LookupAddressFilter 1 -InlineAddressFilter $case[2] *> ('artifacts/'+$profile+'-driver.log')
 $report='artifacts/'+$profile+'-measurement/report.json'
 & ./.venv/Scripts/python.exe scripts/analyze-spu-inline-address.py $report --out ('artifacts/'+$profile+'-inline-analysis.json')
 if($LASTEXITCODE){throw ('Native inline-address cohort did not validate: '+$profile)}
 $reports+=@($report)
}
& ./.venv/Scripts/python.exe scripts/analyze-spu-inline-address.py @reports --out ('artifacts/spu-inline-address-'+$Phase.ToLowerInvariant()+'-20261103.json')
if($LASTEXITCODE){throw 'Combined native inline-address cohort failed validation'}
