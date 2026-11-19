param(
    [string]$SessionFile='',
    [Parameter(Mandatory=$true)][ValidateRange(0,255)][int]$Enabled
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$info=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $info.pid -ErrorAction SilentlyContinue
if($info.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $info.executable){throw 'A live isolated Probe is required'}
if(($Enabled -band 2) -and $info.build_options.PORT_SPU_VBMI_RUNTIME -notin @('True','ON','1')){throw 'This isolated build has no runtime VBMI control'}
if(($Enabled -band 8) -and $info.build_options.PORT_SPU_WIDE_REPAIR -notin @('True','ON','1')){throw 'This isolated build has no runtime wide-float repair'}
if(($Enabled -band 16) -and $info.build_options.PORT_SPURS_JOB_ENV_CACHE -notin @('True','ON','1')){throw 'This isolated build has no runtime job environment cache'}
if(($Enabled -band 32) -and $info.build_options.PORT_SPURS_JOB_DIRECT_STAGE -notin @('True','ON','1')){throw 'This isolated build has no runtime direct job staging'}
if(($Enabled -band 64) -and $info.build_options.PORT_SPU_WORKLOAD_COMPARE_CACHE -notin @('True','ON','1')){throw 'This isolated build has no runtime exact workload cache'}
if(($Enabled -band 128) -and $info.build_options.PORT_PRECISE_GUEST_SLEEP -notin @('True','ON','1')){throw 'This isolated build has no runtime precise guest sleep'}
$control=$info.flags.DSIGN_GEOMETRY_LEAF_CONTROL
if(-not $control -or -not [IO.Path]::GetFullPath($control).StartsWith((Join-Path $root 'artifacts/probe-geometry-'),[StringComparison]::OrdinalIgnoreCase)){throw 'No isolated geometry control file in this session'}
Write-NativePadReport $control ([string]$Enabled)
$watch=[Diagnostics.Stopwatch]::StartNew()
do {
    $last=Select-String -LiteralPath $info.stderr -Pattern '^\[ignition\] geometry leaf control=([0-9]+)' | Select-Object -Last 1
    if($last -and $last.Matches[0].Groups[1].Value -eq [string]$Enabled){
        if(($Enabled -band 5) -and $last.Line -notmatch 'eligible=1'){
            throw 'Register diagnostics are active; the requested cache is using its reference fallback'
        }
        break
    }
    if($watch.Elapsed.TotalSeconds -gt 15){throw 'Probe did not acknowledge the geometry mode; leave it alive for diagnosis'}
    Start-Sleep -Milliseconds 100
}while($true)
$event=[ordered]@{enabled=$Enabled;register_cache=[bool]($Enabled -band 1);vbmi=[bool]($Enabled -band 2);caller_cache=[bool]($Enabled -band 4);wide_repair=[bool]($Enabled -band 8);job_env_cache=[bool]($Enabled -band 16);direct_stage=[bool]($Enabled -band 32);workload_compare_cache=[bool]($Enabled -band 64);precise_sleep=[bool]($Enabled -band 128);utc=[DateTime]::UtcNow.ToString('o');ack=$last.Line}
$history=@();if($info.PSObject.Properties.Name -contains 'geometry_leaf_history'){$history=@($info.geometry_leaf_history)}
$info | Add-Member -NotePropertyName geometry_leaf_history -NotePropertyValue @($history+$event) -Force
Write-ProbeSessionJson $SessionFile $info
Write-ProbeSessionJson (Join-Path $root "artifacts/probe-session-$($info.stamp).json") $info
$event | ConvertTo-Json -Compress
