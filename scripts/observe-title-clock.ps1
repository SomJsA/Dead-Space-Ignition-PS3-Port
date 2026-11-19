param([Parameter(Mandatory)][string]$SessionFile,[Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $output)){throw 'Fresh title observation directory must belong to artifacts'}
$session=Get-Content -LiteralPath $SessionFile -Raw|ConvertFrom-Json
if((Get-Content -LiteralPath $session.speed -Raw).Trim() -ne '1'){throw 'Title observation requires 1x gameplay speed'}
if(-not $session.flags.RSX_FRAME_LINEAGE_PATH -or -not $session.flags.RSX_FRAME_LINEAGE_RUN_ID){throw 'Title observation requires the same owned lineage run'}
$null=New-Item -ItemType Directory -Path $output
& (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'select-title-clock-live.py') --trace $session.flags.RSX_FRAME_LINEAGE_PATH --pid $session.pid --run-id $session.flags.RSX_FRAME_LINEAGE_RUN_ID --out (Join-Path $output 'selection.json') *> (Join-Path $output 'selection.log')
if($LASTEXITCODE){throw 'Live title observation selection failed'}
$selection=Get-Content (Join-Path $output 'selection.json') -Raw|ConvertFrom-Json
function Read-Native([uint64]$Address,[int]$Bytes,[string]$Name){
    if($Address -lt 0x10000 -or $Address+$Bytes -gt 0x20000000){throw 'Observed pointer is outside native main memory'}
    $file=Join-Path $output ($Name+'.bin')
    & (Join-Path $PSScriptRoot 'read-probe-memory.ps1') -SessionFile $SessionFile -Address ('{0:X8}' -f $Address) -Bytes $Bytes -Output $file *> (Join-Path $output ($Name+'-read.log'))
    if(-not(Test-Path -LiteralPath ($file+'.json'))){throw 'Owned native memory read did not produce evidence'}
    return ,([IO.File]::ReadAllBytes($file))
}
function U32([byte[]]$Data,[int]$Offset){
    return [uint32](([uint64]$Data[$Offset] -shl 24) -bor ([uint64]$Data[$Offset+1] -shl 16) -bor ([uint64]$Data[$Offset+2] -shl 8) -bor [uint64]$Data[$Offset+3])
}
$objects=@();$index=0
foreach($candidate in $selection.candidates){
    $name='object-'+$index
    $bytes=Read-Native $candidate.pointer 0x90 $name
    $vptr=U32 $bytes 0
    $entry=[ordered]@{pointer=$candidate.pointer;selection_source=$candidate.source;event_seq=$candidate.event.seq;vptr=$vptr;methods=@();flags_64=$bytes[0x64];flags_65=$bytes[0x65]}
    if($vptr -ge 0x10000 -and [uint64]$vptr+0x60 -le 0x20000000){
        $table=Read-Native $vptr 0x60 ($name+'-vtable')
        foreach($slot in @(0x10,0x14,0x44)){
            $descriptor=U32 $table $slot
            if($descriptor -ge 0x10000 -and [uint64]$descriptor+8 -le 0x20000000){
                $opd=Read-Native $descriptor 8 ($name+'-opd-'+$slot)
                $entry.methods+=@{slot=$slot;descriptor=$descriptor;code=(U32 $opd 0);toc=(U32 $opd 4)}
            }
        }
    }
    $objects+=$entry;$index++
}
$config=$null
if($null -ne $selection.config_pointer){
    $bytes=Read-Native $selection.config_pointer 0xE4 'config'
    $config=@{pointer=$selection.config_pointer;one_shot_e0=$bytes[0xE0]}
}
$deltaConsumers=$null
$consumerPlan=Join-Path (Split-Path -Parent $output) 'consumer-plan.json'
if(Test-Path -LiteralPath $consumerPlan){
    $plan=Get-Content -LiteralPath $consumerPlan -Raw|ConvertFrom-Json
    if($plan.kind -ne 'original-PPC-bound read-only title delta consumer plan' -or $plan.guest_writes -or
       (Get-FileHash (Join-Path $root 'game/work/NPUB30269/EBOOT.ELF')).Hash.ToLowerInvariant() -ne $plan.original_eboot_sha256){throw 'Delta consumer plan is not bound to the original ELF'}
    $memory=@{};$bindings=@()
    foreach($binding in $plan.bindings){
        if($binding.name -notmatch '^[a-z-]+$' -or $binding.bytes -lt 4 -or $binding.bytes -gt 128){throw 'Invalid bounded consumer read'}
        $slot=Read-Native $binding.toc_slot 4 ('delta-'+$binding.name+'-toc')
        if((U32 $slot 0) -ne $binding.address){throw 'Live consumer TOC binding differs from original PPC plan'}
        $memory[$binding.name]=Read-Native $binding.address $binding.bytes ('delta-'+$binding.name)
        $bindings+=@{name=$binding.name;toc_slot=$binding.toc_slot;address=$binding.address;bytes=$binding.bytes}
    }
    $constant=Read-Native $plan.constant_slot 4 'delta-millisecond-constant'
    if((U32 $constant 0) -ne $plan.constant_bits){throw 'Live time unit conversion constant differs'}
    $clockPointer=U32 $memory['clock-global'] 0
    $clock=Read-Native $clockPointer 16 'delta-clock-object'
    $settings=$memory['step-config'];$time=$memory['time-state']
    $deltaConsumers=@{plan_sha256=(Get-FileHash $consumerPlan).Hash.ToLowerInvariant();bindings=$bindings;
        clock_object_pointer=$clockPointer;clock_object_matches_selected=($clockPointer -in @($objects|ForEach-Object pointer));
        clock_object_vptr=(U32 $clock 0);delta_ms=(U32 $clock 8);previous_ms=(U32 $clock 12);
        step_count=(U32 $settings 0);config_flag4=$settings[4];step_frequency=(U32 $settings 8);scale_bits=(U32 $settings 12);max_steps=(U32 $settings 16);
        last_count18=(U32 $time 24);real_seconds_bits=(U32 $time 48);remainder_bits=(U32 $time 52);
        guest_writes=$false;atomic_snapshot=$false}
}
[ordered]@{kind='serialized read-only live title object observation outside timed window';session_stamp=$session.stamp;pid=$session.pid;
    executable_sha256=$session.executable_sha256;run_id=$session.flags.RSX_FRAME_LINEAGE_RUN_ID;objects=$objects;config=$config;delta_consumers=$deltaConsumers;
    guest_writes=$false;input_generated=$false;performance_validated=$false;unique_game_frames_proven=$false;
    limitations=@('Separate reads are not an atomic guest-state snapshot.','Observed pointers and VBlank counters are not simulated update IDs.')}|
    ConvertTo-Json -Depth 12|Set-Content (Join-Path $output 'report.json')
Get-Content (Join-Path $output 'report.json') -Raw
