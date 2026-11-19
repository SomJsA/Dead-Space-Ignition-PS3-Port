# Compare frozen binaries on three independent copies of the same native save.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$NamePrefix,
    [Parameter(Mandatory=$true)][string]$ReferenceExecutable,
    [Parameter(Mandatory=$true)][string]$EnabledExecutable,
    [Parameter(Mandatory=$true)][string]$Checkpoint,
    [Parameter(Mandatory=$true)][string]$Hdd0Root,
    [ValidateRange(0,255)][int]$ReferenceGeometryMode=54,
    [ValidateRange(0,255)][int]$EnabledGeometryMode=52,
    [ValidateRange(5,40)][int]$Seconds=20,
    [ValidateRange(0,60)][int]$WarmupSeconds=20,
    [switch]$AfterTargetCross
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
$report=Join-Path $root "artifacts/$NamePrefix-report.json"
if(Test-Path -LiteralPath $report){throw 'Existing cross-build evidence is preserved'}
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Inspect the live Probe before starting a cross-build comparison'}
foreach($exe in @($ReferenceExecutable,$EnabledExecutable)){
    $path=[IO.Path]::GetFullPath($exe)
    if([IO.Path]::GetFileName($path) -ne 'DSIgnitionProbe.exe' -or -not $path.StartsWith((Join-Path $root 'port/ds-ignition/'),[StringComparison]::OrdinalIgnoreCase)){throw 'Only project Probe binaries are permitted'}
}
$previous=@{}
foreach($item in Get-ChildItem Env: | Where-Object {$_.Name -match '^(DSIGN_|SPU_|SPURS_|D3D12_MASK_INPUTS|D3D12_VERTEX_SIMD|D3D12_FP_ENV_CACHE|D3D12_PACE_STATS)'}){$previous[$item.Name]=$item.Value}
$windows=@()
try{
    foreach($key in $previous.Keys){Set-NativeProcessEnvironment $key $null}
    foreach($item in @(@{label='reference-a';exe=$ReferenceExecutable;mode=$ReferenceGeometryMode},@{label='enabled';exe=$EnabledExecutable;mode=$EnabledGeometryMode},@{label='reference-b';exe=$ReferenceExecutable;mode=$ReferenceGeometryMode})){
        if(Get-Process DSIgnitionPlay -ErrorAction SilentlyContinue){throw 'Player game running; postpone the independent comparison'}
        $name=$NamePrefix+'-'+$item.label
        $env:DSIGN_GEOMETRY_LEAF=[string]$item.mode;$env:DSIGN_GEOMETRY_EXTRA='0';$env:DSIGN_DYNAMIC_KERNEL='0'
        $env:D3D12_MASK_INPUTS='0';$env:D3D12_VERTEX_SIMD='0';$env:D3D12_FP_ENV_CACHE='1';$env:D3D12_PACE_STATS='1'
        & (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'save-checkpoint.py') restore --profile $name --checkpoint $Checkpoint | Out-Null
        if($LASTEXITCODE){throw 'Native save restore failed'}
        try{
            & (Join-Path $PSScriptRoot 'start-local-probe.ps1') -Hdd0Root $Hdd0Root -Profile $name -Stage Gameplay -TimeoutSeconds 180 -MaxFps 30 -BootSpeed 4 -DelayBeforeCapture $WarmupSeconds -Captures 1 -Executable $item.exe | Out-Null
            if($AfterTargetCross){
                & (Join-Path $PSScriptRoot 'send-probe-input.ps1') -Mask 0x4000 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null
                Start-Sleep -Seconds 3
            }
            & (Join-Path $PSScriptRoot 'measure-probe-scene.ps1') -Name $name -Seconds $Seconds -PauseAfter | Out-Null
            $m=Get-Content -LiteralPath (Join-Path $root "artifacts/$name.json") -Raw | ConvertFrom-Json
            if(-not $m.count -or @($m.samples | Where-Object {$_.speed -ne 1}).Count){throw 'Expected nonempty 1x native samples'}
            $values=@($m.samples | ForEach-Object {$_.presents})
            $windows+=([ordered]@{label=$item.label;geometry_mode=$item.mode;warmup_seconds=$WarmupSeconds;after_target_cross=[bool]$AfterTargetCross;measurement="artifacts/$name.json";session=$m.session;count=$m.count;mean=($values | Measure-Object -Average).Average;median=$m.median;min=$m.min;max=$m.max;begin=$m.begin.path;end=$m.end.path})
            Write-ProbeSessionJson $report ([ordered]@{kind='Cross-build hidden native 1x cap30 comparison; separate processes, same restored native save';complete=$false;checkpoint=[IO.Path]::GetFullPath($Checkpoint);windows=$windows;manual_frame_review_pending=$true})
        }finally{
            $sessionFile=Join-Path $root 'artifacts/probe-current.json'
            $info=Get-Content -LiteralPath $sessionFile -Raw | ConvertFrom-Json
            $owned=Get-Process -Id $info.pid -ErrorAction SilentlyContinue
            if($owned -and $info.profile -eq $name -and $owned.ProcessName -eq 'DSIgnitionProbe' -and $owned.Path -eq $info.executable){Stop-Process -Id $owned.Id -Force;$owned.WaitForExit(5000) | Out-Null;$info.stage='Cross-build window complete; own probe stopped';Write-ProbeSessionJson $sessionFile $info;Write-ProbeSessionJson (Join-Path $root "artifacts/probe-session-$($info.stamp).json") $info}
        }
    }
    Write-ProbeSessionJson $report ([ordered]@{kind='Cross-build hidden native 1x cap30 comparison; separate processes, same restored native save';complete=$true;checkpoint=[IO.Path]::GetFullPath($Checkpoint);windows=$windows;manual_frame_review_pending=$true})
}finally{
    foreach($key in @('DSIGN_GEOMETRY_LEAF','DSIGN_GEOMETRY_EXTRA','DSIGN_DYNAMIC_KERNEL','D3D12_MASK_INPUTS','D3D12_VERTEX_SIMD','D3D12_FP_ENV_CACHE','D3D12_PACE_STATS')){Set-NativeProcessEnvironment $key $null}
    foreach($key in $previous.Keys){Set-NativeProcessEnvironment $key $previous[$key]}
}
[ordered]@{report=$report;windows=@($windows | ForEach-Object {[ordered]@{label=$_.label;mean=$_.mean;median=$_.median;min=$_.min;max=$_.max}})} | ConvertTo-Json -Depth 4 -Compress
