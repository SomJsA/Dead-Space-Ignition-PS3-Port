param(
    [string]$Root = "C:\HLEIG-src-bdd784a",
    [int]$TimeoutSeconds = 15
)

$ErrorActionPreference = "Stop"
$exe = Join-Path $Root "port\ds-ignition\build\DSIgnitionRecomp.exe"
$elf = Join-Path $Root "game\work\NPUB30269\EBOOT.ELF"
$vfs = Join-Path $Root "game\work\NPUB30269"
$hdd0 = Join-Path $Root "game\work"
$hdd1 = Join-Path $Root "game\work\hdd1"
$flash = "C:\HLEIG-flash"
$artifacts = Join-Path $Root "artifacts\vm"
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$stdout = Join-Path $artifacts "guest-smoke-$stamp.stdout.log"
$stderr = Join-Path $artifacts "guest-smoke-$stamp.stderr.log"
$gameLink = Join-Path $hdd0 "game\NPUB30269"

foreach ($path in @($exe, $elf, $flash)) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Missing guest input: $path"
    }
}
New-Item -ItemType Directory -Force -Path $hdd1, $artifacts, (Split-Path $gameLink) | Out-Null
if (-not (Test-Path -LiteralPath $gameLink)) {
    New-Item -ItemType Junction -Path $gameLink -Target (Join-Path $vfs "PS3_GAME") | Out-Null
}

$env:PS3_TITLE = "Dead Space Ignition (NPUB30269)"
$env:PS3_VFS_ROOT = $vfs
$env:PS3_HDD0_ROOT = $hdd0
$env:PS3_HDD1_ROOT = $hdd1
$env:PS3_DEV_FLASH = $flash
$env:PS3_VERBOSE = "0"

$process = Start-Process -FilePath $exe `
    -ArgumentList $elf `
    -WorkingDirectory (Split-Path -Parent $exe) `
    -RedirectStandardOutput $stdout `
    -RedirectStandardError $stderr `
    -PassThru

$exited = $process.WaitForExit($TimeoutSeconds * 1000)
if (-not $exited) {
    $process.Kill()
    $process.WaitForExit()
}

Write-Host "Exited early: $exited"
if ($exited) { Write-Host "Exit code: $($process.ExitCode)" }
Write-Host "stdout: $stdout"
Write-Host "stderr: $stderr"
Write-Host ""
Get-Content $stderr -Tail 120 -ErrorAction SilentlyContinue

