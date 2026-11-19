param(
 [Parameter(Mandatory=$true)][ValidatePattern('^[a-z0-9-]+$')][string]$Name,
 [Parameter(Mandatory=$true)][string]$ReferenceDirectory,
 [Parameter(Mandatory=$true)][string]$CandidateDirectory,
 [ValidateSet('shufb-host-order','leaf-rz-hoist')][string]$Experiment='shufb-host-order',
 [ValidateRange(2,32)][int]$Pairs=8,
 [ValidateRange(32,8192)][int]$Rounds=2048
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
(Get-Process -Id $PID).PriorityClass='BelowNormal'
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Do not overlap CPU replay screening with native gameplay timing'}
$output=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $output){throw 'Existing fixed-input evidence is preserved'}
$builds=[ordered]@{}
foreach($spec in @(@{label='reference';directory=$ReferenceDirectory;variant=$false},@{label='candidate';directory=$CandidateDirectory;variant=$true})){
 $directory=[IO.Path]::GetFullPath($spec.directory)
 if(-not $directory.StartsWith((Join-Path $root 'artifacts/'),[StringComparison]::OrdinalIgnoreCase)){throw 'Replay binaries must be in project artifacts'}
 $report=Get-Content (Join-Path $directory 'report.json') -Raw | ConvertFrom-Json
 $cost=Get-Content (Join-Path $directory 'cost.json') -Raw | ConvertFrom-Json
 if($report.cpu_target -ne 'avx2' -or -not $report.scoped_float_rz -or $report.geometry_mode -ne 4 -or
   $cost.samples.Count -ne $cost.rounds -or -not $cost.host_trampoline_matches_reference){throw 'Expected validated AVX2/RZ real-capture cost build'}
 if($Experiment -eq 'shufb-host-order' -and ($report.shufb_host_order -ne $spec.variant -or $report.leaf_rz_hoist)){throw 'Expected only the SHUFB switch to differ'}
 if($Experiment -eq 'leaf-rz-hoist' -and ([bool]$report.leaf_rz_hoist -ne $spec.variant -or -not $report.generation.rz_leaf_prototype)){throw 'Expected only the isolated RZ leaf switch to differ'}
 $exe=Join-Path $directory 'replay-caller.exe'
 $builds[$spec.label]=[ordered]@{executable=$exe;sha256=(Get-FileHash $exe).Hash.ToLowerInvariant();report=$report;directory=$directory}
}
if(($builds.reference.report.hashes|ConvertTo-Json -Compress) -cne ($builds.candidate.report.hashes|ConvertTo-Json -Compress)){throw 'Both variants must use identical native capture bytes'}
if($builds.reference.report.helper_sha256 -cne $builds.candidate.report.helper_sha256){throw 'Both variants must compile the same helper source with only its experiment switch differing'}
if($Experiment -eq 'leaf-rz-hoist' -and ($builds.reference.report.shufb_host_order -ne $builds.candidate.report.shufb_host_order -or $builds.reference.report.generation.generated_sha256 -cne $builds.candidate.report.generation.generated_sha256)){throw 'The leaf experiment must use identical generated source and identical SHUFB mode'}
$null=New-Item -ItemType Directory -Path $output
if(-not ('IgnitionProbeHostLoad' -as [type])){Add-Type -Path (Join-Path $PSScriptRoot 'fixtures/probe_host_load.cs')}
$meter=[IgnitionProbeHostLoad]::new([uint32]$PID)
$null=$meter.Capture()
$trials=@()
$capture=Join-Path $root 'artifacts/geometry-caller-8770-native-01'
$savedEnvironment=@{}
foreach($item in Get-ChildItem Env: | Where-Object {$_.Name -match '^(SPU_|SPURS_|DSIGN_|YDKJ_|LBP_|GH3_)'}){$savedEnvironment[$item.Name]=$item.Value}
try{
 foreach($key in $savedEnvironment.Keys){[Environment]::SetEnvironmentVariable($key,$null,'Process')}
 $env:SPU_FLOAT_RZ='1';$env:DSIGN_GEOMETRY_LEAF='4';$env:SPU_MFC_LOOKUP_CACHE='1'
 foreach($pair in 0..($Pairs-1)){
  $order=if($pair%2){@('candidate','reference')}else{@('reference','candidate')}
  foreach($label in $order){
   $build=$builds[$label]
   if((Get-FileHash $build.executable).Hash.ToLowerInvariant() -cne $build.sha256){throw 'Fixed-input executable identity changed'}
   $prefix=Join-Path $output ('pair-{0:D2}-{1}' -f $pair,$label)
   $before=$meter.Capture()
   $process=$null
   try{
    $arguments=@(('"'+$capture+'"'),[string]$Rounds,('"'+$prefix+'.cost.json"'))
    $savedRz=$env:SPU_FLOAT_RZ;$savedGeometry=$env:DSIGN_GEOMETRY_LEAF
    try{
     $env:SPU_FLOAT_RZ='1';$env:DSIGN_GEOMETRY_LEAF='4'
     $process=Start-Process -FilePath $build.executable -ArgumentList $arguments -WindowStyle Hidden -PassThru -RedirectStandardOutput ($prefix+'.stdout.json') -RedirectStandardError ($prefix+'.stderr.log')
    }finally{
     [Environment]::SetEnvironmentVariable('SPU_FLOAT_RZ',$savedRz,'Process')
     [Environment]::SetEnvironmentVariable('DSIGN_GEOMETRY_LEAF',$savedGeometry,'Process')
    }
    if(-not $process.WaitForExit(15000)){throw 'Fixed-input replay exceeded its 15 second watchdog'}
    if($process.ExitCode){throw "Replay full-result verification failed (exit $($process.ExitCode)); preserve logs"}
    $after=$meter.Capture()
    $native=Get-Content ($prefix+'.stdout.json') -Raw | ConvertFrom-Json
    $cost=Get-Content ($prefix+'.cost.json') -Raw | ConvertFrom-Json
    if($native.register_byte_differences -or $native.local_store_byte_differences -or $native.control_field_differences -or
      $native.additional_case_byte_differences -or $cost.samples.Count -ne $Rounds -or -not $cost.host_trampoline_matches_reference){throw 'Fixed-input result or counter population differs'}
    $trials+=@{pair=$pair;label=$label;executable_sha256=$build.sha256;cost=($prefix+'.cost.json');native=($prefix+'.stdout.json');host_before=$before;host_after=$after;child_total_cpu_ms=$process.TotalProcessorTime.TotalMilliseconds}
    @{kind='Fixed native HC8770 CPU-cost screening, not gameplay FPS';experiment=$Experiment;complete=$false;builds=$builds;rounds=$Rounds;pairs=$Pairs;logical_processors=$meter.logical_processors;processor_groups=$meter.processor_groups;trials=$trials} | ConvertTo-Json -Depth 15 | Set-Content (Join-Path $output 'manifest.json')
   }finally{
    if($process -and -not $process.HasExited){$owned=Get-Process -Id $process.Id -ErrorAction SilentlyContinue;if($owned -and $owned.Path -eq $build.executable){Stop-Process -Id $owned.Id -Force}}
    if($process){$process.Dispose()}
   }
  }
  Write-Output ("Verified fixed-input pair {0}/{1}, order={2}" -f ($pair+1),$Pairs,($order -join '/'))
 }
 @{kind='Fixed native HC8770 CPU-cost screening, not gameplay FPS';experiment=$Experiment;complete=$true;builds=$builds;rounds=$Rounds;pairs=$Pairs;logical_processors=$meter.logical_processors;processor_groups=$meter.processor_groups;trials=$trials} | ConvertTo-Json -Depth 15 | Set-Content (Join-Path $output 'manifest.json')
}finally{
 $meter.Dispose()
 foreach($item in @(Get-ChildItem Env: | Where-Object {$_.Name -match '^(SPU_|SPURS_|DSIGN_|YDKJ_|LBP_|GH3_)'})){
  [Environment]::SetEnvironmentVariable($item.Name,$null,'Process')
 }
 foreach($key in $savedEnvironment.Keys){[Environment]::SetEnvironmentVariable($key,$savedEnvironment[$key],'Process')}
}
