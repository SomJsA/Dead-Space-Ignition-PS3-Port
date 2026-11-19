param(
    [int]$TimeoutSeconds = 15
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root "port\ds-ignition\build\DSIgnitionRecomp.exe"
$elf = Join-Path $root "game\work\NPUB30269\EBOOT.ELF"
$vfs = Join-Path $root "game\work\NPUB30269"
$rpcs3 = "D:\DS2HLE\host\rpcs3-latest"
$artifacts = Join-Path $root "artifacts"
$misses = Join-Path $root "port\ds-ignition\spu\misses"
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$stdout = Join-Path $artifacts "ds-ignition-run-$stamp.stdout.log"
$stderr = Join-Path $artifacts "ds-ignition-run-$stamp.stderr.log"

foreach ($path in @($exe, $elf)) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Missing smoke-test input: $path"
    }
}
if (-not (Test-Path -LiteralPath $vfs)) {
    throw "Missing VFS root: $vfs"
}
New-Item -ItemType Directory -Force -Path (Join-Path $vfs "..\hdd1"), $misses | Out-Null

$env:PS3_TITLE = "Dead Space Ignition (NPUB30269)"
$env:PS3_VFS_ROOT = $vfs
$env:PS3_HDD0_ROOT = Join-Path $rpcs3 "dev_hdd0"
$env:PS3_HDD1_ROOT = Join-Path $vfs "..\hdd1"
$env:PS3_DEV_FLASH = Join-Path $rpcs3 "dev_flash"
$env:PS3_VERBOSE = "0"
$env:SPU_DUMP_MISS = $misses
$process = Start-Process -FilePath $exe `
    -ArgumentList @($elf, $vfs) `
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
if ($exited) {
    Write-Host "Exit code: $($process.ExitCode)"
}
Write-Host "stdout: $stdout"
Write-Host "stderr: $stderr"
Write-Host ""
Write-Host "stderr tail:"
Get-Content $stderr -Tail 120 -ErrorAction SilentlyContinue

