# Compare implementation modes on the same native board without host input.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$NamePrefix,
    [ValidateRange(1,255)][int]$EnabledMode=2,
    [ValidateRange(0,255)][int]$ReferenceMode=0,
    [ValidateSet('Geometry','Kernel','VertexInputs','VertexDecode','PipelineEnv')][string]$Feature='Geometry',
    [ValidateRange(5,40)][int]$Seconds=20,
    [string]$SessionFile='',
    [switch]$StopAfter
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$initial=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
if($initial.kind -ne 'hidden-native-probe'){throw 'Only an isolated native Probe is permitted'}
if($Feature -eq 'Kernel'){
    if($initial.build_options.PSObject.Properties.Name -contains 'PORT_DYNAMIC_KERNEL_HOOK' -and $initial.build_options.PORT_DYNAMIC_KERNEL_HOOK -notin @('True','ON','1')){throw 'The per-instruction kernel experiment hook is compiled out'}
    if($EnabledMode -gt 2 -or $ReferenceMode -gt 2 -or $initial.build_options.PORT_DYNAMIC_KERNEL -notin @('ON','True','1')){throw 'This isolated build cannot switch the guarded kernel'}
    $setter=Join-Path $PSScriptRoot 'set-probe-dynamic-kernel.ps1'
}elseif($Feature -in @('VertexInputs','VertexDecode','PipelineEnv')){
    if($EnabledMode -gt 1 -or $ReferenceMode -gt 1){throw 'Vertex inputs accept only modes 0/1'}
    $setter=Join-Path $PSScriptRoot 'set-probe-mask-inputs.ps1'
}else{
    if(($EnabledMode -band 2) -and $initial.build_options.PORT_SPU_VBMI_RUNTIME -notin @('ON','True','1')){throw 'This isolated build cannot switch VBMI at runtime'}
    $setter=Join-Path $PSScriptRoot 'set-probe-geometry-leaf.ps1'
}
$report=Join-Path $root "artifacts/$NamePrefix-report.json"
foreach($path in @($report)+@('reference-a','enabled','reference-b' | ForEach-Object {Join-Path $root "artifacts/$NamePrefix-$_.json"})){
    if(Test-Path -LiteralPath $path){throw "Existing measurement evidence is preserved: $path"}
}
$windows=@()
foreach($item in @(@{name='reference-a';mode=$ReferenceMode},@{name='enabled';mode=$EnabledMode},@{name='reference-b';mode=$ReferenceMode})){
    if($Feature -eq 'PipelineEnv'){
        & $setter -SessionFile $SessionFile -Enabled $item.mode -PipelineEnv | Out-Null
    }elseif($Feature -eq 'VertexDecode'){
        & $setter -SessionFile $SessionFile -Enabled $item.mode -Decode | Out-Null
    }elseif($Feature -eq 'Kernel' -and $windows.Count){
        & $setter -SessionFile $SessionFile -Enabled $item.mode -ResumePaused | Out-Null
    }else{
        & $setter -SessionFile $SessionFile -Enabled $item.mode | Out-Null
    }
    if($windows.Count){
        if($Feature -ne 'Kernel'){
            & (Join-Path $PSScriptRoot 'send-probe-input.ps1') -SessionFile $SessionFile -Mask 0x4000 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null
        }
        Start-Sleep -Milliseconds 500
    }
    $name=$NamePrefix+'-'+$item.name
    & (Join-Path $PSScriptRoot 'measure-probe-scene.ps1') -Name $name -Seconds $Seconds -PauseAfter -SessionFile $SessionFile | Out-Null
    $window=Get-Content -LiteralPath (Join-Path $root "artifacts/$name.json") -Raw | ConvertFrom-Json
    if($window.session.pid -ne $initial.pid -or $window.session.executable_sha256 -ne $initial.executable_sha256 -or @($window.samples | Where-Object {$_.speed -ne 1}).Count){throw 'Process, binary or 1x logic invariant changed'}
    $values=@($window.samples | ForEach-Object {$_.presents})
    $windows+=([ordered]@{mode=$item.mode;measurement="artifacts/$name.json";count=$window.count;mean=($values | Measure-Object -Average).Average;median=$window.median;min=$window.min;max=$window.max;begin=$window.begin.path;end=$window.end.path})
}
$result=[ordered]@{kind='Same-process hidden native implementation comparison; not foreground FPS proof';scene_verified=$false;feature=$Feature;session=$initial;enabled_mode=$EnabledMode;reference_mode=$ReferenceMode;windows=$windows;verification='Inspect every begin/end final frame; exclude menus, failures and incomplete scenes'}
$result | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $report
if($StopAfter){
    $info=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
    $owned=Get-Process -Id $info.pid -ErrorAction SilentlyContinue
    if($owned -and $owned.ProcessName -eq 'DSIgnitionProbe' -and $owned.Path -eq $info.executable){Stop-Process -Id $owned.Id -Force}
    $info.stage='Implementation comparison complete; own probe stopped'
    Write-ProbeSessionJson $SessionFile $info
    Write-ProbeSessionJson (Join-Path $root "artifacts/probe-session-$($info.stamp).json") $info
}
[ordered]@{report=$report;windows=$windows} | ConvertTo-Json -Depth 4 -Compress
