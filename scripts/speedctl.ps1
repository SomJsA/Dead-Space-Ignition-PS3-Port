param(
    [Parameter(Mandatory)]
    [ValidateSet(1, 2, 4)]
    [int]$Speed,
    [switch]$VM,
    [string]$SpeedFile = ""
)

$ErrorActionPreference = "Stop"
if ($VM) {
    if (-not $SpeedFile) { $SpeedFile = "C:\DSIgnition\port\speed.txt" }
    $literal = $SpeedFile.Replace("'", "''")
    $script = '$ProgressPreference = ''SilentlyContinue''; ' + "Set-Content -LiteralPath '$literal' -Value $Speed -Encoding ascii"
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($script))
    & (Join-Path $PSScriptRoot "vm.ps1") -Action SSH -Command "powershell.exe -NoProfile -EncodedCommand $encoded"
    if ($LASTEXITCODE -ne 0) { throw "VM speed command failed: $LASTEXITCODE" }
} else {
    if (-not $SpeedFile) { $SpeedFile = Join-Path (Split-Path -Parent $PSScriptRoot) "artifacts\speed.txt" }
    $SpeedFile = [IO.Path]::GetFullPath($SpeedFile)
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $SpeedFile) | Out-Null
    Set-Content -LiteralPath $SpeedFile -Value $Speed -Encoding ascii
}
Write-Output "Requested guest pacing: ${Speed}x ($SpeedFile)"
