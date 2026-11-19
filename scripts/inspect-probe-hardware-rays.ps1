# Original native Laser points: vector allocator at+B0, begin/end at+B4/+B8.
# Captures only an owned hidden Probe. No physics reimplementation or writes.
param(
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
 [Parameter(Mandatory=$true)][ValidateRange(0,19)][int]$X,
 [Parameter(Mandatory=$true)][ValidateRange(0,19)][int]$Y,
 [string]$SessionFile=''
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root artifacts/probe-current.json}
$s=Get-Content -LiteralPath $SessionFile -Raw|ConvertFrom-Json
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing native ray evidence preserved'}
$null=New-Item -ItemType Directory -Path $folder
$sequence=0
function BE32([byte[]]$b,[int]$o){[uint32](([uint64]$b[$o] -shl 24) -bor ([uint64]$b[$o+1] -shl 16) -bor ([uint64]$b[$o+2] -shl 8) -bor $b[$o+3])}
function Float([byte[]]$b,[int]$o){[BitConverter]::ToSingle([byte[]]@($b[$o+3],$b[$o+2],$b[$o+1],$b[$o]),0)}
function Read([uint32]$Address,[int]$Bytes){
 $script:sequence++;$out=Join-Path $folder ('read-{0:D2}-{1:X8}.bin' -f $script:sequence,$Address)
 & (Join-Path $PSScriptRoot read-probe-memory.ps1) -SessionFile $SessionFile -Address ('{0:X8}' -f $Address) -Bytes $Bytes -Output $out | Out-Null
 return ,([IO.File]::ReadAllBytes($out))
}
$g=Read 0x2c8700 8;$m=Read (BE32 $g 4) 0x20
if((BE32 $m 0) -ne 0x271848){throw 'Wrong native state manager'}
$game=Read (BE32 $m 8) 0x400
if((BE32 $game 0) -ne 0x271e68){throw 'Wrong native game manager'}
$native=BE32 $game 0x3b0;$board=Read $native 0xe20
if((BE32 $board 0) -ne 0x2721c0 -or $X -ge (BE32 $board 0x40c) -or $Y -ge (BE32 $board 0x410)){throw 'Wrong native HC board/bounds'}
$partAddress=BE32 $board (0x518+4*($X*20+$Y))
if(-not $partAddress){throw 'Requested cell is empty'}
$part=Read $partAddress 0xf0;$kind=BE32 $part 0x54
if($kind -notin @(0,1,7,8,12) -or $part[4] -ne $X -or $part[5] -ne $Y -or (BE32 $part 0x64) -ne $native+0x4f0){throw 'Cell is not a matching native emitter/projector'}
$addresses=if($kind -eq 7){@(foreach($o in @(0x6c,0x70,0x74,0x78)){BE32 $part $o})}else{@($partAddress)}
$rays=@()
foreach($address in $addresses){
 if(-not $address){continue}
 $laser=Read $address 0xf0;$type=BE32 $laser 0x54
 if($type -notin @(0,1,8,12)){throw 'Native projector child is not a laser'}
 $begin=BE32 $laser 0xb4;$end=BE32 $laser 0xb8;$bytes=[int64]$end-$begin
 if($bytes -lt 0 -or $bytes -gt 512 -or ($bytes%8) -ne 0 -or ($bytes -and ($begin -lt 0x10000 -or $end -gt 0x20000000))){throw 'Unbounded native ray point vector'}
 $points=@()
 if($bytes){
  $data=Read $begin ([int]$bytes)
  for($o=0;$o -lt $bytes;$o+=8){
   $px=Float $data $o;$py=Float $data ($o+4)
   if(-not [float]::IsFinite($px) -or -not [float]::IsFinite($py) -or [Math]::Abs($px) -gt 10000 -or [Math]::Abs($py) -gt 10000){throw 'Invalid native ray point'}
   $points+=,@([double]$px,[double]$py)
  }
 }
 $rays+=@{address=('0x{0:X8}' -f $address);type=$type;active=$laser[0x58];color_raw=(BE32 $laser 0xc4);points=$points}
}
$again=Read $native 0xe20
if((BE32 $again 0) -ne 0x2721c0 -or (BE32 $again (0x518+4*($X*20+$Y))) -ne $partAddress){throw 'Native cell changed during non-atomic ray observation'}
$record=[ordered]@{kind='Read-only original native HC ray points';profile=$s.profile;stamp=$s.stamp;x=$X;y=$Y;part_type=$kind;part=('0x{0:X8}' -f $partAddress);rays=$rays;guest_memory_writes=$false;input_generated=$false;snapshot_is_atomic=$false;source_functions=@('0x7CEA4','0x83DC4','0x7DBFC')}
$record|ConvertTo-Json -Depth 8|Set-Content (Join-Path $folder report.json) -Encoding utf8
$record|ConvertTo-Json -Depth 8 -Compress
