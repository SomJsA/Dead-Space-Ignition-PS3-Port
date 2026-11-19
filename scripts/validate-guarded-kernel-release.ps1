param([Parameter(Mandatory)][string]$Evidence,[Parameter(Mandatory)][string]$ExecutableSha256,[Parameter(Mandatory)][string]$GameplayEvidence)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
function FullPath([string]$path){if([IO.Path]::IsPathFullyQualified($path)){return $path};return (Join-Path $root $path)}
$Evidence=FullPath $Evidence;$GameplayEvidence=FullPath $GameplayEvidence
function ReadBound($record){
 if(-not $record.path -or $record.sha256 -notmatch '^[a-f0-9]{64}$'){throw 'Incomplete bound kernel evidence record'}
 $path=FullPath $record.path
 if((Get-FileHash -LiteralPath $path).Hash.ToLowerInvariant() -cne $record.sha256){throw 'Kernel evidence artifact identity differs'}
 return (Get-Content -LiteralPath $path -Raw|ConvertFrom-Json)
}
$proof=Get-Content -LiteralPath $Evidence -Raw|ConvertFrom-Json
if($proof.kind -cne 'guarded-expanded-kernel-audio-fix-v1' -or $proof.executable_sha256 -cne $ExecutableSha256 -or $proof.runtime_mode -ne 2){throw 'Kernel selection evidence belongs to another candidate or mode'}
$module=ReadBound $proof.module
if($module.image -ne 2 -or $module.code_start -cne '0x33348' -or $module.entry -cne '0x36498' -or $module.end -cne '0x36E58') {throw 'Unselected dynamic kernel range'}
if($module.code_sha256 -notmatch '^[a-f0-9]{64}$'){throw 'Kernel code identity missing'}
if($proof.oracles.Count -lt 2){throw 'Startup and dense native return oracles are required'}
$inputs=@();$denseReference=$false
foreach($record in $proof.oracles){
 $oracle=ReadBound $record
 if($oracle.cpu_target -cne 'avx2' -or -not $oracle.inline -or $oracle.generation.code_sha256 -cne $module.code_sha256 -or $oracle.generation.code_bytes -ne 15120){throw 'Kernel oracle configuration differs'}
 if($oracle.results.Count -ne 2 -or (@($oracle.results.variant|Sort-Object)-join ',') -cne 'compiled,reference'){throw 'Both reference and compiled oracle variants are required'}
 foreach($result in $oracle.results){if($result.register_byte_differences -ne 0 -or $result.local_store_byte_differences -ne 0 -or $result.control_field_differences -ne 0 -or $result.external_channels_allowed){throw 'Native kernel oracle mismatch or external channel access'}}
 if(-not $record.capture){throw 'Native oracle capture path missing'}
 foreach($suffix in @('.json','.ls.bin','.gpr.bin','.after.json','.after.ls.bin','.after.gpr.bin')){
  $expected=$oracle.hashes.PSObject.Properties[$suffix].Value
  if($expected -notmatch '^[a-f0-9]{64}$' -or (Get-FileHash -LiteralPath ((FullPath $record.capture)+$suffix)).Hash.ToLowerInvariant() -cne $expected){throw 'Native oracle snapshot identity differs'}
 }
 $inputs+=@($oracle.hashes.PSObject.Properties['.ls.bin'].Value)
 if($record.capture_report){
  $capture=ReadBound $record.capture_report
  if($capture.dense_kernel_capture -ne (FullPath $record.capture) -or $capture.session.observed_gameplay_asset -cne 'hack_2b_1.tur' -or -not $capture.owned_processes_joined){throw 'Dense native capture provenance differs'}
  if(@($capture.phases|Where-Object {$_.name -like 'dense*' -and @($_.stress.native_samples|Where-Object {$_.total -ge 30}).Count}).Count -lt 1){throw 'Dense oracle lacks actual overlapping native units'}
  $denseReference=$true
 }
}
if(@($inputs|Select-Object -Unique).Count -lt 2 -or -not $denseReference){throw 'Distinct startup and dense native oracle inputs are required'}
function CheckAudio($record,[int]$mode,[int]$marks,[bool]$continuous){
 $analysis=ReadBound $record
 $rawPath=FullPath $analysis.source
 if((Get-FileHash -LiteralPath $rawPath).Hash.ToLowerInvariant() -cne $analysis.source_sha256){throw 'Kernel audio source identity differs'}
 $raw=Get-Content -LiteralPath $rawPath -Raw|ConvertFrom-Json
 if((Get-FileHash -LiteralPath (FullPath $raw.audio_wav)).Hash.ToLowerInvariant() -cne $analysis.wave_sha256){throw 'Kernel audio PCM identity differs'}
 if($raw.session.executable_sha256 -cne $ExecutableSha256 -or $raw.dynamic_kernel_mode -ne $mode -or $raw.source_marks -ne $marks -or
    -not $raw.owned_processes_joined -or $raw.session.observed_gameplay_asset -cne 'hack_2b_1.tur' -or $raw.session.max_fps -ne 30 -or
    $analysis.audio_peak_limiter -ne 1 -or $analysis.source_marks -ne $marks -or $raw.guest_memory_writes -ne ($marks -eq 1)){throw 'Kernel audio comparison configuration differs'}
 if($raw.outcome -cne 'Quiet and two native dense-spawn audio windows captured; analysis pending' -or
    @($raw.phases|Where-Object {-not $_.complete}).Count){throw 'Kernel audio run did not complete'}
 if($mode -eq 2 -and -not @($raw.dynamic_kernel_activation|Where-Object {$_ -match 'dispatch mode=2'}).Count){throw 'Compiled kernel did not activate in the audio run'}
 if($analysis.phases.Count -ne 3 -or (@($analysis.phases.phase|Sort-Object)-join ',') -cne 'dense1,dense2,quiet30'){throw 'Kernel audio comparison requires three complete windows'}
 foreach($window in $analysis.phases){
  if($window.pcm_seconds -lt 25 -or $window.nonfinite_samples -ne 0 -or $window.at_full_scale_samples -ne 0 -or $window.underruns_logged -ne 0 -or $window.max_dropped_frames_per_sec -ne 0 -or $window.rms -lt 0.01 -or $window.peak -gt 0.99901){throw 'Kernel audio window fails signal/device checks'}
  if($window.phase -like 'dense*'){
   if($window.native_peak_total_units -lt 30){throw 'Kernel audio comparison lacks native dense units'}
   if($continuous -and ($window.exact_stereo_silence_percent -ne 0 -or $window.longest_exact_silence_ms -ne 0)){throw 'Candidate still has the reproduced dense source-silence issue'}
   if(-not $continuous -and $window.exact_stereo_silence_percent -lt 10){throw 'Disabled counterfactual did not reproduce source gaps'}
  }
 }
 return $raw
}
$off=CheckAudio $proof.audio.off_marked 0 1 $false
$on=CheckAudio $proof.audio.on_marked 2 1 $true
$normal=CheckAudio $proof.audio.on_normal_4k 2 0 $true
$lean=CheckAudio $proof.audio.on_lean_4k 2 0 $true
if($normal.session.flags.D3D12_IGNITION_SCALE -cne '3' -or $lean.session.flags.D3D12_IGNITION_SCALE -cne '3' -or
    $lean.audio_mix_stats -ne 0 -or $lean.audio_peak -ne 0){throw 'Unmarked 4K and lean production-like audio runs are required'}
