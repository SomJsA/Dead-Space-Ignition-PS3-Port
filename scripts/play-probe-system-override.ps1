# Bounded first-System-Override input trial, only in an isolated hidden Probe.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$NamePrefix,
    [ValidateRange(20,300)][int]$TimeoutSeconds=120,
    [ValidateSet('Mixed','CyclerCorruptorWaves','PairedButtons')][string]$Strategy='Mixed',
    [ValidateRange(0,5)][int]$SpawnCycles=0,
    [switch]$ResumePaused,
    [switch]$KeepAlive
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
$sessionFile=Join-Path $root 'artifacts/probe-current.json'
$info=Get-Content -LiteralPath $sessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $info.pid -ErrorAction SilentlyContinue
if($info.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $info.executable -or $info.profile -notmatch '^so-[A-Za-z0-9_-]+$'){throw 'An isolated SO Probe/profile is required'}
if((Get-Content -LiteralPath $info.speed -Raw).Trim() -ne '1'){throw 'Autoplay requires 1x guest logic'}
$levels=@(foreach($file in @($info.stdout,$info.stderr)){
    $last=Select-String -LiteralPath $file -Pattern "\[fs\] open .*hack_[A-Za-z0-9_]+\.(hack|crack|tur)" | Select-Object -Last 1
    if($last){$last.Line}
})
if(-not $levels.Count -or @($levels | Where-Object {$_ -notmatch 'hack_1_2\.tur'}).Count){throw 'Only the first System Override level is supported'}
$report=Join-Path $root "artifacts/$NamePrefix-report.json"
$watchOut=Join-Path $root "artifacts/$NamePrefix-saves.jsonl"
$watchErr=Join-Path $root "artifacts/$NamePrefix-saves.stderr.log"
foreach($path in @($report,$watchOut,$watchErr)){if(Test-Path -LiteralPath $path){throw 'Existing autoplay evidence is preserved'}}
$python=Join-Path $root '.venv/Scripts/python.exe'
$profileFile=Join-Path $root "artifacts/profiles/$($info.profile)/dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA/PROFILE.DAT"
$before=(Get-FileHash -LiteralPath $profileFile -Algorithm SHA256).Hash.ToLowerInvariant()
$watchArgs=@('-u',('"'+(Join-Path $PSScriptRoot 'watch-native-saves.py')+'"'),'--profile',$info.profile,'--session-stamp',$info.stamp,'--session-file',('"'+$sessionFile+'"'),'--pid',[string]$owned.Id,'--seconds',[string]($TimeoutSeconds+30))
$watcher=Start-Process -FilePath $python -ArgumentList $watchArgs -WindowStyle Hidden -PassThru -RedirectStandardOutput $watchOut -RedirectStandardError $watchErr
$readers=@(foreach($file in @($info.stdout,$info.stderr)){
    $stream=[IO.FileStream]::new($file,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
    $null=$stream.Seek(0,[IO.SeekOrigin]::End)
    [IO.StreamReader]::new($stream,[Text.Encoding]::UTF8,$true)
})
$state=[ordered]@{kind='bounded internal-input first System Override trial';strategy=$Strategy;initial_spawn_cycles=$SpawnCycles;session=$info;watcher=$watcher.Id;profile_before_sha256=$before;native_win_observed=$false;outcome='running';inputs=@();captures=@();native_saves=@()}
Write-ProbeSessionJson $report $state
$clock=[Diagnostics.Stopwatch]::StartNew();$tail=''
try{
    if($ResumePaused){& (Join-Path $PSScriptRoot 'send-probe-input.ps1') -Mask 0x4000 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null}
    $buttons=@('0x4000','0x8000','0x4000','0x1000','0x4000','0x2000')
    if($Strategy -eq 'CyclerCorruptorWaves'){$buttons=@(@('0x2000')*8)+@(@('0x4000')*8)}
    # A separate trial of simultaneous ordinary Cross+Circle edges. This is
    # not proof of a winning strategy or of either unit's translated name.
    if($Strategy -eq 'PairedButtons'){$buttons=@('0x6000')}
    for($n=0;$n -lt $SpawnCycles;++$n){& (Join-Path $PSScriptRoot 'send-probe-input.ps1') -Mask 0x0800 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null}
    $index=0
    while($clock.Elapsed.TotalSeconds -lt $TimeoutSeconds){
        if($owned.HasExited){$state.outcome='Probe exited';break}
        $current=Get-Content -LiteralPath $sessionFile -Raw | ConvertFrom-Json
        if($current.pid -ne $owned.Id -or $current.stamp -ne $info.stamp){throw 'Probe session changed'}
        foreach($reader in $readers){$tail+=$reader.ReadToEnd()}
        if($tail -match '(?i)(Begin play: Comic1_3\.bik|resource[/\\]+movies[/\\]+comic1_3\.bik)'){
            $state.native_win_observed=$true;$state.outcome='Game advanced to Comic1_3 after internal input';break
        }
        if($tail.Length -gt 8192){$tail=$tail.Substring($tail.Length-8192)}
        $mask=$buttons[$index%$buttons.Count]
        $hold=if($Strategy -eq 'PairedButtons'){120}elseif($Strategy -eq 'CyclerCorruptorWaves'){200}else{550}
        & (Join-Path $PSScriptRoot 'send-probe-input.ps1') -Mask $mask -Reports 4 -HoldMilliseconds $hold -Release | Out-Null
        $state.inputs+=([ordered]@{seconds=[Math]::Round($clock.Elapsed.TotalSeconds,3);mask=$mask})
        ++$index
        if($index%24 -eq 0){
            $capture=& (Join-Path $PSScriptRoot 'capture-local-probe.ps1') -Name ($NamePrefix+'-input-'+$index) | ConvertFrom-Json
            $state.captures+=@($capture);Write-ProbeSessionJson $report $state
        }
        if($Strategy -eq 'CyclerCorruptorWaves'){
            if($index%16 -eq 0){Start-Sleep -Seconds 6}
            if($index%32 -eq 0){& (Join-Path $PSScriptRoot 'send-probe-input.ps1') -Mask 0x0800 -Reports 4 -HoldMilliseconds 550 -Release | Out-Null}
            Start-Sleep -Milliseconds 50
        }else{Start-Sleep -Milliseconds 250}
    }
    if($state.outcome -eq 'running'){$state.outcome='Input trial reached deadline; no native win verified'}
    if(-not $owned.HasExited){
        $capture=& (Join-Path $PSScriptRoot 'capture-local-probe.ps1') -Name ($NamePrefix+'-final') | ConvertFrom-Json
        $state.captures+=@($capture)
    }
    if($state.native_win_observed){Start-Sleep -Seconds 5}
}finally{
    foreach($reader in $readers){$reader.Dispose()}
    if(-not $KeepAlive -and -not $owned.HasExited){
        Stop-Process -Id $owned.Id -Force
        $info.stage='Bounded SO input trial complete; own probe stopped'
        Write-ProbeSessionJson $sessionFile $info
        Write-ProbeSessionJson (Join-Path $root "artifacts/probe-session-$($info.stamp).json") $info
    }
    if(-not $KeepAlive){$null=$watcher.WaitForExit(5000)}
    if(Test-Path -LiteralPath $watchOut){$state.native_saves=@(Get-Content -LiteralPath $watchOut | ForEach-Object {try{$_ | ConvertFrom-Json}catch{}} | Where-Object {$_.event -eq 'saved'})}
    $state['elapsed_seconds']=[Math]::Round($clock.Elapsed.TotalSeconds,3)
    $state['profile_after_sha256']=(Get-FileHash -LiteralPath $profileFile -Algorithm SHA256).Hash.ToLowerInvariant()
    Write-ProbeSessionJson $report $state
}
[ordered]@{report=$report;outcome=$state.outcome;native_win=$state.native_win_observed;inputs=$state.inputs.Count;native_checkpoints=$state.native_saves.Count} | ConvertTo-Json -Compress
