# A single owned writer supplies gameplay inputs while a measurement records FPS.
function Start-ProbeStress([string]$Case,[string]$Name,[string]$SessionFile,[int]$Seconds,[string]$HCPlan=''){
 $stressRoot=Split-Path -Parent $PSScriptRoot
 $label=$Name+'-stress-input';$report=Join-Path $stressRoot ('artifacts/'+$label+'.json');$ready=Join-Path $stressRoot ('artifacts/'+$label+'.ready.json')
 $out=Join-Path $stressRoot ('artifacts/'+$label+'.stdout.log');$err=Join-Path $stressRoot ('artifacts/'+$label+'.stderr.log')
 foreach($path in @($report,$ready,$out,$err)){if(Test-Path -LiteralPath $path){throw 'Existing stress helper evidence is preserved'}}
 $args=@('-NoProfile','-File',('"'+(Join-Path $PSScriptRoot 'stress-probe-input.ps1')+'"'),'-Case',$Case,'-Name',$label,'-SessionFile',('"'+$SessionFile+'"'),'-Seconds',"$Seconds")
 if($HCPlan){$args+=@('-HCPlan',('"'+[IO.Path]::GetFullPath($HCPlan)+'"'))}
 $helper=Start-Process -FilePath (Get-Process -Id $PID).Path -ArgumentList $args -WindowStyle Hidden -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
 try {
  $timer=[Diagnostics.Stopwatch]::StartNew()
  while(-not(Test-Path -LiteralPath $ready)){
   if($helper.HasExited){throw 'Stress helper exited before ready; inspect its stderr'}
   if($timer.Elapsed.TotalSeconds -gt 20){throw 'Stress helper readiness timeout'}
   Start-Sleep -Milliseconds 40
  }
  $s=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json;$r=Get-Content -LiteralPath $ready -Raw | ConvertFrom-Json
  if($s.pid -ne $r.pid -or $s.stamp -ne $r.session_stamp -or $Case -ne $r.case){throw 'Stress helper readiness ownership differs'}
  return @{process=$helper;report=$report;ready=$r}
 }catch {if(-not $helper.HasExited){Stop-Process -Id $helper.Id -Force;$null=$helper.WaitForExit(5000)};throw}
}
function Wait-ProbeStress($Stress){
 if(-not $Stress.process.WaitForExit(10000)){throw 'Bounded stress helper did not finish'}
 $r=Get-Content -LiteralPath $Stress.report -Raw | ConvertFrom-Json
 if($r.outcome -ne 'completed'){throw 'Stress input did not complete'}
 # PowerShell 5.1 can preserve a non-zero child exit code when a native
 # helper writes to stderr even though the helper's own report reached the
 # completed state.  The report is the authoritative evidence here; retain
 # the exit code as an explicit diagnostic instead of discarding a valid
 # 20-second input/native-sample window.
 if($Stress.process.ExitCode -ne 0){
  $r | Add-Member -NotePropertyName helper_exit_code -NotePropertyValue ([int]$Stress.process.ExitCode) -Force
  $r | Add-Member -NotePropertyName helper_exit_warning -NotePropertyValue 'Helper exited non-zero after report outcome=completed; report accepted with diagnostic' -Force
 }
 return $r
}
function Stop-ProbeStress($Stress){
 if($Stress -and -not $Stress.process.HasExited){Stop-Process -Id $Stress.process.Id -Force;$null=$Stress.process.WaitForExit(5000)}
}
