param(
    [string]$Root = "C:\DSIgnition",
    [string]$PadFile = "",
    [string]$PadStick = "",
    [string]$PadSweep = "",
    [ValidateSet(1, 2, 4)]
    [int]$Speed = 1,
    [ValidateRange(0, 240)]
    [int]$MaxFps = 60,
    [string]$SpeedFile = "",
    [switch]$Diagnostics,
    [switch]$Profile,
    [switch]$NoAutoPress,
    [switch]$PersistentDisplay
)

$ErrorActionPreference = "Stop"
$port = Join-Path $Root "port"
$game = Join-Path $Root "game\NPUB30269"
$rpcs3 = Join-Path $Root "rpcs3"
$exe = Join-Path $port "DSIgnitionRecomp.exe"
$elf = Join-Path $game "EBOOT.ELF"
$logDir = Join-Path $port "logs"
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$stdout = Join-Path $logDir "port-$stamp.stdout.log"
$stderr = Join-Path $logDir "port-$stamp.stderr.log"
$debugCommand = Join-Path $port "dbg.cmd"

foreach ($path in @($exe, $elf, (Join-Path $rpcs3 "dev_flash"))) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Missing runtime input: $path"
    }
}

New-Item -ItemType Directory -Force -Path $logDir | Out-Null
Get-Process DSIgnitionRecomp -ErrorAction SilentlyContinue | Stop-Process -Force

if (-not $PadFile) {
    $PadFile = Join-Path $port "pad.txt"
}
if (-not (Test-Path -LiteralPath $PadFile)) {
    New-Item -ItemType File -Path $PadFile | Out-Null
}

$env:PS3_TITLE = "Dead Space Ignition (NPUB30269)"
$env:PS3_VFS_ROOT = $game
$env:PS3_HDD0_ROOT = Join-Path $rpcs3 "dev_hdd0"
$env:PS3_HDD1_ROOT = Join-Path $rpcs3 "dev_hdd1"
$env:PS3_DEV_FLASH = Join-Path $rpcs3 "dev_flash"
$env:PS3_VERBOSE = "0"
$env:SPU_INTERP_UNLIFTED = "1"
$env:VP_NOFIXPROJ = "1"
if (-not $SpeedFile) { $SpeedFile = Join-Path $port "speed.txt" }
Set-Content -LiteralPath $SpeedFile -Value $Speed -Encoding ascii
$env:PS3_SPEED = "$Speed"
$env:D3D12_MAX_FPS = "$MaxFps"
$env:PS3_SPEED_FILE = $SpeedFile
if ($PersistentDisplay) { $env:D3D12_PERSIST_DISPLAY = "1" }
$env:MOVIE_DIRECT_DRAW = "1"
$env:MOVIE_OVERLAY_FP = "2001"
$env:PAD_NO_KEYBOARD = "0"
if ($Diagnostics) {
    $env:DSIGN_WATCHDOG = "1"
    $env:DSIGN_DUMP_WAITOBJ = "1"
    $env:PAD_AUTOPRESS = "1"
    $env:D3D12_DBG = "1"
    $env:PS3_WAITBT = "1"
    $env:GCM_FLIPCOUNT = "1"
    $env:FLIP_DBG = "1"
    $env:FP_PSO_DEBUG = "1"
    $env:FP_FINAL_DUMP = "808941"
    $env:WATCHDOG_AT = "130,150"
}
if ($Profile) {
    $env:PAD_AUTOPRESS = "1"
    $env:PERF = "1"
    if (-not $Diagnostics) { $env:D3D12_DBG = "0" }
}
if ($NoAutoPress) {
    Remove-Item Env:PAD_AUTOPRESS -ErrorAction SilentlyContinue
}
if ($PadStick) {
    $env:PAD_STICK = $PadStick
}
if ($PadSweep) {
    $env:PAD_SWEEP = $PadSweep
}
Remove-Item Env:MOVIE_ALLOW_AFTER -ErrorAction SilentlyContinue
Remove-Item Env:PAD_FILE -ErrorAction SilentlyContinue
if ($PadFile -and (Test-Path -LiteralPath $PadFile)) {
    $env:PAD_FILE = (Resolve-Path -LiteralPath $PadFile).Path
}

$process = Start-Process -FilePath $exe `
    -ArgumentList ('"' + $elf + '"') `
    -WorkingDirectory $port `
    -RedirectStandardOutput $stdout `
    -RedirectStandardError $stderr `
    -PassThru

Set-Content -LiteralPath (Join-Path $logDir "current.json") -Encoding ascii -Value (
    '{"pid":' + $process.Id +
    ',"stdout":"' + $stdout.Replace('\', '\\') +
    '","stderr":"' + $stderr.Replace('\', '\\') +
    '","pad_file":"' + $PadFile.Replace('\', '\\') +
    '","debug_command":"' + $debugCommand.Replace('\', '\\') +
    '","speed_file":"' + $SpeedFile.Replace('\', '\\') +
    '","initial_speed":' + $Speed +
    ',"diagnostics":' + $(if ($Diagnostics) { "true" } else { "false" }) +
    ',"profile":' + $(if ($Profile) { "true" } else { "false" }) +
    ',"auto_press":' + $(if ($env:PAD_AUTOPRESS) { "true" } else { "false" }) +
    ',"d3d12_debug_override":"' + $env:D3D12_DBG +
    '","persistent_display":' + $(if ($env:D3D12_PERSIST_DISPLAY -eq "1") { "true" } else { "false" }) + '}'
)
