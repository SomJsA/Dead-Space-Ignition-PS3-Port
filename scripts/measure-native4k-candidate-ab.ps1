param(
    [Parameter(Mandatory=$true)][ValidateSet('HardwareCrack','TraceRoute','SystemOverride')][string]$Case,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-z0-9-]+$')][string]$Series,
    [Parameter(Mandatory=$true)][string]$ReferenceExecutable,
    [Parameter(Mandatory=$true)][string]$CandidateExecutable,
    [ValidatePattern('^[a-z0-9-]+$')][string]$ReportPrefix='native4k-candidate-ab',
    [switch]$StartWithCandidate,
    [switch]$RequireIdleHost
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'port/ds-ignition'))
function Resolve-Probe([string]$path) {
    $full=[IO.Path]::GetFullPath((Join-Path $root $path))
    if(-not $full.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase) -or
       [IO.Path]::GetFileName($full) -ne 'DSIgnitionProbe.exe' -or -not(Test-Path -LiteralPath $full)) {
        throw "Probe must be an existing project DSIgnitionProbe.exe under port/ds-ignition: $path"
    }
    return $full
}
$reference=Resolve-Probe $ReferenceExecutable
$candidate=Resolve-Probe $CandidateExecutable
$identities=[ordered]@{}
foreach($pair in @(@('reference',$reference),@('candidate',$candidate))){
    $identities[$pair[0]]=[ordered]@{executable=$pair[1];sha256=(Get-FileHash $pair[1] -Algorithm SHA256).Hash.ToLowerInvariant()}
}
$prefix=@{HardwareCrack='hc';TraceRoute='tr';SystemOverride='so'}[$Case]
$report="artifacts/$ReportPrefix-$Case-$Series-20261108.json"
if(Test-Path -LiteralPath $report){throw 'Existing A/B evidence is preserved; choose a new series'}
$results=@();$saved=@{};$hostGate=$null
if($RequireIdleHost){
    $gateName="$prefix-hostgate-$Series"
    & ./scripts/sample-host-stability.ps1 -Name $gateName -Seconds 20 | Out-Null
    $hostGate=Get-Content "artifacts/$gateName.json" -Raw | ConvertFrom-Json
    if(-not $hostGate.gate.passed){throw "Host idle gate failed: average=$($hostGate.busy_summary.average_percent)% range=$($hostGate.busy_summary.range_percent) stddev=$($hostGate.busy_summary.stddev_percent)"}
}
foreach($name in @('D3D12_IGNITION_SCALE','DSIGN_GEOMETRY_EXTRA','DSIGN_GEOMETRY_LEAF','SPU_FLOAT_RZ','SPU_MFC_LOOKUP_CACHE','SPU_DISPATCH_NEGATIVE_CACHE','SPU_INTERP_DECODE_CACHE','SPU_LOOKUP_ADDRESS_FILTER','D3D12_VERTEX_SIMD')){$saved[$name]=[Environment]::GetEnvironmentVariable($name,'Process')}
try {
    foreach($i in 0..3){
        $label=if(($i%2) -xor $StartWithCandidate.IsPresent){'candidate'}else{'reference'}
        $exe=$identities[$label].executable
        $suffix=$Series+[char]([int][char]'a'+$i)
        $profile="$prefix-stress-60-$suffix-20261108"
        $env:D3D12_IGNITION_SCALE='3';$env:DSIGN_GEOMETRY_EXTRA='1';$env:DSIGN_GEOMETRY_LEAF='180'
        $env:SPU_FLOAT_RZ='1';$env:SPU_MFC_LOOKUP_CACHE='1';$env:SPU_DISPATCH_NEGATIVE_CACHE='1'
        $env:SPU_INTERP_DECODE_CACHE='1';$env:SPU_LOOKUP_ADDRESS_FILTER='1'
        $before=Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'" | Select-Object PercentProcessorTime
        Write-Output "START $Case $label $profile exe=$exe sha256=$($identities[$label].sha256) CPU=$($before.PercentProcessorTime)%"
        & ./scripts/fixtures/gameplay-stress-cohort-20261102.ps1 -Case $Case -Profile $profile -MaxFps 60 -Seconds 20 -Executable $exe -SpuFloatRz 1 -MfcLookupCache 1 -NegativeCache 1 -DynamicKernel 2 -LookupAddressFilter 1 -InlineAddressFilter 0 -DiskCache artifacts/prepared-vertex-runtime-cache-20261103 -ShaderPreload -AsyncFileControls -GpuTimestamps -FrameGapMs 1 -PresentStats -PresentStatsMode 1 *> "artifacts/$profile-driver.log"
        if($LASTEXITCODE){throw "Native cohort failed: $profile"}
        $scenePath="artifacts/$profile-measurement-playing.json";$wrapperPath="artifacts/$profile-measurement/report.json"
        $scene=Get-Content $scenePath -Raw | ConvertFrom-Json
        foreach($key in @('D3D12_IGNITION_SCALE','SPU_FLOAT_RZ','SPU_MFC_LOOKUP_CACHE','DSIGN_GEOMETRY_EXTRA')){
            $want=if($key -eq 'D3D12_IGNITION_SCALE'){'3'}else{'1'}
            if($scene.session.flags.$key -ne $want){throw "Incorrect runtime flag $key in $profile"}
        }
        if($scene.session.flags.DSIGN_GEOMETRY_LEAF -ne '180'){throw "Direct-stage geometry mode was not recorded in $profile"}
        if($scene.seconds -ne 20 -or $scene.session.max_fps -ne 60 -or @($scene.samples | Where-Object speed -NE 1).Count){throw "Expected 20 second cap60 1x gameplay in $profile"}
        if(-not(Select-String -LiteralPath $scene.session.stderr -Pattern '\[NATIVE-RES\]\s+guest=1280x720\s+output=3840x2160\s+scale=3(?:\s|$).*geometry_rasterization=1')){throw "Native renderer did not confirm 3840x2160 in $profile"}
        $after=Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'" | Select-Object PercentProcessorTime
        $results+= [ordered]@{index=$i;label=$label;profile=$profile;measurement=$scenePath;wrapper=$wrapperPath;executable=$exe;sha256=$identities[$label].sha256;cpu_before_percent=$before.PercentProcessorTime;cpu_after_percent=$after.PercentProcessorTime;mean_display_fps=($scene.samples.presents | Measure-Object -Average).Average;min_display_fps=$scene.min;frame_records=$scene.frame_gap_samples.Count;long_frames_50ms=@($scene.frame_gap_samples | Where-Object gap_ms -GE 50).Count}
        [ordered]@{kind='Adjacent alternating frozen binary native 4K gameplay';case=$Case;complete=($i -eq 3);start_with_candidate=$StartWithCandidate.IsPresent;require_idle_host=$RequireIdleHost.IsPresent;host_gate=$hostGate;settings=[ordered]@{scale='3';cap_fps=60;speed='1x';spu_float_rz='1';spu_mfc_lookup_cache='1';spu_dispatch_negative_cache='1';dsign_geometry_extra='1';dsign_geometry_leaf='180';frame_gap_ms=1;gpu_timestamps=$true;present_stats=$true};identities=$identities;results=$results} | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $report -Encoding utf8
        Write-Output ("DONE {0} {1} FPS={2:F3} worst-bucket={3} long50={4} frames={5} CPU={6}%" -f $Case,$label,$results[-1].mean_display_fps,$scene.min,$results[-1].long_frames_50ms,$scene.frame_gap_samples.Count,$after.PercentProcessorTime)
    }
} finally {
    foreach($name in $saved.Keys){
        if($null -eq $saved[$name]){Remove-Item -LiteralPath ('Env:'+ $name) -ErrorAction SilentlyContinue}
        else{[Environment]::SetEnvironmentVariable($name,$saved[$name],'Process')}
    }
}
