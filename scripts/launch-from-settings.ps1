param([Parameter(Mandatory)][string]$SettingsFile,[switch]$PrepareOnly)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
if($PSVersionTable.PSVersion -lt [version]'7.4'){
    $candidates=@((Get-Command pwsh.exe -ErrorAction SilentlyContinue|Select-Object -ExpandProperty Source),
        (Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/native/powershell/pwsh.exe'),
        (Join-Path $env:ProgramFiles 'PowerShell/7/pwsh.exe'))
    $runtime=$candidates|Where-Object {$_ -and (Test-Path -LiteralPath $_)}|Select-Object -First 1
    if(-not $runtime){throw 'PowerShell 7.4+ runtime is required'}
    $args7=@('-NoProfile','-ExecutionPolicy','Bypass','-File',$PSCommandPath,'-SettingsFile',$SettingsFile)
    if($PrepareOnly){$args7+='-PrepareOnly'}
    & $runtime @args7;exit $LASTEXITCODE
}
$root=Split-Path -Parent $PSScriptRoot
if(-not $PrepareOnly -and @(Get-Process DSIgnitionPlay,DSIgnitionProbe,DSIgnitionRecomp -ErrorAction SilentlyContinue).Count){throw '游戏已在运行，请先退出游戏再应用新的设置。'}
$config=[ordered]@{}
foreach($line in Get-Content -LiteralPath $SettingsFile -Encoding utf8){
    if($line -match '^([A-Za-z]+)=(.*)$'){$config[$Matches[1]]=$Matches[2]}
}
if($config.RenderScale -notin @('1','2','3') -or $config.MaxFps -notin @('30','60') -or
    $config.WindowMode -notin @('windowed','borderless','exclusive') -or $config.InputMode -notin @('auto','keyboard','gamepad') -or
    $config.Profile -notin @('trace','personal','lighting','hostage') -or $config.MouseStick -notin @('0','1') -or
    $config.MouseSensitivity -notmatch '^\d+$' -or [int]$config.MouseSensitivity -notin 1..200){throw 'Invalid launcher settings'}
$actions=@('Up','Down','Left','Right','Cross','Circle','Square','Triangle','L1','R1','L2','R2','Start','Select')
# Digits are allowed in action names (L1/R1/L2/R2).
foreach($line in Get-Content -LiteralPath $SettingsFile -Encoding utf8){if($line -match '^([A-Za-z][A-Za-z0-9]*)=(\d+)$'){$config[$Matches[1]]=$Matches[2]}}
$used=@{}
foreach($action in $actions){
    $value=$config[$action]
    if($null -eq $value -or $value -notmatch '^\d+$' -or [int]$value -gt 255 -or [int]$value -in @(117,118)){throw "Invalid binding: $action"}
    if([int]$value){if($used.ContainsKey([int]$value)){throw "Duplicate key: $action"};$used[[int]$value]=$action}
}
$releaseConfig=Get-Content -LiteralPath (Join-Path $root 'launcher/release.json') -Raw|ConvertFrom-Json
if($releaseConfig.release -notmatch '^optimized-play-release-[A-Za-z0-9_-]+$'){throw 'Invalid selected launcher release'}
$selected=Get-Content -LiteralPath (Join-Path $root ('artifacts/'+$releaseConfig.release+'/manifest.json')) -Raw|ConvertFrom-Json
if($selected.executable_sha256 -cne $releaseConfig.executable_sha256){throw 'Selected launcher release identity differs'}
$source=@{trace='hc-fourth-replay-20261102';personal='manual-prebranch-20261103-202612';lighting='hc-lighting-autoplay-f-20261103';hostage='manual-prebranch-20261103-202612'}[$config.Profile]
$profile='player-'+$config.Profile
if($config.Profile -eq 'trace'){$profile+='-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff')}
$snapshotDirectory=Join-Path $root 'artifacts/launcher-session-settings'
New-Item -ItemType Directory -Force -Path $snapshotDirectory|Out-Null
$snapshot=Join-Path $snapshotDirectory ((Get-Date -Format 'yyyyMMdd-HHmmss-fff')+'-'+[guid]::NewGuid().ToString('N').Substring(0,8)+'.ini')
[IO.File]::WriteAllLines($snapshot,@($config.GetEnumerator()|ForEach-Object {$_.Key+'='+$_.Value}),[Text.UTF8Encoding]::new($false))
& (Join-Path $PSScriptRoot 'play-optimized.ps1') -ReleaseName $releaseConfig.release -SourceProfile $source -PlayProfile $profile `
    -RenderScale ([int]$config.RenderScale) -MaxFps ([int]$config.MaxFps) -WindowMode $config.WindowMode -InputMode $config.InputMode `
    -KeyBindingsFile $snapshot -BootToGameplay:($config.Profile -eq 'trace') -PrepareOnly:$PrepareOnly
