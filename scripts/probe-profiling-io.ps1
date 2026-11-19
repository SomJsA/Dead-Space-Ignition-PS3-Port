# Bounded diagnostic helpers for an already verified, paused private game.
function Start-ProbeProfiling([string]$Name,[string]$SessionFile,[string]$Folder,[int]$Seconds,$HotThreads,[bool]$CpuTimeline,[bool]$StackSamples){
 $profilingRoot=Split-Path -Parent $PSScriptRoot
 $s=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
 $owned=Get-Process -Id $s.pid -ErrorAction SilentlyContinue
 if($s.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $s.executable){throw 'Profiling requires the live owned Probe'}
 $helpers=@();$threads=@($HotThreads);$shell=(Get-Process -Id $PID).Path
 try {
  if($StackSamples){
   $owned.Refresh();$live=@($owned.Threads)
   $nativeFrame=Select-String -LiteralPath $s.stderr -Pattern '^\[FRAME_GAP\].* tid=([0-9]+) window_tid=' | Select-Object -Last 1
   if($nativeFrame){$tid=[int]$nativeFrame.Matches[0].Groups[1].Value;if($tid -notin @($threads.tid) -and $tid -in @($live.Id)){$threads+=@([pscustomobject]@{tid=$tid;role='native-present-thread'})}}
   $oldest=@(foreach($t in $live){try{[pscustomobject]@{tid=$t.Id;created=$t.StartTime}}catch{}}) | Sort-Object created | Select-Object -First 1
   if($oldest -and $oldest.tid -notin @($threads.tid)){$threads+=@([pscustomobject]@{tid=$oldest.tid;role='oldest-process-thread'})}
  }
  $specs=@()
  if($CpuTimeline){$specs+=@(@{label=$Name+'-all-cpu';script='sample-probe-cpu.ps1';cpu=$true})}
  if($StackSamples){foreach($t in $threads){$specs+=@(@{label=$Name+'-thread-'+$t.tid;script='sample-probe-stack.ps1';tid=$t.tid;cpu=$false})}}
  foreach($spec in $specs){
   $label=$spec.label;$args=@('-NoProfile','-File',('"'+(Join-Path $PSScriptRoot $spec.script)+'"'),'-SessionFile',('"'+$SessionFile+'"'),'-Name',$label,'-Seconds',"$Seconds")
   if(-not $spec.cpu){$args+=@('-ThreadId',[string]$spec.tid)}
   $process=Start-Process -FilePath $shell -ArgumentList $args -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $Folder ($label+'.stdout.log')) -RedirectStandardError (Join-Path $Folder ($label+'.stderr.log'))
   $ready=if($spec.cpu){Join-Path $profilingRoot ('artifacts/'+$label+'.ready.json')}else{Join-Path $profilingRoot ('artifacts/'+$label+'-rvas.txt.ready.json')}
   $helpers+=@(@{process=$process;label=$label;ready_file=$ready;report=(Join-Path $profilingRoot ('artifacts/'+$label+'.json'));cpu=$spec.cpu})
  }
  $timer=[Diagnostics.Stopwatch]::StartNew()
  while(@($helpers | Where-Object {-not(Test-Path -LiteralPath $_.ready_file)}).Count){
   if($owned.HasExited -or $timer.Elapsed.TotalSeconds -gt 20){throw 'Profiling readiness timeout or Probe exit'}
   foreach($h in $helpers){if($h.process.HasExited){throw ('Profiling helper exited before ready: '+$h.label)}}
   Start-Sleep -Milliseconds 50
  }
  foreach($h in $helpers){$r=Get-Content -LiteralPath $h.ready_file -Raw | ConvertFrom-Json;if($r.pid -ne $s.pid -or ($h.cpu -and $r.mode -ne 'cpu-only-no-suspend') -or (-not $h.cpu -and $r.mode -ne 'snapshot-stack-unwind')){throw 'Profiling helper identity/mode differs'};$h['ready']=$r}
  return @{helpers=$helpers;threads=$threads;session_stamp=$s.stamp;pid=$s.pid}
 }catch{foreach($h in $helpers){if(-not $h.process.HasExited){Stop-Process -Id $h.process.Id -Force;$null=$h.process.WaitForExit(5000)}};throw}
}
function Wait-ProbeProfiling($Profile){
 $result=[ordered]@{samplers=@()}
 foreach($h in $Profile.helpers){
  if(-not $h.process.WaitForExit(15000) -or $h.process.ExitCode -ne 0){throw ('Bounded profiling helper failed: '+$h.label)}
  $r=Get-Content -LiteralPath $h.report -Raw | ConvertFrom-Json
  if($r.session.pid -ne $Profile.pid -or $r.session.stamp -ne $Profile.session_stamp){throw 'Completed profiling ownership differs'}
  if($h.cpu){$result['cpu_timeline']=$r}else{$result.samplers+=@(@{pid=$h.process.Id;label=$h.label;ready=$h.ready})}
 }
 return $result
}
function Stop-ProbeProfiling($Profile){
 if($Profile){foreach($h in $Profile.helpers){if(-not $h.process.HasExited){Stop-Process -Id $h.process.Id -Force;$null=$h.process.WaitForExit(5000)}}}
}
