param(
 [Parameter(Mandatory=$true)][ValidateSet('HardwareCrack','TraceRoute','SystemOverride')][string]$Case,
 [Parameter(Mandatory=$true)][ValidatePattern('^[a-z]{1,2}$')][string]$Series,
 [string]$BuildManifest='artifacts/nid-only-source-audit-20261105/build-identity.json',
 [ValidatePattern('^[a-z0-9-]+$')][string]$ReportPrefix='native4k-nid-ab',
 [switch]$StartWithCandidate,
 [switch]$RequireIdleHost
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$manifest=Get-Content -LiteralPath $BuildManifest -Raw | ConvertFrom-Json
$prefix=@{HardwareCrack='hc';TraceRoute='tr';SystemOverride='so'}[$Case]
$report="artifacts/$ReportPrefix-$Case-$Series-20261105.json"
if(Test-Path -LiteralPath $report){throw 'Existing A/B evidence is preserved'}
$results=@();$hostGate=$null
if($RequireIdleHost){
 $gateName="$prefix-hostgate-$Series"
 & ./scripts/sample-host-stability.ps1 -Name $gateName -Seconds 20 | Out-Null
 $hostGate=Get-Content "artifacts/$gateName.json" -Raw | ConvertFrom-Json
 if(-not $hostGate.gate.passed){throw "Host idle gate failed: average=$($hostGate.busy_summary.average_percent)% range=$($hostGate.busy_summary.range_percent) stddev=$($hostGate.busy_summary.stddev_percent)"}
}
$savedEnvironment=@{}
foreach($name in @('D3D12_IGNITION_SCALE','DSIGN_GEOMETRY_EXTRA','SPURS_JOB_SNAPSHOT_POOL','D3D12_VERTEX_SIMD')){$savedEnvironment[$name]=[Environment]::GetEnvironmentVariable($name,'Process')}
try {
 foreach($i in 0..3){
 $label=if(($i%2) -xor $StartWithCandidate.IsPresent){'candidate'}else{'reference'}
 $build=$manifest.builds.$label
 if((Get-FileHash -LiteralPath $build.executable).Hash.ToLowerInvariant() -ne $build.sha256){throw 'Frozen binary identity changed'}
 $suffix=$Series+[char]([int][char]'a'+$i)
 $profile="$prefix-stress-60-$suffix-20261105"
 $env:D3D12_IGNITION_SCALE='3';$env:DSIGN_GEOMETRY_EXTRA='1'
 if($build.runtime_flags -and $build.runtime_flags.SPURS_JOB_SNAPSHOT_POOL){
  $env:SPURS_JOB_SNAPSHOT_POOL=[string]$build.runtime_flags.SPURS_JOB_SNAPSHOT_POOL
 }else{Remove-Item Env:SPURS_JOB_SNAPSHOT_POOL -ErrorAction SilentlyContinue}
 if($build.runtime_flags -and $build.runtime_flags.D3D12_VERTEX_SIMD){
  $env:D3D12_VERTEX_SIMD=[string]$build.runtime_flags.D3D12_VERTEX_SIMD
 }else{Remove-Item Env:D3D12_VERTEX_SIMD -ErrorAction SilentlyContinue}
 $before=Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'" | Select-Object PercentProcessorTime
 Write-Output "START $Case $label $profile CPU=$($before.PercentProcessorTime)%"
 & ./scripts/fixtures/gameplay-stress-cohort-20261102.ps1 -Case $Case -Profile $profile -MaxFps 60 -Seconds 20 -Executable $build.executable -SpuFloatRz 1 -MfcLookupCache 1 -DynamicKernel 2 -LookupAddressFilter 1 -InlineAddressFilter 0 -DiskCache artifacts/prepared-vertex-runtime-cache-20261103 -ShaderPreload -AsyncFileControls -GpuTimestamps -FrameGapMs 1 -PresentStats -PresentStatsMode 1 *> "artifacts/$profile-driver.log"
 if($LASTEXITCODE){throw "Native cohort failed: $profile"}
 $scene=Get-Content "artifacts/$profile-measurement-playing.json" -Raw | ConvertFrom-Json
 foreach($key in @('D3D12_IGNITION_SCALE','SPU_FLOAT_RZ','SPU_MFC_LOOKUP_CACHE','DSIGN_GEOMETRY_EXTRA')){
  $want=if($key -eq 'D3D12_IGNITION_SCALE'){'3'}else{'1'}
  if($scene.session.flags.$key -ne $want){throw "Incorrect runtime flag $key"}
 }
 if($build.runtime_flags -and $build.runtime_flags.D3D12_VERTEX_SIMD -and $scene.session.flags.D3D12_VERTEX_SIMD -ne [string]$build.runtime_flags.D3D12_VERTEX_SIMD){throw 'Incorrect runtime flag D3D12_VERTEX_SIMD'}
 if($scene.seconds -ne 20 -or $scene.session.max_fps -ne 60 -or @($scene.samples | Where-Object speed -NE 1).Count){throw 'Expected 20 second, cap60, 1x gameplay'}
 if(-not(Select-String -LiteralPath $scene.session.stderr -Pattern '\[NATIVE-RES\]\s+guest=1280x720\s+output=3840x2160\s+scale=3(?:\s|$).*geometry_rasterization=1')){throw 'Native renderer did not confirm 3840x2160'}
 $after=Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'" | Select-Object PercentProcessorTime
 $results+=@{index=$i;label=$label;profile=$profile;measurement="artifacts/$profile-measurement-playing.json";wrapper="artifacts/$profile-measurement/report.json";cpu_before_percent=$before.PercentProcessorTime;cpu_after_percent=$after.PercentProcessorTime;mean_display_fps=($scene.samples.presents | Measure-Object -Average).Average;min_display_fps=$scene.min;frame_records=$scene.frame_gap_samples.Count;long_frames_50ms=@($scene.frame_gap_samples | Where-Object gap_ms -GE 50).Count}
 @{kind='Adjacent alternating frozen binary native 4K gameplay';case=$Case;complete=($i -eq 3);start_with_candidate=$StartWithCandidate.IsPresent;require_idle_host=$RequireIdleHost.IsPresent;host_gate=$hostGate;build_identity=$BuildManifest;results=$results} | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $report
 Write-Output ("DONE {0} {1} FPS={2:F3} worst-bucket={3} long50={4} frames={5} CPU={6}%" -f $Case,$label,$results[-1].mean_display_fps,$scene.min,$results[-1].long_frames_50ms,$scene.frame_gap_samples.Count,$after.PercentProcessorTime)
 }
} finally {
 foreach($name in $savedEnvironment.Keys){
  if($null -eq $savedEnvironment[$name]){Remove-Item -LiteralPath ('Env:'+ $name) -ErrorAction SilentlyContinue}
  else{[Environment]::SetEnvironmentVariable($name,$savedEnvironment[$name],'Process')}
 }
}
