# Same frozen binary and native checkpoints. Existing completed scenes can only
# be reused explicitly, and are revalidated by the full native analyzer below.
param(
 [ValidateSet('Headroom','OtherGames','Normal')][string]$Phase='Headroom',
 [switch]$ResumeVerified
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location -LiteralPath $root
$frozen='artifacts/avx2-scoped-rz-frozen-build-20261103.json'
$audit='artifacts/avx2-scoped-rz-linked-isa-20261103.json'
$summary='artifacts/avx2-scoped-rz-'+$Phase.ToLowerInvariant()+'-20261103.json'
if(Test-Path -LiteralPath $summary){throw 'Existing cohort summary is preserved'}
$manifest=Get-Content -LiteralPath $frozen -Raw|ConvertFrom-Json
$isa=Get-Content -LiteralPath $audit -Raw|ConvertFrom-Json
if((Get-FileHash -LiteralPath $manifest.executable).Hash.ToLowerInvariant() -cne $manifest.executable_sha256 -or
   (Get-FileHash -LiteralPath ([IO.Path]::ChangeExtension($manifest.executable,'.pdb'))).Hash.ToLowerInvariant() -cne $manifest.pdb_sha256 -or
   $isa.executable_sha256 -cne $manifest.executable_sha256 -or $isa.avx512_candidate_count -ne 0){throw 'Frozen executable/PDB or ISA evidence differs'}
$cases=if($Phase -eq 'Headroom'){
 @(@('HardwareCrack','hc-stress-60-ab-20261103','0'),
   @('HardwareCrack','hc-stress-60-ac-20261103','1'),
   @('HardwareCrack','hc-stress-60-ad-20261103','1'),
   @('HardwareCrack','hc-stress-60-ae-20261103','0'))
}elseif($Phase -eq 'OtherGames'){
 @(@('SystemOverride','so-stress-60-y-20261103','0'),
   @('SystemOverride','so-stress-60-z-20261103','1'),
   @('TraceRoute','tr-stress-60-y-20261103','0'),
   @('TraceRoute','tr-stress-60-z-20261103','1'))
}else{
 @(@('HardwareCrack','hc-stress-30-t-20261103','1'),
   @('SystemOverride','so-stress-30-w-20261103','1'),
   @('TraceRoute','tr-stress-30-s-20261103','1'))
}
$cap=if($Phase -eq 'Normal'){30}else{60}
$reports=@()
foreach($case in $cases){
 $profile=$case[1]
 $report='artifacts/'+$profile+'-measurement/report.json'
 $profileExists=Test-Path -LiteralPath ('artifacts/profiles/'+$profile)
 if($profileExists){
  if(-not $ResumeVerified -or -not(Test-Path -LiteralPath $report)){throw ('Existing private profile is not an explicitly reusable completed trial: '+$profile)}
  $old=Get-Content -LiteralPath $report -Raw|ConvertFrom-Json
  $scene=Get-Content -LiteralPath $old.measurement.path -Raw|ConvertFrom-Json
  $ended=Get-Content -LiteralPath ('artifacts/probe-session-'+$scene.session.stamp+'.json') -Raw|ConvertFrom-Json
  if($ended.stage -ne 'Native gameplay stress cohort ended; own Probe stopped' -or
     $scene.session.profile -ne $profile -or $scene.session.max_fps -ne $cap -or
     $scene.session.flags.SPU_FLOAT_RZ -ne $case[2] -or $scene.seconds -lt 29){throw 'Existing trial does not match the completed requested scene'}
 }else{
  & ./scripts/fixtures/gameplay-stress-cohort-20261102.ps1 -Case $case[0] -Profile $profile -MaxFps $cap -Seconds 30 -Executable $manifest.executable -SpuFloatRz $case[2] -DiskCache artifacts/prepared-vertex-runtime-cache-20261103 -ShaderPreload -AsyncFileControls -CpuTimeline -GpuTimestamps -FrameGapMs 50 -LookupAddressFilter 1 -InlineAddressFilter 0 *> ('artifacts/'+$profile+'-driver.log')
 }
 $reports+=$report
}
& ./.venv/Scripts/python.exe scripts/analyze-probe-avx2.py @reports --frozen-build $frozen --isa-audit $audit --out $summary
if($LASTEXITCODE){throw 'Native scoped float cohort validation failed'}
