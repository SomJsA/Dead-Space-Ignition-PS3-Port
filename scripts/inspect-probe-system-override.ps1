# Read original SO world time and native unit lists. No guest memory writes/input.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
    [string]$SessionFile='',
    [ValidateRange(0,3)][int]$UnitSamples=0,
    [switch]$StaticEntities
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$s=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
if((Get-FileHash -LiteralPath (Join-Path $root 'game/work/NPUB30269/EBOOT.ELF')).Hash.ToLowerInvariant() -ne '9b912b568c105e18b51b22199d4e37a61e9859ef7f903e47fee4c28082c4c140'){throw 'Unsupported original ELF'}
$level=@(foreach($log in @($s.stdout,$s.stderr)){Select-String -LiteralPath $log -Pattern '\[fs\] open .*packetattack[/\\](hack_[A-Za-z0-9_]+\.tur)' | ForEach-Object {$_.Matches[0].Groups[1].Value}}) | Select-Object -Last 1
if(-not $level){throw 'No loaded native SO level was observed'}
$source=Join-Path $s.hdd0 ('game/NPUB30269/USRDIR/packetattack/'+$level)
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing SO observation is preserved'}
$null=New-Item -ItemType Directory -Path $folder
$sequence=0;$clock=[Diagnostics.Stopwatch]::StartNew()
function BE([byte[]]$Data,[int]$At){[uint32](([uint64]$Data[$At] -shl 24) -bor ([uint64]$Data[$At+1] -shl 16) -bor ([uint64]$Data[$At+2] -shl 8) -bor $Data[$At+3])}
function Float([byte[]]$Data,[int]$At){[BitConverter]::ToSingle([byte[]]@($Data[$At+3],$Data[$At+2],$Data[$At+1],$Data[$At]),0)}
function Read([uint32]$Address,[int]$Bytes){
    $script:sequence++
    $out=Join-Path $folder ('read-{0:D2}-{1:X8}.bin' -f $script:sequence,$Address)
    & (Join-Path $PSScriptRoot 'read-probe-memory.ps1') -SessionFile $SessionFile -Address ('{0:X8}' -f $Address) -Bytes $Bytes -Output $out | Out-Null
    return ,([IO.File]::ReadAllBytes($out))
}
$global=Read 0x2c8700 8;$manager=Read (BE $global 4) 0x20
if((BE $manager 0) -ne 0x271848){throw 'Unexpected native state manager'}
$gameAddress=BE $manager 8;$game=Read $gameAddress 0x400
if((BE $game 0) -ne 0x271e68){throw 'Current state is not the native game manager'}
$nativeRoot=BE $game 0x3b0;$native=Read $nativeRoot 0xe00
if((BE $native 0) -ne 0x2725d8){throw 'Current native game is not System Override'}
$worldAddress=BE $native 0x474
$worldReadStarted=[Diagnostics.Stopwatch]::GetTimestamp()
$world=Read $worldAddress 0x220
$worldReadFinished=[Diagnostics.Stopwatch]::GetTimestamp()
if((BE $world 0x128) -ne $nativeRoot+0x3ec){throw 'Native SO world owner differs'}
$time=Float $world 0x124;$limit=Float $world 0x80
if([float]::IsNaN($time) -or [float]::IsInfinity($time) -or $time -lt 0 -or $time -gt 10000 -or $limit -lt 0 -or $limit -gt 10000){throw 'Invalid native SO clock'}
$counts=@(for($index=0;$index -lt 8;$index++){BE $world (0x178+4*$index)})
if(@($counts | Where-Object {$_ -gt 512}).Count){throw 'Native unit count exceeds supported observation bound'}
# Original e61d8/e62a4 uses category pointer[0x158+4*i] and count[0x178+4*i].
# Slot 3 receives a native unit after Cross on hack_1_2. No translated type name
# is inferred from this slot. Optional unit samples are intended for paused or
# short diagnostic reads: combat can remove/reuse a unit between separate reads.
# The default observes the owner-checked clock/counts without dereferencing units.
$units=@()
if($counts[3] -and $UnitSamples){
    $list=Read (BE $world 0x164) (4*[Math]::Min($UnitSamples,$counts[3]))
    $units=@(for($index=0;$index -lt [Math]::Min($UnitSamples,$counts[3]);$index++){
        $address=BE $list (4*$index);$unit=Read $address 0x80
        if((BE $unit 0x40) -ne $worldAddress -or (BE $unit 0) -ne 0x2739c0){throw 'Native slot-3 unit identity or world differs'}
        $x=Float $unit 0x10;$y=Float $unit 0x14
        if([float]::IsNaN($x) -or [float]::IsNaN($y) -or [Math]::Abs($x) -gt 1000 -or [Math]::Abs($y) -gt 1000){throw 'Invalid native unit position'}
        [ordered]@{address=('0x{0:X8}' -f $address);vtable='0x002739C0';position=@($x,$y);dead_raw=$unit[0x44];read_elapsed_seconds=[Math]::Round($clock.Elapsed.TotalSeconds,3)}
    })
}
$entities=@()
if($StaticEntities){
    # Read-only samples of the three static categories. Their names and the
    # meaning of extra raw fields remain unproven; do not infer core health.
    # Use only after the caller has independently proved native pause.
    foreach($category in 0..2){
        if($counts[$category] -gt 32){throw 'Static category exceeds observation bound'}
        if(-not $counts[$category]){continue}
        $list=Read (BE $world (0x158+4*$category)) (4*$counts[$category])
        for($i=0;$i -lt $counts[$category];$i++){
            $address=BE $list (4*$i);$raw=Read $address 0x20
            # Static classes do not share the longer slot-3 unit layout.
            # Beyond this common prefix, reads could include the next heap
            # allocation; keep only vtable/position and uninterpreted words.
            $entities+=([ordered]@{category=$category;address=('0x{0:X8}' -f $address);vtable=('0x{0:X8}' -f (BE $raw 0));position_raw_float=@((Float $raw 0x10),(Float $raw 0x14));prefix_bytes=32;prefix_words=@(for($at=0;$at -lt 0x20;$at+=4){'0x{0:X8}' -f (BE $raw $at)})})
        }
    }
    $cellCount=BE $world 0x10
    if($cellCount -lt 1 -or $cellCount -gt 4096){throw 'Native map byte-count candidate exceeds supported bound'}
    $null=Read (BE $world 0x12c) $cellCount
    $frozen=Read $worldAddress 0x220
    if((Float $frozen 0x124) -ne $time -or (@(for($i=0;$i -lt 8;$i++){BE $frozen (0x178+4*$i)}) -join ',') -ne ($counts -join ',')){throw 'World advanced during static observation; pause proof is required'}
}
$afterGame=Read $gameAddress 0x400;$afterRoot=Read $nativeRoot 0xe00
if((BE $afterGame 0x3b0) -ne $nativeRoot -or (BE $afterRoot 0x474) -ne $worldAddress){throw 'Native SO world changed during observation'}
$record=[ordered]@{kind='read-only current native System Override observation';session_stamp=$s.stamp;pid=$s.pid;profile=$s.profile;executable_sha256=$s.executable_sha256;native_root=('0x{0:X8}' -f $nativeRoot);world=('0x{0:X8}' -f $worldAddress);level=$level;source_sha256=(Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant();root_phase478=BE $native 0x478;world_state130=BE $world 0x130;world_time124=$time;world_time_limit80=$limit;world_clock_sample_started_ticks=$worldReadStarted;world_clock_sample_finished_ticks=$worldReadFinished;clock_frequency=[Diagnostics.Stopwatch]::Frequency;unit_category_counts=$counts;total_units_raw1b8=BE $world 0x1b8;unit_samples_requested=$UnitSamples;slot3_units=$units;read_elapsed_seconds=[Math]::Round($clock.Elapsed.TotalSeconds,3);snapshot_is_atomic=$false;guest_memory_writes=$false;input_generated=$false}
$record['static_entities_requested']=$StaticEntities.IsPresent
$record['static_entities']=$entities
$record | ConvertTo-Json -Depth 7 | Set-Content -LiteralPath (Join-Path $folder 'report.json') -Encoding utf8
$record | ConvertTo-Json -Depth 7 -Compress
