param(
    [string]$Destination = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if ((git -C $root status --porcelain).Count -ne 0) {
    throw "Working tree is dirty. Commit first so the VM receives a reproducible tree."
}

$commit = (git -C $root rev-parse --short HEAD).Trim()
if (-not $Destination) {
    $Destination = "C:\HLEIG-src-$commit"
}
$archive = Join-Path $root "artifacts\hleig-src-$commit.zip"
$vmScript = Join-Path $PSScriptRoot "vm.ps1"

git -C $root archive --format=zip -o $archive HEAD
& $vmScript -Action CopyIn -Local $archive -Remote "C:/HLEIG-src.zip"
if ($LASTEXITCODE -ne 0) {
    throw "Failed to copy source archive into VM"
}

$remoteCommand = "cmd.exe /c if not exist `"$Destination`" mkdir `"$Destination`" && tar -xf C:\HLEIG-src.zip -C `"$Destination`""
& $vmScript -Action SSH -Command $remoteCommand
if ($LASTEXITCODE -ne 0) {
    throw "Failed to extract source archive inside VM"
}

Write-Host "Source copied to VM: $Destination"

