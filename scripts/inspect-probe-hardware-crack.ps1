# Observe the current original v7 board and its rotating/receiving parts.
# Authored records determine coordinates; unused file capacity is ignored.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
    [string]$SessionFile='',
    [string]$PlacementPlan=''
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$session=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
if((Get-FileHash -LiteralPath (Join-Path $root 'game/work/NPUB30269/EBOOT.ELF')).Hash.ToLowerInvariant() -ne '9b912b568c105e18b51b22199d4e37a61e9859ef7f903e47fee4c28082c4c140'){throw 'Unsupported original ELF'}
$level=@(foreach($log in @($session.stdout,$session.stderr)){Select-String -LiteralPath $log -Pattern '\[fs\] open .*hardwarecrack[/\\](hack_[A-Za-z0-9_]+\.crack)' | ForEach-Object {$_.Matches[0].Groups[1].Value}}) | Select-Object -Last 1
if(-not $level){throw 'No loaded native HC level was observed'}
$source=Join-Path $session.hdd0 ('game/NPUB30269/USRDIR/hardwarecrack/'+$level)
$authored=[IO.File]::ReadAllBytes($source)
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing HC observations are preserved'}
$null=New-Item -ItemType Directory -Path $folder
$sequence=0;$clock=[Diagnostics.Stopwatch]::StartNew()
function BE32([byte[]]$Data,[int]$At){[uint32](([uint64]$Data[$At] -shl 24) -bor ([uint64]$Data[$At+1] -shl 16) -bor ([uint64]$Data[$At+2] -shl 8) -bor $Data[$At+3])}
function Float([byte[]]$Data,[int]$At){[BitConverter]::ToSingle([byte[]]@($Data[$At+3],$Data[$At+2],$Data[$At+1],$Data[$At]),0)}
function Read-Memory([uint32]$Address,[int]$Count){
    $script:sequence++
    $out=Join-Path $folder ('read-{0:D2}-{1:X8}.bin' -f $script:sequence,$Address)
    & (Join-Path $PSScriptRoot 'read-probe-memory.ps1') -SessionFile $SessionFile -Address ('{0:X8}' -f $Address) -Bytes $Count -Output $out | Out-Null
    return ,([IO.File]::ReadAllBytes($out))
}
if($authored.Length -lt 44 -or $authored[0] -ne 0 -or $authored[1] -ne 7){throw 'Only original v7 authored boards are supported'}
$width=[int]$authored[2];$height=[int]$authored[3];$count=BE32 $authored 4
if($width -notin 1..20 -or $height -notin 1..20 -or $count -lt 1 -or $count -gt 400 -or 44+52*$count -gt $authored.Length){throw 'Invalid authored board bounds'}
$global=Read-Memory 0x2c8700 8
$manager=Read-Memory (BE32 $global 4) 0x20
if((BE32 $manager 0) -ne 0x271848){throw 'Unexpected native state manager'}
$gameAddress=BE32 $manager 8
$game=Read-Memory $gameAddress 0x400
if((BE32 $game 0) -ne 0x271e68){throw 'Current native state is not the game manager'}
$nativeRoot=BE32 $game 0x3b0
$board=Read-Memory $nativeRoot 0xe20
if((BE32 $board 0) -ne 0x2721c0 -or (BE32 $board 0x40c) -ne $width -or (BE32 $board 0x410) -ne $height){throw 'Current native game/board differs from the authored level'}
$parts=@(for($index=0;$index -lt $count;$index++){
    $at=44+52*$index;$kind=BE32 $authored $at
    if($kind -notin @(4,5,6,10)){continue}
    $x=[int]$authored[$at+12];$y=[int]$authored[$at+13]
    if($x -ge $width -or $y -ge $height){throw 'Authored part lies outside native board'}
    $address=BE32 $board (0x518+4*($x*20+$y))
    if(-not $address){throw 'Expected native part is missing'}
    $bytes=if($kind -eq 10){0x110}else{0xf0}
    $p=Read-Memory $address $bytes
    if((BE32 $p 0x54) -ne $kind -or (BE32 $p 0x64) -ne $nativeRoot+0x4f0 -or $p[4] -ne $x -or $p[5] -ne $y){throw 'Native part type, owner or coordinates differ'}
    $row=[ordered]@{x=$x;y=$y;type=$kind;address=('0x{0:X8}' -f $address);current_angle=Float $p 0x30;read_elapsed_seconds=[Math]::Round($clock.Elapsed.TotalSeconds,3)}
    if($kind -eq 10){$row['rotation_counter_raw']=BE32 $p 0x100}
    else{$row['receiver_active_raw']=$p[0x68]}
    $row
})
$placed=@()
if($PlacementPlan){
    $plan=Get-Content -LiteralPath $PlacementPlan -Raw | ConvertFrom-Json
    if($plan.level -ne $level -or $plan.width -ne $width -or $plan.height -ne $height -or $plan.source_sha256 -ne (Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant()){throw 'Placement plan differs from loaded native level'}
    foreach($target in $plan.reflectors){
        $x=[int]$target.x;$y=[int]$target.y
        if($x -lt 0 -or $x -ge $width -or $y -lt 0 -or $y -ge $height -or $target.degrees -notin @(45,135)){throw 'Invalid planned reflector'}
        $address=BE32 $board (0x518+4*($x*20+$y))
        if(-not $address){throw 'Planned reflector is absent'}
        $p=Read-Memory $address 0x70
        if((BE32 $p 0x54) -ne 2 -or (BE32 $p 0x64) -ne $nativeRoot+0x4f0){throw 'Planned cell is not a native reflector'}
        $angle=(Float $p 0x30)*180/[Math]::PI
        $normalized=(($angle%180)+180)%180
        if([Math]::Abs($normalized-$target.degrees) -gt .02){throw 'Native reflector changed orientation'}
        $placed+=@{x=$x;y=$y;type=2;degrees=$angle;address=('0x{0:X8}' -f $address)}
    }
}
$afterGame=Read-Memory $gameAddress 0x400
if((BE32 $afterGame 0x3b0) -ne $nativeRoot){throw 'Native scene changed during observation'}
$occupied=0
for($x=0;$x -lt $width;$x++){for($y=0;$y -lt $height;$y++){if(BE32 $board (0x518+4*($x*20+$y))){$occupied++}}}
$record=[ordered]@{kind='read-only current native Hardware Crack observation';pid=$session.pid;session_stamp=$session.stamp;profile=$session.profile;executable_sha256=$session.executable_sha256;native_root=('0x{0:X8}' -f $nativeRoot);level=$level;source_sha256=(Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant();width=$width;height=$height;authored_parts=$count;occupied_native_cells=$occupied;cursor=@([int]$board[0x450],[int]$board[0x452]);parts=$parts;planned_reflectors=$placed;read_elapsed_seconds=[Math]::Round($clock.Elapsed.TotalSeconds,3);snapshot_is_atomic=$false;guest_memory_writes=$false;input_generated=$false}
$record | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $folder 'report.json') -Encoding utf8
$record | ConvertTo-Json -Depth 8 -Compress
