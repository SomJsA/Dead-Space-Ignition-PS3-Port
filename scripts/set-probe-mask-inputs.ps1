param([string]$SessionFile='',[Parameter(Mandatory=$true)][ValidateSet(0,1)][int]$Enabled,[switch]$Decode,[switch]$PipelineEnv)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$info=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $info.pid -ErrorAction SilentlyContinue
if($info.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $info.executable){throw 'A live isolated Probe is required'}
if($Decode -and $PipelineEnv){throw 'Select only one vertex/pipeline experiment'}
if($PipelineEnv){
    $control=$info.flags.D3D12_FP_ENV_CACHE_CONTROL;$prefix='artifacts/probe-fp-env-'
    $pattern='^\[FP-ENV\] control=([01])';$field='fp_env_history'
}elseif($Decode){
    if($Enabled -and $info.build_options.PORT_RSX_VERTEX_SIMD -notin @('True','ON','1')){throw 'This isolated build has no SSSE3 vertex decoder'}
    $control=$info.flags.D3D12_VERTEX_SIMD_CONTROL;$prefix='artifacts/probe-vp-decode-'
    $pattern='^\[VP-FETCH\] control=([01])';$field='vertex_decode_history'
}else{
    $control=$info.flags.D3D12_MASK_INPUTS_CONTROL;$prefix='artifacts/probe-vp-inputs-'
    $pattern='^\[VP-INPUTS\] control=([01])';$field='mask_input_history'
}
if(-not $control -or -not [IO.Path]::GetFullPath($control).StartsWith((Join-Path $root $prefix),[StringComparison]::OrdinalIgnoreCase)){throw 'No isolated vertex control path'}
Write-NativePadReport $control ([string]$Enabled)
$watch=[Diagnostics.Stopwatch]::StartNew()
do{
    $last=Select-String -LiteralPath $info.stderr -Pattern $pattern | Select-Object -Last 1
    if($last -and $last.Matches[0].Groups[1].Value -eq [string]$Enabled){break}
    if($watch.Elapsed.TotalSeconds -gt 15){throw 'Probe has not acknowledged its vertex-input mode; preserve it for diagnosis'}
    Start-Sleep -Milliseconds 100
}while($true)
$event=[ordered]@{enabled=$Enabled;decode=[bool]$Decode;pipeline_env=[bool]$PipelineEnv;utc=[DateTime]::UtcNow.ToString('o');ack=$last.Line}
$history=@();if($info.PSObject.Properties.Name -contains $field){$history=@($info.$field)}
$info | Add-Member -NotePropertyName $field -NotePropertyValue @($history+$event) -Force
Write-ProbeSessionJson $SessionFile $info
Write-ProbeSessionJson (Join-Path $root "artifacts/probe-session-$($info.stamp).json") $info
$event | ConvertTo-Json -Compress
