param([Parameter(Mandatory)][string]$SettingsFile,[switch]$PrepareOnly)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$root=Split-Path -Parent $PSScriptRoot
$settingsPath=[IO.Path]::GetFullPath($SettingsFile)
if(-not(Test-Path -LiteralPath $settingsPath)){throw "Settings file missing: $settingsPath"}
$config=[ordered]@{}
foreach($line in Get-Content -LiteralPath $settingsPath -Encoding utf8){
    if($line -match '^([A-Za-z][A-Za-z0-9]*)=(.*)$'){$config[$Matches[1]]=$Matches[2]}
}
if($config.RenderScale -notin @('1','2','3') -or $config.MaxFps -notin @('30','60') -or
   $config.WindowMode -notin @('windowed','borderless','exclusive') -or
   $config.InputMode -notin @('auto','keyboard','gamepad') -or
   $config.Profile -notin @('trace','personal','lighting','hostage') -or
   $config.MouseStick -notin @('0','1') -or $config.MouseSensitivity -notmatch '^\d+$' -or
   [int]$config.MouseSensitivity -notin 1..200){throw 'Invalid preview launcher settings'}
$exe=Join-Path $root 'port/ds-ignition/spu-image2-33348-36498-36e58-20261108-quiet-preview/DSIgnitionProbe.exe'
if(-not(Test-Path -LiteralPath $exe)){throw "Combined preview executable missing: $exe"}
if(-not $PrepareOnly -and @(Get-Process DSIgnitionPlay,DSIgnitionProbe,DSIgnitionRecomp -ErrorAction SilentlyContinue).Count){throw '游戏已在运行，请先退出游戏再启动预览。'}
$sourceByProfile=@{
    'trace' = 'artifacts/save-checkpoints/hc-fourth-replay-20261102-autosave-20261102-145302-037854.zip'
    personal = 'artifacts/save-checkpoints/manual-prebranch-20261103-202612-autosave-20261103-202717-381136.zip'
    lighting = 'artifacts/save-checkpoints/first-win-verified-third-win-user-20261101-231547-022993.zip'
    hostage = 'artifacts/save-checkpoints/chinese-subtitles-on-first-win-user-20261101-204508-335599.zip'
}
$source=$sourceByProfile[$config.Profile]
$profile="launcher-preview-v3-$($config.Profile)"
$profileRoot=Join-Path $root "artifacts/profiles/$profile"
$dataRoot=Join-Path $root "artifacts/$profile"
if(-not(Test-Path -LiteralPath $profileRoot)){
    $checkpoint=Join-Path $root $source
    if(-not(Test-Path -LiteralPath $checkpoint)){throw "Save checkpoint missing: $checkpoint"}
    & (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $root 'scripts/save-checkpoint.py') restore --profile $profile --checkpoint $checkpoint | Out-Host
    if($LASTEXITCODE){throw 'Could not restore the selected preview save'}
}
if(-not(Test-Path -LiteralPath $dataRoot)){
    Copy-Item -LiteralPath $profileRoot -Destination $dataRoot -Recurse
}
$snapshot=Join-Path $root "artifacts/launcher-session-settings/preview-$([DateTime]::Now.ToString('yyyyMMdd-HHmmss-fff')).ini"
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $snapshot)|Out-Null
Copy-Item -LiteralPath $settingsPath -Destination $snapshot
$env:PAD_INPUT_MODE=$config.InputMode
$env:PAD_BINDINGS_FILE=$snapshot
$env:PAD_NO_HOST='0';$env:PAD_NO_KEYBOARD='0'
$width=1280*[int]$config.RenderScale;$height=720*[int]$config.RenderScale
$previewScript=Join-Path $PSScriptRoot 'start-interactive-combined-preview-20261108.ps1'
if($PrepareOnly){
    [ordered]@{kind='combined preview launcher prepared';executable=$exe;profile=$profile;render_scale=[int]$config.RenderScale;window_mode=$config.WindowMode;window_width=$width;window_height=$height;input_mode=$config.InputMode;source_checkpoint=$source}|ConvertTo-Json -Compress
    exit 0
}
& $previewScript -Profile $profile -MaxFps ([int]$config.MaxFps) -WindowMode $config.WindowMode -WindowWidth $width -WindowHeight $height
