# Execute a small, explicit reflector plan using only an owned hidden Probe's
# PAD_FILE. Guest memory is observed, never modified. Addresses are tied to the
# original ELF; the state chain and each cursor movement must agree at runtime.
param(
    [Parameter(Mandatory=$true)][string]$Plan,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$NamePrefix,
    [ValidateRange(10,300)][int]$TimeoutSeconds=120,
    [switch]$AllowConcurrentManualSession
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
$sessionFile=Join-Path $root 'artifacts/probe-current.json'
$session=Get-Content -LiteralPath $sessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $session.pid -ErrorAction SilentlyContinue
if($session.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $session.executable -or $session.profile -notmatch '^hc-'){throw 'An isolated HC Probe/profile is required'}
$allowedManual=$null
if($AllowConcurrentManualSession){
    $allowedManual=Get-Content (Join-Path $root 'artifacts/optimized-play-current.json') -Raw|ConvertFrom-Json
    $manualProcess=Get-Process -Id $allowedManual.pid -ErrorAction SilentlyContinue
    if($allowedManual.kind -ne 'optimized-native-user-play' -or $allowedManual.profile -notlike 'manual-*' -or
       -not $manualProcess -or $manualProcess.ProcessName -ne 'DSIgnitionPlay' -or $manualProcess.Path -ne $allowedManual.executable){throw 'Explicit concurrent manual session is not live'}
}
if((Get-FileHash -LiteralPath (Join-Path $root 'game/work/NPUB30269/EBOOT.ELF')).Hash.ToLowerInvariant() -ne '9b912b568c105e18b51b22199d4e37a61e9859ef7f903e47fee4c28082c4c140'){throw 'Unsupported original EBOOT'}
$planData=Get-Content -LiteralPath $Plan -Raw | ConvertFrom-Json
if($planData.level -notmatch '^hack_[A-Za-z0-9_]+\.crack$' -or -not $planData.reflectors -or $planData.reflectors.Count -gt 24){throw 'Invalid bounded reflector plan'}
if($planData.source_sha256 -notmatch '^[0-9a-f]{64}$'){throw 'Plan requires the original level SHA256'}
$levelFile=Join-Path $session.hdd0 ('game/NPUB30269/USRDIR/hardwarecrack/'+$planData.level)
if((Get-FileHash -LiteralPath $levelFile).Hash.ToLowerInvariant() -ne $planData.source_sha256){throw 'Native level differs from the reflector plan'}
$lastLevel=@(foreach($log in @($session.stdout,$session.stderr)){Select-String -LiteralPath $log -Pattern '\[fs\] open .*hack_[A-Za-z0-9_]+\.(hack|crack|tur)' | ForEach-Object {$_.Line}}) | Select-Object -Last 1
if(-not $lastLevel -or $lastLevel -notmatch [regex]::Escape($planData.level)){throw 'Plan does not match the loaded native level'}
$levelOpenPattern='\[fs\] open .*hardwarecrack[/\\]'+[regex]::Escape($planData.level)
function Get-LevelOpenCount {
    return @(foreach($log in @($session.stdout,$session.stderr)){Select-String -LiteralPath $log -Pattern $levelOpenPattern}).Count
}
$levelOpenCount=Get-LevelOpenCount
$folder=Join-Path $root ('artifacts/'+$NamePrefix)
if(Test-Path -LiteralPath $folder){throw 'Existing autoplay evidence is preserved'}
$null=New-Item -ItemType Directory -Path $folder
$record=[ordered]@{kind='bounded native Hardware Crack reflector plan';session=$session;plan=$planData;guest_memory_writes=$false;inputs=@();observations=@();outcome='running';native_win_verified=$false}
$record['concurrent_manual_session']=$allowedManual
$record['performance_proof']=$false
$record['native_level_open_count_at_start']=$levelOpenCount
$clock=[Diagnostics.Stopwatch]::StartNew()
$readNumber=0
function Guard {
    if($clock.Elapsed.TotalSeconds -gt $TimeoutSeconds){throw 'Reflector plan deadline reached'}
    if($owned.HasExited){throw 'Owned Probe exited'}
    if((Get-LevelOpenCount) -ne $levelOpenCount){throw 'Native level reloaded; discard old component pointers and replan'}
    foreach($player in @(Get-Process DSIgnitionPlay,DSIgnitionRecomp -ErrorAction SilentlyContinue)){
        if(-not $allowedManual -or $player.Id -ne $allowedManual.pid -or $player.Path -ne $allowedManual.executable){throw 'An unapproved player game appeared; stop the private trial'}
    }
    if($allowedManual){
        $manualNow=Get-Content (Join-Path $root 'artifacts/optimized-play-current.json') -Raw|ConvertFrom-Json
        if($manualNow.stamp -ne $allowedManual.stamp){throw 'Concurrent manual session changed'}
    }
    $current=Get-Content -LiteralPath $sessionFile -Raw | ConvertFrom-Json
    if($current.pid -ne $session.pid -or $current.stamp -ne $session.stamp){throw 'Probe ownership changed'}
    if((Get-Content -LiteralPath $session.speed -Raw).Trim() -ne '1'){throw 'Autoplay requires 1x guest logic'}
}
function BE32([byte[]]$Data,[int]$Offset){
    [uint32](([uint64]$Data[$Offset] -shl 24) -bor ([uint64]$Data[$Offset+1] -shl 16) -bor ([uint64]$Data[$Offset+2] -shl 8) -bor $Data[$Offset+3])
}
function BEFloat([byte[]]$Data,[int]$Offset){
    $word=[byte[]]@($Data[$Offset+3],$Data[$Offset+2],$Data[$Offset+1],$Data[$Offset])
    [BitConverter]::ToSingle($word,0)
}
function Read-Memory([uint32]$NativeAddress,[int]$Count){
    Guard
    $script:readNumber++
    $path=Join-Path $folder ('read-{0:D3}-{1:X8}.bin' -f $script:readNumber,$NativeAddress)
    & (Join-Path $PSScriptRoot 'read-probe-memory.ps1') -SessionFile $sessionFile -Address ('{0:X8}' -f $NativeAddress) -Bytes $Count -Output $path | Out-Null
    return ,([IO.File]::ReadAllBytes($path))
}
function Press([string]$Mask){
    Guard
    & (Join-Path $PSScriptRoot 'send-probe-input.ps1') -SessionFile $sessionFile -Mask $Mask -Reports 4 -HoldMilliseconds 200 -Release | Out-Null
    # Keep a released game update between two presses of the same button.
    Start-Sleep -Milliseconds 100
    $record.inputs+=@{seconds=[Math]::Round($clock.Elapsed.TotalSeconds,3);mask=$Mask}
}
$nativeRoot=[uint32]0
function Read-Board {
    $data=Read-Memory $nativeRoot 0xE20
    if((BE32 $data 0) -ne 0x2721c0 -or (BE32 $data 0x40c) -ne $planData.width -or (BE32 $data 0x410) -ne $planData.height){throw 'Native HC board identity changed'}
    return ,$data
}
try {
    $global=Read-Memory 0x2c8700 8
    $manager=Read-Memory (BE32 $global 4) 0x20
    if((BE32 $manager 0) -ne 0x271848){throw 'Unexpected native state manager'}
    $game=Read-Memory (BE32 $manager 8) 0x400
    if((BE32 $game 0) -ne 0x271e68){throw 'Unexpected native game manager'}
    $nativeRoot=BE32 $game 0x3b0
    $record['native_hc_address']=('0x{0:X8}' -f $nativeRoot)
    foreach($target in $planData.reflectors){
        $x=[int]$target.x;$y=[int]$target.y;$wanted=[int]$target.degrees
        $kind=if($target.PSObject.Properties.Name -contains 'type'){[int]$target.type}else{2}
        $removing=($target.PSObject.Properties.Name -contains 'action') -and $target.action -eq 'remove'
        $breaking=($target.PSObject.Properties.Name -contains 'action') -and $target.action -eq 'break'
        if($x -lt 0 -or $x -ge $planData.width -or $y -lt 0 -or $y -ge $planData.height -or $kind -notin @(2,3,7,10) -or ($kind -in @(3,10) -and -not $breaking) -or ($kind -eq 2 -and -not $removing -and $wanted -notin @(45,135))){throw 'Invalid reflector/projector target'}
        $board=Read-Board
        for($steps=0;$steps -lt 40;$steps++){
            $cx=[int]$board[0x450];$cy=[int]$board[0x452]
            if($cx -eq $x -and $cy -eq $y){break}
            if($cx -ne $x){$mask=if($cx -lt $x){'0x0020'}else{'0x0080'}}
            else{$mask=if($cy -lt $y){'0x0040'}else{'0x0010'}}
            Press $mask
            $next=Read-Board
            $dx=[int]$next[0x450]-$cx;$dy=[int]$next[0x452]-$cy
            $expectedX=if($mask -eq '0x0020'){1}elseif($mask -eq '0x0080'){-1}else{0}
            $expectedY=if($mask -eq '0x0040'){1}elseif($mask -eq '0x0010'){-1}else{0}
            if($dx -ne $expectedX -or $dy -ne $expectedY){throw "Cursor movement differed: ($cx,$cy) -> ($($next[0x450]),$($next[0x452]))"}
            $board=$next
        }
        if($board[0x450] -ne $x -or $board[0x452] -ne $y){throw 'Cursor did not reach target'}
        $cell=0x518+4*($x*20+$y)
        $part=BE32 $board $cell
        if($target.PSObject.Properties.Name -contains 'action'){
            if($target.action -notin @('remove','break') -or -not $part -or ($breaking -and $kind -notin @(3,10))){throw 'Only bounded native pickup/break of a matching component is supported'}
            $piece=Read-Memory $part 0x70
            if((BE32 $piece 0x54) -ne $kind){throw 'Removal target differs; preserve it'}
            Press $(if($breaking){'0x1000'}else{'0x2000'})
            for($settle=0;$settle -lt 8;$settle++){
                $board=Read-Board
                if(-not (BE32 $board $cell)){break}
                Start-Sleep -Milliseconds 120
            }
            if(BE32 $board $cell){throw 'Native pickup/break did not clear the planned cell; preserve inventory and replan'}
            $record.observations+=@{x=$x;y=$y;type=$kind;removed=$true;action=[string]$target.action}
            Write-ProbeSessionJson (Join-Path $folder 'report.json') $record
            continue
        }
        if(-not $part){
            Press $(if($kind -eq 7){'0x8000'}else{'0x4000'})
            for($settle=0;$settle -lt 8;$settle++){
                $board=Read-Board;$part=BE32 $board $cell
                if($part){break}
                Start-Sleep -Milliseconds 120
            }
        }
        if(-not $part){throw 'Native placement did not create a reflector'}
        $piece=Read-Memory $part 0x70
        if((BE32 $piece 0x54) -ne $kind){throw 'Target contains a different native component; preserve it'}
        if($kind -eq 7){
            $record.observations+=@{x=$x;y=$y;part=('0x{0:X8}' -f $part);type=7;angle_verified=$false}
            Write-ProbeSessionJson (Join-Path $folder 'report.json') $record
            continue
        }
        $matched=$false
        for($turn=0;$turn -lt 4;$turn++){
            # +0x24 is the authored/base angle, while +0x30 holds the native
            # current angle. A newly placed reflector starts at 45 degrees.
            $angle=(BEFloat $piece 0x30)*180/[Math]::PI
            $normalized=(($angle%180)+180)%180
            if([Math]::Abs($normalized-$wanted) -lt 0.02 -or [Math]::Abs($normalized-$wanted-180) -lt 0.02){$matched=$true;break}
            Press '0x4000'
            # Rotation/pickup can replace or retire the old object. Never
            # dereference a pointer retained across a native input update.
            for($settle=0;$settle -lt 8;$settle++){
                $board=Read-Board
                $part=BE32 $board $cell
                if($part){break}
                Start-Sleep -Milliseconds 120
            }
            if(-not $part){throw 'Native rotation retired the component; replan from the current board'}
            $piece=Read-Memory $part 0x70
            if((BE32 $piece 0x54) -ne $kind -or $piece[4] -ne $x -or $piece[5] -ne $y -or (BE32 $piece 0x64) -ne $nativeRoot+0x4f0){throw 'Native component changed during rotation; preserve the current board'}
        }
        if(-not $matched){throw 'Native reflector orientation did not match plan'}
        $record.observations+=@{x=$x;y=$y;part=('0x{0:X8}' -f $part);type=2;degrees=$angle}
        Write-ProbeSessionJson (Join-Path $folder 'report.json') $record
    }
    $record.outcome='Plan admitted and native cursor/reflector states verified; win must be checked separately'
} catch {
    $record.outcome=$_.Exception.Message
    throw
} finally {
    $record['elapsed_seconds']=[Math]::Round($clock.Elapsed.TotalSeconds,3)
    $record['memory_reads']=$script:readNumber
    Write-ProbeSessionJson (Join-Path $folder 'report.json') $record
    # Do not resume a menu or invent a win on error. Release our own PAD only.
    if(-not $owned.HasExited){
        try {Write-NativePadReport $session.pad '0 1 128 128 128 128'}catch{}
    }
}
$record | ConvertTo-Json -Depth 8 -Compress
