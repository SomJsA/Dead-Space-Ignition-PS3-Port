#requires -Version 7.4
# Observe ordinary PAD actions against a fresh private SO world. Net unit
# counts and raw scalar changes are evidence, not a claim of input semantics.
param(
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
 [string]$SessionFile='',
 [string[]]$Masks=@('0x4000','0x2000','0x0800','0x1000','0x8000','0x0400'),
 [switch]$PairedPausedUnits,
 [ValidateRange(1,600)][int]$Reports=4,
 [ValidateRange(120,10000)][int]$HoldMilliseconds=120,
 [switch]$AxisSweep,
 [switch]$StaticEntities,
 [switch]$StopAfter
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
if((Get-FileHash -LiteralPath (Join-Path $root 'game/work/NPUB30269/EBOOT.ELF')).Hash.ToLowerInvariant() -ne '9b912b568c105e18b51b22199d4e37a61e9859ef7f903e47fee4c28082c4c140'){throw 'Unsupported native ELF'}
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$s=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $s.pid -ErrorAction SilentlyContinue
if($s.kind -ne 'hidden-native-probe' -or $s.profile -notmatch '^so-controls-' -or $s.visible -ne $false -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $s.executable){throw 'Only an owned hidden SO controls-test profile may be used'}
if($Masks.Count -lt 1 -or $Masks.Count -gt 16 -or @($Masks | Where-Object {$_ -notin @('0x4000','0x2000','0x8000','0x1000','0x0400','0x0800','0x0100','0x0200','0x0010','0x0020','0x0040','0x0080')}).Count){throw 'Use one to sixteen explicit gameplay button masks'}
if(($AxisSweep -or $StaticEntities) -and -not $PairedPausedUnits){throw 'Axes/static entity inspection requires paired native pause checks'}
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing control evidence is preserved'}
$null=New-Item -ItemType Directory -Path $folder
$profileFile=Join-Path $root ('artifacts/profiles/'+$s.profile+'/dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA/PROFILE.DAT')
$state=[ordered]@{kind='Native SO PAD control observation';session=$s;actions=@();outcome='starting';guest_memory_writes=$false;host_input=$false;native_win_verified=$false;paired_paused_units=$PairedPausedUnits.IsPresent;profile_before_sha256=(Get-FileHash -LiteralPath $profileFile).Hash.ToLowerInvariant();snapshot_is_atomic=$false}
$state['script_sha256']=[ordered]@{}
foreach($file in @($PSCommandPath,(Join-Path $PSScriptRoot 'inspect-probe-system-override.ps1'),(Join-Path $PSScriptRoot 'send-probe-input.ps1'))){$state.script_sha256[[IO.Path]::GetFileName($file)]=(Get-FileHash -LiteralPath $file).Hash.ToLowerInvariant()}
$sequence=0;$watcher=$null
function Guard {
 if($owned.HasExited){throw 'Owned control Probe exited'}
 if(Get-Process DSIgnitionPlay,DSIgnitionRecomp -ErrorAction SilentlyContinue){throw 'Player game appeared; stop this private test'}
 $current=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
 if($current.pid -ne $s.pid -or $current.stamp -ne $s.stamp){throw 'Probe ownership changed'}
 if((Get-Content -LiteralPath $s.speed -Raw).Trim() -ne '1'){throw 'Control test requires 1x gameplay'}
}
function BE([byte[]]$Data,[int]$At){[uint32](([uint64]$Data[$At] -shl 24) -bor ([uint64]$Data[$At+1] -shl 16) -bor ([uint64]$Data[$At+2] -shl 8) -bor $Data[$At+3])}
function Float([byte[]]$Data,[int]$At){[BitConverter]::ToSingle([byte[]]@($Data[$At+3],$Data[$At+2],$Data[$At+1],$Data[$At]),0)}
function Read([uint32]$Address,[int]$Count){
 Guard;$script:sequence++
 $out=Join-Path $folder ('read-{0:D3}-{1:X8}.bin' -f $script:sequence,$Address)
 & (Join-Path $PSScriptRoot 'read-probe-memory.ps1') -SessionFile $SessionFile -Address ('{0:X8}' -f $Address) -Bytes $Count -Output $out | Out-Null
 return ,([IO.File]::ReadAllBytes($out))
}
function Observe {
 $gm=Read $script:gameAddress 0x400
 if((BE $gm 0) -ne 0x271e68 -or (BE $gm 0x3b0) -ne $script:nativeRoot){throw 'Native game manager changed; input stopped'}
 $r=Read $script:nativeRoot 0xe00
 if((BE $r 0) -ne 0x2725d8 -or (BE $r 0x474) -ne $script:world){throw 'Native SO root/world changed; input stopped'}
 $w=Read $script:world 0x220
 if((BE $w 0x128) -ne $script:nativeRoot+0x3ec -or (BE $r 0x478) -ne 6 -or (BE $w 0x130) -ne 1){throw 'Native SO world is no longer running; input stopped'}
 $time=Float $w 0x124
 if([float]::IsNaN($time) -or $time -lt 0 -or $time -gt 1000){throw 'Invalid native clock'}
 $counts=@(for($i=0;$i -lt 8;$i++){BE $w (0x178+4*$i)})
 if(@($counts | Where-Object {$_ -gt 512}).Count){throw 'Native count bound exceeded'}
 $units=@()
 if($PairedPausedUnits){
  foreach($category in 3..7){
   $count=[Math]::Min(8,$counts[$category])
   if(-not $count){continue}
   $list=Read (BE $w (0x158+4*$category)) (4*$count)
   for($i=0;$i -lt $count;$i++){
    $address=BE $list (4*$i);$unit=Read $address 0x80
    $vt=BE $unit 0;$owner=BE $unit 0x40;$x=Float $unit 0x10;$y=Float $unit 0x14
    if($owner -ne $script:world -or $vt -lt 0x270000 -or $vt -gt 0x280000 -or -not [float]::IsFinite($x) -or -not [float]::IsFinite($y) -or [Math]::Abs($x) -gt 1000 -or [Math]::Abs($y) -gt 1000){throw 'Paused unit identity or position failed validation'}
    $units+=([ordered]@{category=$category;address=('0x{0:X8}' -f $address);vtable=('0x{0:X8}' -f $vt);position=@($x,$y);dead_raw=$unit[0x44]})
   }
  }
  $check=Read $script:world 0x220
  if((Float $check 0x124) -ne $time -or (@(for($i=0;$i -lt 8;$i++){BE $check (0x178+4*$i)}) -join ',') -ne ($counts -join ',')){throw 'World advanced during a paused unit observation'}
 }
 return @{root_bytes=$r;world_bytes=$w;clock=$time;counts=$counts;total=BE $w 0x1b8;units=$units}
}
function Press([string]$Mask){Guard;& (Join-Path $PSScriptRoot 'send-probe-input.ps1') -SessionFile $SessionFile -Mask $Mask -Reports 4 -HoldMilliseconds 120 -Release | Out-Null}
function Summary($Observation){
 $r=$Observation.root_bytes
 [ordered]@{clock=$Observation.clock;counts=$Observation.counts;units=$Observation.units;root4dc_raw=BE $r 0x4dc;root4f4_float=Float $r 0x4f4;root510_float=Float $r 0x510;root520_raw=$r[0x520];root650_words=@(for($i=0x650;$i -lt 0x6e4;$i+=4){'0x{0:X8}' -f (BE $r $i)});root6e4_words=@(for($i=0x6e4;$i -lt 0x778;$i+=4){'0x{0:X8}' -f (BE $r $i)})}
}
function Changes([byte[]]$Before,[byte[]]$After,[int]$Start,[int]$End){
 @(for($at=$Start;$at -lt $End;$at+=4){
  $a=BE $Before $at;$b=BE $After $at
  if($a -ne $b){
   $fa=Float $Before $at;$fb=Float $After $at
   [ordered]@{offset=('0x{0:X}' -f $at);before=('0x{0:X8}' -f $a);after=('0x{0:X8}' -f $b);before_float_view=$(if([float]::IsFinite($fa)){$fa}else{$null});after_float_view=$(if([float]::IsFinite($fb)){$fb}else{$null})}
  }
 })
}
try {
 Guard
 $global=Read 0x2c8700 8;$manager=Read (BE $global 4) 0x20
 if((BE $manager 0) -ne 0x271848){throw 'Unexpected state manager'}
 $script:gameAddress=BE $manager 8;$game=Read $script:gameAddress 0x400
 if((BE $game 0) -ne 0x271e68){throw 'No native game manager'}
 $script:nativeRoot=BE $game 0x3b0;$r=Read $script:nativeRoot 0xe00
 if((BE $r 0) -ne 0x2725d8){throw 'Native game is not SO'}
 $script:world=BE $r 0x474
 $state['game_manager']='0x{0:X8}' -f $script:gameAddress;$state['native_root']='0x{0:X8}' -f $script:nativeRoot;$state['world']='0x{0:X8}' -f $script:world
 $watcher=Start-Process -FilePath (Join-Path $root '.venv/Scripts/python.exe') -ArgumentList @('-u','scripts/watch-native-saves.py','--profile',$s.profile,'--session-stamp',$s.stamp,'--session-file',('"'+$SessionFile+'"'),'--pid',"$($s.pid)",'--seconds','180') -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $folder 'saves.jsonl') -RedirectStandardError (Join-Path $folder 'saves.stderr.log')
 $watcher.PriorityClass='BelowNormal';$state.outcome='running'
 if($PairedPausedUnits){
  Press '0x0008';$a=Observe;Start-Sleep -Milliseconds 300;$b=Observe
  if($a.clock -ne $b.clock -or ($a.counts -join ',') -ne ($b.counts -join ',')){throw 'Initial paired native pause validation failed'}
  $state['initial_paused_a']=Summary $a;$state['initial_paused_b']=Summary $b
 }
 if($StaticEntities){
  $state['static_observation']=& (Join-Path $PSScriptRoot 'inspect-probe-system-override.ps1') -Name ($Name+'-static') -SessionFile $SessionFile -StaticEntities | ConvertFrom-Json
 }
 $controls=@(foreach($mask in $Masks){@{mask=$mask;axes=@(128,128,128,128)}})
 if($AxisSweep){
  $controls=@(foreach($axis in 0..3){foreach($value in @(0,255)){$axes=@(128,128,128,128);$axes[$axis]=$value;@{mask='0';axes=$axes}}})
 }
 foreach($control in $controls){
  $mask=$control.mask;$axes=$control.axes
  $before=Observe
  if($PairedPausedUnits){Press '0x4000'}
  & (Join-Path $PSScriptRoot 'send-probe-input.ps1') -SessionFile $SessionFile -Mask $mask -LeftX $axes[0] -LeftY $axes[1] -RightX $axes[2] -RightY $axes[3] -Reports $Reports -HoldMilliseconds $HoldMilliseconds -Release | Out-Null
  Start-Sleep -Milliseconds 100
  if($PairedPausedUnits){Press '0x0008'}
  $after=Observe
  $delta=@(for($i=0;$i -lt 8;$i++){[int]$after.counts[$i]-[int]$before.counts[$i]})
  $state.actions+=([ordered]@{mask=$mask;axes=$axes;reports=$Reports;hold_milliseconds=$HoldMilliseconds;before_clock=$before.clock;after_clock=$after.clock;counts_before=$before.counts;counts_after=$after.counts;net_category_delta=$delta;before=(Summary $before);after=(Summary $after);world_raw_changes=(Changes $before.world_bytes $after.world_bytes 0x90 0x124);root_raw_changes=(Changes $before.root_bytes $after.root_bytes 0x3ec 0xe00)})
  Write-ProbeSessionJson (Join-Path $folder 'report.json') $state
 }
 $state.outcome='All requested ordinary PAD controls observed; no button semantics or win inferred automatically'
}catch {
 $state.outcome=$_.Exception.Message
 throw
}finally {
 if($StopAfter){
  $owned.Refresh()
  if(-not $owned.HasExited -and $owned.Path -eq $s.executable){Stop-Process -Id $owned.Id -Force;$null=$owned.WaitForExit(5000)}
  $s.stage='Bounded SO control observation ended; own Probe stopped'
  Write-ProbeSessionJson $SessionFile $s;Write-ProbeSessionJson (Join-Path $root ('artifacts/probe-session-'+$s.stamp+'.json')) $s
 }
 if($watcher -and $StopAfter -and -not $watcher.WaitForExit(5000)){throw 'Owned save watcher did not exit'}
 $state['profile_after_sha256']=(Get-FileHash -LiteralPath $profileFile).Hash.ToLowerInvariant()
 $state['memory_reads']=$sequence
 $state['limitations']=@('Reads are non-atomic; net category changes include enemy actions and unit destruction, not only the requested input.','Raw float views are reinterpretations, not established field names.','Only input to this private Probe was generated; original source saves and player windows are untouched.')
 Write-ProbeSessionJson (Join-Path $folder 'report.json') $state
}
[ordered]@{report=(Join-Path $folder 'report.json');actions=$state.actions.Count;outcome=$state.outcome;profile_changed=($state.profile_before_sha256 -ne $state.profile_after_sha256)} | ConvertTo-Json -Compress