$gameplay=ReadBound $proof.gameplay
if((Get-FileHash -LiteralPath $GameplayEvidence).Hash.ToLowerInvariant() -cne $proof.gameplay.sha256 -or $gameplay.executable_sha256 -cne $ExecutableSha256 -or $gameplay.gameplay.Count -ne 3){throw 'Kernel gameplay evidence identity differs'}
foreach($row in $gameplay.gameplay){
 $measurement=Get-Content -LiteralPath (FullPath $row.measurement) -Raw|ConvertFrom-Json
 if($measurement.session.flags.DSIGN_DYNAMIC_KERNEL -cne '2' -or $measurement.session.executable_sha256 -cne $ExecutableSha256 -or -not $row.scene_verified){throw 'Kernel gameplay mode or scene acceptance differs'}
}
[ordered]@{runtime_mode=2;code_start=$module.code_start;entry=$module.entry;end=$module.end;code_sha256=$module.code_sha256;
 validation_file='guarded-kernel-validation.json';validation_sha256=(Get-FileHash -LiteralPath $Evidence).Hash.ToLowerInvariant();
 scope='Exact-byte-guarded SPU compilation removes reproduced producer-late silence in enabled marked, unmarked and lean 4K dense windows. Guest timing and sound content remain native; user listening acceptance pending.'}|ConvertTo-Json -Compress
