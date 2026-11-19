# Bounded center-lane experiment, not a general Trace Route solver. It uses
# ordinary internal stick/boost reports and reads the original simulation.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
    [ValidateRange(10,90)][int]$Seconds=60,
    [switch]$ResumePaused
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
$sessionFile=Join-Path $root 'artifacts/probe-current.json'
$session=Get-Content -LiteralPath $sessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $session.pid -ErrorAction SilentlyContinue
if($session.kind -ne 'hidden-native-probe' -or $session.profile -notmatch '^tr-' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $session.executable){throw 'An owned hidden TR Probe/profile is required'}
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing driving evidence is preserved'}
$null=New-Item -ItemType Directory -Path $folder
$initial=& (Join-Path $PSScriptRoot 'inspect-probe-trace-route.ps1') -Name ($Name+'-initial') -PrimaryOnly | ConvertFrom-Json
if($initial.traces[0].field4dc -ne 1 -or $initial.traces[0].vtable -ne '0x002729B8'){throw 'Expected original local Trace 1'}
$nativeRoot=[Convert]::ToUInt32($initial.native_root.Substring(2),16)
$gameManager=[Convert]::ToUInt32($initial.game_manager.Substring(2),16)
$world=[Convert]::ToUInt32($initial.world.Substring(2),16)
$trace=[Convert]::ToUInt32($initial.traces[0].address.Substring(2),16)
$profileFile=Join-Path $root ('artifacts/profiles/'+$session.profile+'/dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA/PROFILE.DAT')
$record=[ordered]@{kind='bounded internal-input center-lane Trace Route experiment';session=$session;initial=$initial;profile_before_sha256=(Get-FileHash -LiteralPath $profileFile).Hash.ToLowerInvariant();samples=@();outcome='running';native_win_verified=$false;guest_memory_writes=$false}
$clock=[Diagnostics.Stopwatch]::StartNew();$sequence=0
function Guard {
    if($owned.HasExited){throw 'Owned Probe exited'}
    if(Get-Process DSIgnitionPlay,DSIgnitionRecomp -ErrorAction SilentlyContinue){throw 'Player game appeared; stop private driving'}
    $current=Get-Content -LiteralPath $sessionFile -Raw | ConvertFrom-Json
    if($current.pid -ne $session.pid -or $current.stamp -ne $session.stamp){throw 'Probe ownership changed'}
    if((Get-Content -LiteralPath $session.speed -Raw).Trim() -ne '1'){throw 'Driving requires 1x guest logic'}
}
function BE32([byte[]]$Data,[int]$At){[uint32](([uint64]$Data[$At] -shl 24) -bor ([uint64]$Data[$At+1] -shl 16) -bor ([uint64]$Data[$At+2] -shl 8) -bor $Data[$At+3])}
function Float([byte[]]$Data,[int]$At){[BitConverter]::ToSingle([byte[]]@($Data[$At+3],$Data[$At+2],$Data[$At+1],$Data[$At]),0)}
function Read-Memory([uint32]$Address,[int]$Count){
    Guard;$script:sequence++
    $path=Join-Path $folder ('read-{0:D4}-{1:X8}.bin' -f $script:sequence,$Address)
    & (Join-Path $PSScriptRoot 'read-probe-memory.ps1') -Address ('{0:X8}' -f $Address) -Bytes $Count -Output $path | Out-Null
    return ,([IO.File]::ReadAllBytes($path))
}
function Press([string]$Mask,[int]$Axis,[int]$Reports){
    Guard
    & (Join-Path $PSScriptRoot 'send-probe-input.ps1') -Mask $Mask -Reports $Reports -LeftX $Axis -HoldMilliseconds 0 -Release | Out-Null
}
try {
    if($ResumePaused){Press '0x4000' 128 4;Start-Sleep -Milliseconds 100}
    while($clock.Elapsed.TotalSeconds -lt $Seconds){
        $game=Read-Memory $gameManager 0x400
        if((BE32 $game 0x3b0) -ne $nativeRoot){$record.outcome='Native game manager changed scene; stopped input';break}
        $header=Read-Memory $nativeRoot 0x480
        if((BE32 $header 0) -ne 0x2726f8 -or (BE32 $header 0x440) -ne $world){$record.outcome='Native root/world changed; stopped input';break}
        $table=Read-Memory ($world+0x7ab4) 40
        if((BE32 $table 0) -ne $trace){$record.outcome='Primary native trace changed; stopped input';break}
        $state=Read-Memory $trace 0xd20
        if((BE32 $state 0) -ne 0x2729b8 -or (BE32 $state 0x434) -ne $world -or (BE32 $state 0x4dc) -ne 1){$record.outcome='Local native trace identity changed; stopped input';break}
        $course=Float $state 0x424;$lateral=Float $state 0x428;$speed=Float $state 0x4a8
        if([double]::IsNaN($course) -or [double]::IsNaN($lateral) -or [Math]::Abs($lateral) -gt 30 -or $course -lt 0 -or $course -gt 10000){throw 'Invalid native driving coordinates'}
        $phase=BE32 $state 0x4e0
        $stock=BE32 $state 0xce0
        $axis=128;$reports=4;$mask='0'
        if($phase -eq 0){
            # Observed original coordinates: larger PAD LeftX moves toward
            # negative lateral values. Short report counts limit overshoot.
            if($lateral -gt 1.0){$axis=255;$reports=12}
            elseif($lateral -lt -1.0){$axis=0;$reports=12}
            if($stock -gt 0 -and [Math]::Abs($lateral) -lt 1.2 -and $speed -lt 11){$mask='0x8000';$reports=4}
        }
        $record.samples+=@{seconds=[Math]::Round($clock.Elapsed.TotalSeconds,3);course=$course;lateral=$lateral;speed_field4a8=$speed;phase4e0=$phase;stock_type2=$stock;mask=$mask;axis=$axis;reports=$reports}
        if($phase -ne 0){$record.outcome='Native trace left running phase; stopped input';break}
        Press $mask $axis $reports
        Write-ProbeSessionJson (Join-Path $folder 'report.json') $record
    }
    if($record.outcome -eq 'running'){
        $record.outcome='Bounded driving deadline reached; paused own race'
        Press '0x0008' 128 4
    }
} catch {
    $record.outcome=$_.Exception.Message
    throw
} finally {
    $record['elapsed_seconds']=[Math]::Round($clock.Elapsed.TotalSeconds,3)
    $record['memory_reads']=$sequence
    $record['profile_after_sha256']=(Get-FileHash -LiteralPath $profileFile).Hash.ToLowerInvariant()
    Write-ProbeSessionJson (Join-Path $folder 'report.json') $record
    if(-not $owned.HasExited){try{Write-NativePadReport $session.pad '0 1 128 128 128 128'}catch{}}
}
[ordered]@{report=(Join-Path $folder 'report.json');outcome=$record.outcome;samples=$record.samples.Count;elapsed_seconds=$record.elapsed_seconds;profile_changed=($record.profile_before_sha256 -ne $record.profile_after_sha256);native_win_verified=$false} | ConvertTo-Json -Compress
