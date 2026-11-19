# Read current native state through the live manager chain; race retries can
# replace the world and traces, so an address from an older sample is unsafe.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
    [string]$SessionFile='',
    [switch]$PrimaryOnly
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$session=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$elf=Join-Path $root 'game/work/NPUB30269/EBOOT.ELF'
if((Get-FileHash -LiteralPath $elf).Hash.ToLowerInvariant() -ne '9b912b568c105e18b51b22199d4e37a61e9859ef7f903e47fee4c28082c4c140'){throw 'Unsupported original ELF'}
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing trace observations are preserved'}
$null=New-Item -ItemType Directory -Path $folder
$sequence=0
$readClock=[Diagnostics.Stopwatch]::StartNew()
function BE32([byte[]]$Data,[int]$At){[uint32](([uint64]$Data[$At] -shl 24) -bor ([uint64]$Data[$At+1] -shl 16) -bor ([uint64]$Data[$At+2] -shl 8) -bor $Data[$At+3])}
function Float([byte[]]$Data,[int]$At){[BitConverter]::ToSingle([byte[]]@($Data[$At+3],$Data[$At+2],$Data[$At+1],$Data[$At]),0)}
function Read-Memory([uint32]$Address,[int]$Count){
    $script:sequence++
    $out=Join-Path $folder ('read-{0:D2}-{1:X8}.bin' -f $script:sequence,$Address)
    & (Join-Path $PSScriptRoot 'read-probe-memory.ps1') -SessionFile $SessionFile -Address ('{0:X8}' -f $Address) -Bytes $Count -Output $out | Out-Null
    return ,([IO.File]::ReadAllBytes($out))
}
$global=Read-Memory 0x2c8700 8
$manager=Read-Memory (BE32 $global 4) 0x20
if((BE32 $manager 0) -ne 0x271848){throw 'Unexpected native state manager'}
$gameAddress=BE32 $manager 8
$game=Read-Memory $gameAddress 0x400
if((BE32 $game 0) -ne 0x271e68){throw 'Current state is not the native game manager'}
$nativeRoot=BE32 $game 0x3b0
$native=Read-Memory $nativeRoot 0x480
if((BE32 $native 0) -ne 0x2726f8){throw 'Current native game is not Trace Route'}
$worldAddress=BE32 $native 0x440
$world=Read-Memory $worldAddress 0x7ae0
$traces=@(for($index=0;$index -lt 10;$index++){
    $traceAddress=BE32 $world (0x7ab4+4*$index)
    if(-not $traceAddress){continue}
    if($PrimaryOnly -and $index -ne 0){continue}
    $trace=Read-Memory $traceAddress 0xd20
    $vtable=BE32 $trace 0
    # Both original classes use the common 0x9C298/0x9C5B4 trace base.
    # The second class can enter halfway through a race; it is not a retry.
    if($vtable -notin @(0x2729b8,0x2728c8) -or (BE32 $trace 0x434) -ne $worldAddress){throw 'Native trace identity or world changed during observation'}
    [ordered]@{slot=$index;address=('0x{0:X8}' -f $traceAddress);vtable=('0x{0:X8}' -f $vtable);read_elapsed_seconds=[Math]::Round($readClock.Elapsed.TotalSeconds,3);course=Float $trace 0x424;lateral=Float $trace 0x428;field42c=Float $trace 0x42c;field4a8=Float $trace 0x4a8;field4ac=Float $trace 0x4ac;field4b0=Float $trace 0x4b0;field4c4=Float $trace 0x4c4;field4dc=BE32 $trace 0x4dc;state4e0=BE32 $trace 0x4e0;inventory_words_cd8_d10=@(for($type=0;$type -lt 15;$type++){BE32 $trace (0xcd8+4*$type)})}
})
# Reject a mixed snapshot if a retry/result replaced the game/world meanwhile.
$afterGame=Read-Memory $gameAddress 0x400
$afterRoot=Read-Memory $nativeRoot 0x480
if((BE32 $afterGame 0x3b0) -ne $nativeRoot -or (BE32 $afterRoot 0x440) -ne $worldAddress){throw 'Native world was replaced during observation; retry with a new evidence name'}
$record=[ordered]@{kind='read-only current native Trace Route observation';session_stamp=$session.stamp;pid=$session.pid;profile=$session.profile;executable_sha256=$session.executable_sha256;game_manager=('0x{0:X8}' -f $gameAddress);native_root=('0x{0:X8}' -f $nativeRoot);world=('0x{0:X8}' -f $worldAddress);world_field71f0=$world[0x71f0];field71f8=BE32 $world 0x71f8;field71fc=BE32 $world 0x71fc;field7200=BE32 $world 0x7200;traces=$traces;read_elapsed_seconds=[Math]::Round($readClock.Elapsed.TotalSeconds,3);snapshot_is_atomic=$false;guest_memory_writes=$false;input_generated=$false;field_semantics='course/lateral inferred from native simulation and motion; remaining offsets retain raw names'}
$record | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $folder 'report.json') -Encoding utf8
$record | ConvertTo-Json -Depth 8 -Compress
