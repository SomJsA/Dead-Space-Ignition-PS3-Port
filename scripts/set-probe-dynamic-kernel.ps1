param(
    [string]$SessionFile='',
    [Parameter(Mandatory=$true)][ValidateSet(0,1,2)][int]$Enabled,
    [switch]$ResumePaused
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$info=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $info.pid -ErrorAction SilentlyContinue
if($info.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $info.executable){throw 'A live isolated Probe is required'}
if($info.build_options.PORT_DYNAMIC_KERNEL -notin @('True','ON','1')){throw 'This build has no guarded dynamic kernel'}
if($info.build_options.PSObject.Properties.Name -contains 'PORT_DYNAMIC_KERNEL_HOOK' -and $info.build_options.PORT_DYNAMIC_KERNEL_HOOK -notin @('True','ON','1')){throw 'The per-instruction kernel experiment hook is compiled out'}
$control=$info.flags.DSIGN_DYNAMIC_KERNEL_CONTROL
if(-not $control -or -not [IO.Path]::GetFullPath($control).StartsWith((Join-Path $root 'artifacts/probe-kernel-'),[StringComparison]::OrdinalIgnoreCase)){throw 'No isolated kernel control file in this session'}
Write-NativePadReport $control ([string]$Enabled)
if($ResumePaused){
    # A paused board does not enter this kernel, so ACK cannot precede resume.
    & (Join-Path $PSScriptRoot 'send-probe-input.ps1') -SessionFile $SessionFile -Mask 0x4000 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null
}
$watch=[Diagnostics.Stopwatch]::StartNew()
do {
    $last=Select-String -LiteralPath $info.stderr -Pattern '^\[ignition\] dynamic kernel control=([0-2]) verified=([01])' | Select-Object -Last 1
    if($last -and $last.Matches[0].Groups[1].Value -eq [string]$Enabled){
        if($Enabled -and $last.Matches[0].Groups[2].Value -ne '1'){throw 'Live kernel bytes or entry preconditions differ; interpreter fallback remains active'}
        break
    }
    if($watch.Elapsed.TotalSeconds -gt 15){throw 'Probe has not acknowledged the kernel mode; preserve it for diagnosis'}
    Start-Sleep -Milliseconds 100
}while($true)
$event=[ordered]@{mode=$Enabled;utc=[DateTime]::UtcNow.ToString('o');ack=$last.Line}
$history=@();if($info.PSObject.Properties.Name -contains 'dynamic_kernel_history'){$history=@($info.dynamic_kernel_history)}
$info | Add-Member -NotePropertyName dynamic_kernel_history -NotePropertyValue @($history+$event) -Force
Write-ProbeSessionJson $SessionFile $info
Write-ProbeSessionJson (Join-Path $root "artifacts/probe-session-$($info.stamp).json") $info
$event | ConvertTo-Json -Compress
