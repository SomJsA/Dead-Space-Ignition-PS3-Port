# Bounded gameplay stress through the owned Probe PAD_FILE, never host input.
param(
 [Parameter(Mandatory=$true)][ValidateSet('TraceRoute','SystemOverride','HardwareCrack')][string]$Case,
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
 [Parameter(Mandatory=$true)][string]$SessionFile,
 [ValidateRange(5,60)][int]$Seconds=24,
 [string]$HCPlan=''
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
$s=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$prefix=@{TraceRoute='tr-';SystemOverride='so-';HardwareCrack='hc-'}[$Case]
$owned=Get-Process -Id $s.pid -ErrorAction SilentlyContinue
if($s.kind -ne 'hidden-native-probe' -or -not $s.profile.StartsWith($prefix) -or $s.visible -ne $false -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $s.executable){throw 'An owned hidden Probe of the expected type is required'}
$report=Join-Path $root ('artifacts/'+$Name+'.json');$ready=Join-Path $root ('artifacts/'+$Name+'.ready.json')
if((Test-Path -LiteralPath $report) -or (Test-Path -LiteralPath $ready)){throw 'Existing stress input evidence is preserved'}
$state=[ordered]@{kind='bounded internal gameplay stress input';case=$Case;session_stamp=$s.stamp;pid=$s.pid;profile=$s.profile;seconds=$Seconds;inputs=@();native_samples=@();outcome='starting';guest_memory_writes=$false;host_input=$false}
$readIndex=0;$clock=[Diagnostics.Stopwatch]::new()
function Guard {
 if($owned.HasExited){throw 'Owned Probe exited during stress input'}
 if(Get-Process DSIgnitionPlay,DSIgnitionRecomp -ErrorAction SilentlyContinue){throw 'Player game appeared; stop own stress input'}
 $current=Get-Content (Join-Path $root 'artifacts/probe-current.json') -Raw | ConvertFrom-Json
 if($current.pid -ne $s.pid -or $current.stamp -ne $s.stamp){throw 'Probe ownership changed'}
 if((Get-Content -LiteralPath $s.speed -Raw).Trim() -ne '1'){throw 'Stress input requires 1x guest logic'}
}
function BE([byte[]]$Data,[int]$At){[uint32](([uint64]$Data[$At] -shl 24) -bor ([uint64]$Data[$At+1] -shl 16) -bor ([uint64]$Data[$At+2] -shl 8) -bor $Data[$At+3])}
function Float([byte[]]$Data,[int]$At){[BitConverter]::ToSingle([byte[]]@($Data[$At+3],$Data[$At+2],$Data[$At+1],$Data[$At]),0)}
function Read([uint32]$Address,[int]$Count){
 Guard;$script:readIndex++
 $out=Join-Path $root ('artifacts/{0}-read-{1:D3}.bin' -f $Name,$script:readIndex)
 & (Join-Path $PSScriptRoot 'read-probe-memory.ps1') -SessionFile $SessionFile -Address ('{0:X8}' -f $Address) -Bytes $Count -Output $out | Out-Null
 return ,([IO.File]::ReadAllBytes($out))
}
function Press([string]$Mask,[int]$Reports=4,[int]$LeftX=128){
 Guard
 & (Join-Path $PSScriptRoot 'send-probe-input.ps1') -SessionFile $SessionFile -Mask $Mask -Reports $Reports -LeftX $LeftX -HoldMilliseconds 40 -Release | Out-Null
 $state.inputs+=@{elapsed_seconds=[Math]::Round($clock.Elapsed.TotalSeconds,3);mask=$Mask;reports=$Reports;left_x=$LeftX}
}
function Mirror-Angle {
 $p=Read $script:mirror 0x70
 if((BE $p 0x54) -ne 2 -or (BE $p 0x64) -ne $script:hcRoot+0x4f0){throw 'Selected native reflector identity changed'}
 $degrees=(Float $p 0x30)*180/[Math]::PI
 $normalized=(($degrees%180)+180)%180
 $state.native_samples+=@{elapsed_seconds=[Math]::Round($clock.Elapsed.TotalSeconds,3);mirror_degrees=$normalized}
 return $normalized
}
try {
 Guard
 if($Case -eq 'TraceRoute'){
  $initial=& (Join-Path $PSScriptRoot 'inspect-probe-trace-route.ps1') -Name ($Name+'-initial') -SessionFile $SessionFile -PrimaryOnly | ConvertFrom-Json
  if($initial.traces[0].state4e0 -ne 0){throw 'Native trace is not in the running phase'}
 }elseif($Case -eq 'SystemOverride'){
  $initial=& (Join-Path $PSScriptRoot 'inspect-probe-system-override.ps1') -Name ($Name+'-initial') -SessionFile $SessionFile | ConvertFrom-Json
  if($initial.root_phase478 -ne 6 -or $initial.world_state130 -ne 1){throw 'Native SO world is not active'}
  $world=[Convert]::ToUInt32($initial.world.Substring(2),16);$soRoot=[Convert]::ToUInt32($initial.native_root.Substring(2),16)
  $state.native_samples+=@{elapsed_seconds=0;counts=$initial.unit_category_counts;total=$initial.total_units_raw1b8;world_time=$initial.world_time124}
 }else {
  if(-not $HCPlan){throw 'Reflector stress requires a checked native placement plan'}
  $initial=& (Join-Path $PSScriptRoot 'inspect-probe-hardware-crack.ps1') -Name ($Name+'-initial') -SessionFile $SessionFile -PlacementPlan $HCPlan | ConvertFrom-Json
  $part=@($initial.planned_reflectors | Where-Object {$_.x -eq $initial.cursor[0] -and $_.y -eq $initial.cursor[1]})
  if($part.Count -ne 1){throw 'HC cursor must select one of the planned native reflectors'}
  $script:mirror=[Convert]::ToUInt32($part[0].address.Substring(2),16);$script:hcRoot=[Convert]::ToUInt32($initial.native_root.Substring(2),16)
  $initialAngle=Mirror-Angle;$state['mirror_address']=$part[0].address;$state['initial_angle']=$initialAngle
 }
 $state['initial']=$initial;$clock.Start();$state.outcome='running'
 Write-ProbeSessionJson $ready @{pid=$s.pid;session_stamp=$s.stamp;case=$Case;started_ticks=[Diagnostics.Stopwatch]::GetTimestamp();clock_frequency=[Diagnostics.Stopwatch]::Frequency}
 $index=0;$nextNative=0.0
 while($clock.Elapsed.TotalSeconds -lt $Seconds){
  if($Case -eq 'TraceRoute'){
   $axis=if($index%2){255}else{0};$mask=if($index -in @(0,4)){'0x2000'}elseif($index -in @(1,5)){'0x8000'}else{'0'}
   Press $mask 12 $axis
  }elseif($Case -eq 'SystemOverride'){
   $mask=@('0x4000','0x2000','0x8000','0x1000')[$index%4];Press $mask
   if($clock.Elapsed.TotalSeconds -ge $nextNative){
    $w=Read $world 0x220
    if((BE $w 0x128) -ne $soRoot+0x3ec -or (BE $w 0x130) -ne 1){throw 'Native SO world advanced; preserve saves and reject full stress window'}
    $counts=@(for($i=0;$i -lt 8;$i++){BE $w (0x178+4*$i)})
    $state.native_samples+=@{elapsed_seconds=[Math]::Round($clock.Elapsed.TotalSeconds,3);counts=$counts;total=BE $w 0x1b8;world_time=Float $w 0x124}
    $nextNative=$clock.Elapsed.TotalSeconds+1
   }
  }else {
   Press '0x4000';$null=Mirror-Angle
  }
  $index++
 }
 if($Case -eq 'HardwareCrack'){
  for($turn=0;$turn -lt 4;$turn++){
   # Native rotation interpolates to its target. Let it finish before deciding
   # whether another Cross is needed, otherwise cleanup toggles it back early.
   Start-Sleep -Milliseconds 700
   $angle=Mirror-Angle
   if([Math]::Abs($angle-$initialAngle) -lt .02){break}
   Press '0x4000'
  }
  $state['final_angle']=Mirror-Angle
  if([Math]::Abs($state.final_angle-$initialAngle) -ge .02){throw 'Native reflector did not return to its initial orientation'}
 }
 $state.outcome='completed'
}catch {$state.outcome=$_.Exception.Message;throw}
finally {
 $state['elapsed_seconds']=$clock.Elapsed.TotalSeconds
 Write-ProbeSessionJson $report $state
}
[ordered]@{report=$report;outcome=$state.outcome;inputs=$state.inputs.Count;native_samples=$state.native_samples.Count} | ConvertTo-Json -Compress
if($state.outcome -eq 'completed'){exit 0}
exit 1
