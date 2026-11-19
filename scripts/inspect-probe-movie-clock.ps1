param(
    [string]$SessionFile='',
    [Parameter(Mandatory=$true)][string]$MemoryTrigger,
    [Parameter(Mandatory=$true)][string]$Output,
    [ValidateRange(1,30)][int]$Samples=8,
    [ValidateRange(100,2000)][int]$IntervalMilliseconds=1000
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$session=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $session.pid -ErrorAction SilentlyContinue
if($session.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $session.executable){throw 'Only a live isolated native Probe can be inspected'}
$elf=Join-Path $root 'game/work/NPUB30269/EBOOT.ELF'
if((Get-FileHash -LiteralPath $elf -Algorithm SHA256).Hash.ToLowerInvariant() -ne '9b912b568c105e18b51b22199d4e37a61e9859ef7f903e47fee4c28082c4c140'){throw 'Movie manager addresses belong only to the verified original EBOOT'}
if((Get-FileHash -LiteralPath $session.executable -Algorithm SHA256).Hash.ToLowerInvariant() -ne $session.executable_sha256){throw 'Probe executable changed after session creation'}
$MemoryTrigger=[IO.Path]::GetFullPath($MemoryTrigger)
$Output=[IO.Path]::GetFullPath($Output)
if(-not $MemoryTrigger.StartsWith((Join-Path $root 'artifacts/'),[StringComparison]::OrdinalIgnoreCase)){throw 'Memory trigger must belong to this workspace artifacts directory'}
if(-not $session.flags.DSIGN_MEM_TRIGGER -or [IO.Path]::GetFullPath($session.flags.DSIGN_MEM_TRIGGER) -ne $MemoryTrigger){throw 'Memory trigger must match the value recorded when this owned Probe was launched'}
if(Test-Path -LiteralPath $Output){throw 'Existing clock evidence is preserved'}
function Read-BE32([byte[]]$Data,[int]$At){
    return [uint32](([uint64]$Data[$At] -shl 24) -bor ([uint64]$Data[$At+1] -shl 16) -bor ([uint64]$Data[$At+2] -shl 8) -bor [uint64]$Data[$At+3])
}
function Read-ProbeMemory([uint32]$Address,[uint32]$Bytes){
    if($owned.HasExited){throw 'Owned Probe exited'}
    if(Test-Path -LiteralPath $MemoryTrigger){throw 'Previous memory request remains pending'}
    $destination=$MemoryTrigger+'.bin'
    if(Test-Path -LiteralPath $destination){
        # Only the known, workspace-local response of this read-only protocol.
        Remove-Item -LiteralPath $destination
    }
    Write-NativePadReport $MemoryTrigger ('{0:X8} {1:X}' -f $Address,$Bytes)
    $deadline=[Diagnostics.Stopwatch]::StartNew()
    while($deadline.Elapsed.TotalSeconds -lt 5){
        if((Test-Path -LiteralPath $destination) -and -not(Test-Path -LiteralPath $MemoryTrigger)){
            try {
                $first=[IO.File]::ReadAllBytes($destination)
                if($first.Length -eq $Bytes){
                    Start-Sleep -Milliseconds 20
                    $second=[IO.File]::ReadAllBytes($destination)
                    if([Convert]::ToBase64String($first) -eq [Convert]::ToBase64String($second)){return ,$second}
                }
            }catch [IO.IOException]{}
        }
        if($owned.HasExited){throw 'Owned Probe exited during memory inspection'}
        Start-Sleep -Milliseconds 20
    }
    throw 'Read-only memory request did not complete; check DSIGN_MEM_TRIGGER on the owned Probe'
}
$clock=[Diagnostics.Stopwatch]::StartNew()
$records=[Collections.Generic.List[object]]::new()
for($i=0;$i -lt $Samples;$i++){
    # Static source references: TOC[0x27C408]=0x2C6F10. Playback
    # checks manager+8; manager+0xC owns the Bink handle. No guest writes.
    $manager=Read-ProbeMemory 0x002c6f10 0x100
    $handle=Read-BE32 $manager 12
    if($manager[8] -notin @(0,1)){throw 'Unexpected native movie active flag'}
    $row=[ordered]@{wall_seconds=[Math]::Round($clock.Elapsed.TotalSeconds,4);active=$manager[8];paused_raw=$manager[16];drawn_raw=$manager[17];handle=('0x{0:X8}' -f $handle);speed=(Get-Content -LiteralPath $session.speed -Raw).Trim()}
    if($manager[8] -and $handle){
        if($handle -lt 0x10000 -or [uint64]$handle+0x80 -gt 0x20000000){throw 'Observed movie handle lies outside expected native main-memory range'}
        $header=Read-ProbeMemory $handle 0x80
        $words=@(for($at=0;$at -lt 0x80;$at+=4){Read-BE32 $header $at})
        $row['header_words']=$words
        $row['width']=$words[0];$row['height']=$words[1]
        $row['total_frames']=$words[2];$row['frame_number']=$words[3]
        $row['rate_numerator']=$words[5];$row['rate_denominator']=$words[6]
        # The names above are candidates until compared with the real BIK
        # header and observed 1x/pause/2x samples. No host elapsed-time cue.
    }
    $records.Add($row)
    if($i+1 -lt $Samples){Start-Sleep -Milliseconds $IntervalMilliseconds}
}
$result=[ordered]@{kind='read-only native movie-clock candidate';session=$session;memory_trigger=$MemoryTrigger;manager_address='0x002C6F10';writes_to_guest_memory=$false;input_generated=$false;field_semantics_verified=$false;records=$records.ToArray()}
$result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $Output -Encoding utf8
[ordered]@{output=$Output;samples=$records.Count;first=$records[0];last=$records[-1]} | ConvertTo-Json -Depth 4 -Compress
