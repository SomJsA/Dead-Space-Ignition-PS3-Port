param([Parameter(Mandatory)][string]$SessionFile,[ValidateRange(20,180)][int]$TimeoutSeconds=120)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$session=Get-Content -LiteralPath $SessionFile -Raw|ConvertFrom-Json
if($session.kind -ne 'optimized-native-user-play' -or $session.profile -notlike 'player-trace-*' -or -not $session.pad){throw 'Automatic boot is restricted to a new isolated Trace Route test session'}
$root=Split-Path -Parent $PSScriptRoot
if($session.stamp -notmatch '^\d{8}-\d{6}-\d{3}$' -or
    [IO.Path]::GetFullPath($session.pad) -ne (Join-Path $root ('artifacts/play-startup-pad-'+$session.stamp+'.txt'))){throw 'Unexpected startup PAD path'}
$game=Get-Process -Id $session.pid -ErrorAction Stop
if($game.ProcessName -ne 'DSIgnitionPlay' -or (Get-FileHash -LiteralPath $session.executable).Hash.ToLowerInvariant() -cne $session.executable_sha256){throw 'Unverified owning play executable'}
function Guard {
 if($game.HasExited -or $game.Path -ne $session.executable){throw 'Owning play process exited or changed'}
 $current=Get-Content -LiteralPath $SessionFile -Raw|ConvertFrom-Json
 if($current.pid -ne $session.pid -or $current.stamp -ne $session.stamp){throw 'Play session ownership changed'}
}
function WaitAdmission {
 $wait=[Diagnostics.Stopwatch]::StartNew()
 while((Get-Item -LiteralPath $session.pad).Length){Guard;if($wait.Elapsed.TotalSeconds -gt 15){throw 'Own game did not admit startup input'};Start-Sleep -Milliseconds 20}
}
function Press([string]$mask){
 Guard;WaitAdmission;Write-NativePadReport $session.pad "$mask 4 128 128 128 128";WaitAdmission
 Start-Sleep -Milliseconds 550
 Write-NativePadReport $session.pad '0 1 128 128 128 128';WaitAdmission
}
$readers=@{};$watch=[Diagnostics.Stopwatch]::StartNew();$seenComic=$false;$lastStart=-10;$lastCross=-10;$observed=''
try {
 while($watch.Elapsed.TotalSeconds -lt $TimeoutSeconds){
  Guard
  foreach($file in @($session.stdout,$session.stderr)){
   if(-not(Test-Path -LiteralPath $file)){continue}
   if(-not $readers.ContainsKey($file)){$stream=[IO.FileStream]::new($file,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite);$readers[$file]=[IO.StreamReader]::new($stream,[Text.Encoding]::UTF8,$true)}
   $observed+=$readers[$file].ReadToEnd()
  }
  if($observed -match 'hack_[A-Za-z0-9_]+\.(hack|crack|tur)'){
   $session|Add-Member stage 'Gameplay asset observed; physical input handed back' -Force
   $session|Add-Member observed_gameplay_asset $Matches[0] -Force
   $session|Add-Member boot_elapsed_seconds ([Math]::Round($watch.Elapsed.TotalSeconds,2)) -Force
   Write-ProbeSessionJson $SessionFile $session
   [ordered]@{asset=$session.observed_gameplay_asset;elapsed=$session.boot_elapsed_seconds;host_input_injected=$false}|ConvertTo-Json -Compress
   return
  }
  $seenComic=$seenComic -or ($observed -match 'comic[0-9]+[a-z]?_[0-9]+[a-z]?\.bik')
  if($observed.Length -gt 8192){$observed=$observed.Substring($observed.Length-8192)}
  if($seenComic -and $watch.Elapsed.TotalSeconds-$lastCross -gt 2){Press '0x4000';$lastCross=$watch.Elapsed.TotalSeconds}
  elseif(-not $seenComic -and $watch.Elapsed.TotalSeconds -gt 2 -and $watch.Elapsed.TotalSeconds-$lastStart -gt 3){Press '0x0008';$lastStart=$watch.Elapsed.TotalSeconds}
  elseif($watch.Elapsed.TotalSeconds -gt 5 -and $watch.Elapsed.TotalSeconds-$lastCross -gt 2){Press '0x4000';$lastCross=$watch.Elapsed.TotalSeconds}
  Start-Sleep -Milliseconds 200
 }
 throw 'Automatic test-scene boot timed out; continue manually in the game'
}finally{
 foreach($reader in $readers.Values){$reader.Dispose()}
 if(-not $game.HasExited){Write-NativePadReport $session.pad '0 1 128 128 128 128'}
}
