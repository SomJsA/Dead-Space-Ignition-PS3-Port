param(
    [string]$SessionFile='',
    [ValidateSet('Inspect','HonorTimer','SystemTimer')][string]$Action='Inspect'
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$info=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $info.pid -ErrorAction SilentlyContinue
$allowed=Join-Path $root 'port/ds-ignition/'
if($info.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $info.executable -or -not $owned.Path.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'A live project Probe is required'}
if(-not ('IgnitionProbePolicy' -as [type])){
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class IgnitionProbePolicy {
    [StructLayout(LayoutKind.Sequential)] public struct Power { public UInt32 Version, ControlMask, StateMask; }
    [DllImport("kernel32.dll",SetLastError=true)] public static extern IntPtr OpenProcess(UInt32 access,bool inherit,UInt32 pid);
    [DllImport("kernel32.dll",SetLastError=true)] public static extern bool GetProcessInformation(IntPtr h,int kind,ref Power data,UInt32 size);
    [DllImport("kernel32.dll",SetLastError=true)] public static extern bool SetProcessInformation(IntPtr h,int kind,ref Power data,UInt32 size);
    [DllImport("kernel32.dll",SetLastError=true)] public static extern IntPtr OpenThread(UInt32 access,bool inherit,UInt32 tid);
    [DllImport("kernel32.dll")] public static extern int GetThreadDescription(IntPtr h,out IntPtr name);
    [DllImport("kernel32.dll")] public static extern IntPtr LocalFree(IntPtr memory);
    [DllImport("kernel32.dll")] public static extern bool CloseHandle(IntPtr h);
}
'@
}
$access=if($Action -eq 'Inspect'){0x1000}else{0x1200}
$handle=[IgnitionProbePolicy]::OpenProcess($access,$false,$owned.Id)
if($handle -eq [IntPtr]::Zero){throw 'Could not open own Probe'}
try {
    $before=[IgnitionProbePolicy+Power]::new();$before.Version=1
    if(-not [IgnitionProbePolicy]::GetProcessInformation($handle,4,[ref]$before,12)){throw "Cannot query Probe policy: $([Runtime.InteropServices.Marshal]::GetLastWin32Error())"}
    if($Action -ne 'Inspect'){
        $policy=$before
        # Only control the timer-resolution bit; preserve execution-speed policy.
        if($Action -eq 'HonorTimer'){$policy.ControlMask=$policy.ControlMask -bor 4;$policy.StateMask=$policy.StateMask -band (-bnot 4)}
        else{$policy.ControlMask=$policy.ControlMask -band (-bnot 4);$policy.StateMask=$policy.StateMask -band (-bnot 4)}
        if(-not [IgnitionProbePolicy]::SetProcessInformation($handle,4,[ref]$policy,12)){throw "Cannot set Probe timer policy: $([Runtime.InteropServices.Marshal]::GetLastWin32Error())"}
    }
    $after=[IgnitionProbePolicy+Power]::new();$after.Version=1
    if(-not [IgnitionProbePolicy]::GetProcessInformation($handle,4,[ref]$after,12)){throw 'Cannot verify Probe timer policy'}
}
finally {$null=[IgnitionProbePolicy]::CloseHandle($handle)}
$threads=@(foreach($thread in $owned.Threads){
    $name='';$h=[IgnitionProbePolicy]::OpenThread(0x0800,$false,$thread.Id)
    if($h -ne [IntPtr]::Zero){try{
        $pointer=[IntPtr]::Zero
        if([IgnitionProbePolicy]::GetThreadDescription($h,[ref]$pointer) -eq 0 -and $pointer -ne [IntPtr]::Zero){try{$name=[Runtime.InteropServices.Marshal]::PtrToStringUni($pointer)}finally{$null=[IgnitionProbePolicy]::LocalFree($pointer)}}
    }finally{$null=[IgnitionProbePolicy]::CloseHandle($h)}}
    [ordered]@{tid=$thread.Id;name=$name;cpu_total_ms=$thread.TotalProcessorTime.TotalMilliseconds}
})
$event=[ordered]@{action=$Action;utc=[DateTime]::UtcNow.ToString('o');control_before=$before.ControlMask;state_before=$before.StateMask;control_after=$after.ControlMask;state_after=$after.StateMask}
if($Action -ne 'Inspect'){
    $history=@();if($info.PSObject.Properties.Name -contains 'process_policy_history'){$history=@($info.process_policy_history)}
    $info | Add-Member -NotePropertyName process_policy_history -NotePropertyValue @($history+$event) -Force
    Write-ProbeSessionJson $SessionFile $info
    $sessionArchive=Join-Path $root "artifacts/probe-session-$($info.stamp).json"
    Write-ProbeSessionJson $sessionArchive $info
}
[ordered]@{pid=$owned.Id;policy=$event;threads=$threads} | ConvertTo-Json -Depth 5
