param(
    [string]$Eboot = "game\work\NPUB30269\EBOOT.ELF",
    [string]$PadFile = "",
    [string]$Hdd0Root = "",
    [string]$GameDataRoot = "",
    [ValidateSet(1, 2, 4)]
    [int]$Speed = 1,
    [ValidateRange(0, 240)]
    [int]$MaxFps = 30,
    [string]$SpeedFile = "",
    [switch]$PersistentDisplay,
    [string]$Executable='',
    [string]$Hdd1Root='',
    [string]$ProcessFile='',
    [string]$NativeStdoutFile='',
    [string]$NativeStderrFile=''
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root "port\ds-ignition\build\DSIgnitionRecomp.exe"
if($Executable){$exe=[IO.Path]::GetFullPath($Executable)}
$elf = (Resolve-Path -LiteralPath (Join-Path $root $Eboot)).Path
$vfs = Join-Path $root "game\work\NPUB30269"
$hdd1 = Join-Path $root "game\work\hdd1"
if($Hdd1Root){$hdd1=[IO.Path]::GetFullPath($Hdd1Root)}
$rpcs3 = "D:\DS2HLE\host\rpcs3-latest"

foreach ($path in @($exe, $elf, (Join-Path $rpcs3 "dev_flash"))) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Missing runtime input: $path"
    }
}
New-Item -ItemType Directory -Force -Path $hdd1 | Out-Null

$env:PS3_TITLE = "Dead Space Ignition (NPUB30269)"
$env:PS3_VFS_ROOT = $vfs
if (-not $Hdd0Root) { $Hdd0Root = Join-Path $rpcs3 "dev_hdd0" }
$env:PS3_HDD0_ROOT = [IO.Path]::GetFullPath($Hdd0Root)
if (-not $GameDataRoot) { $GameDataRoot = Join-Path $root "gamedata" }
$env:PS3_GAMEDATA_ROOT = [IO.Path]::GetFullPath($GameDataRoot)
& (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'initialize-native-profile.py') $env:PS3_GAMEDATA_ROOT
if($LASTEXITCODE){throw 'Could not initialize the native profile'}
$env:PS3_HDD1_ROOT = $hdd1
$env:PS3_DEV_FLASH = Join-Path $rpcs3 "dev_flash"
$env:PS3_VERBOSE = "0"
$env:SPU_INTERP_UNLIFTED = "1"
$env:VP_NOFIXPROJ = "1"
if (-not $SpeedFile) { $SpeedFile = Join-Path $root "artifacts\speed.txt" }
$SpeedFile = [IO.Path]::GetFullPath($SpeedFile)
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $SpeedFile) | Out-Null
Set-Content -LiteralPath $SpeedFile -Value $Speed -Encoding ascii
$env:PS3_SPEED = "$Speed"
$env:D3D12_MAX_FPS = "$MaxFps"
$env:PS3_SPEED_FILE = $SpeedFile
if ($PersistentDisplay) { $env:D3D12_PERSIST_DISPLAY = "1" }
$env:MOVIE_DIRECT_DRAW = "1"
$env:MOVIE_OVERLAY_FP = "2001"
Remove-Item Env:MOVIE_ALLOW_AFTER -ErrorAction SilentlyContinue
Remove-Item Env:PAD_FILE -ErrorAction SilentlyContinue
if ($PadFile) {
    $env:PAD_FILE = (Resolve-Path -LiteralPath $PadFile).Path
}

Write-Warning "Dead Space Ignition bring-up: movie color and frontend menu are working; gameplay is still under verification."
if($ProcessFile){
    # Only the hidden diagnostic launcher opts into a directly owned process.
    # Keep the normal interactive launcher behavior unchanged.
    $artifactPrefix=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
    if([IO.Path]::GetFileName($exe) -ne 'DSIgnitionProbe.exe' -or $env:D3D12_WINDOW_HIDDEN -ne '1' -or $env:PAD_NO_HOST -ne '1' -or $env:PAD_NO_KEYBOARD -ne '1'){throw 'Owned-process protocol requires an isolated hidden Probe'}
    $destinations=@($ProcessFile,$NativeStdoutFile,$NativeStderrFile)
    foreach($destination in $destinations){
        if(-not $destination -or -not [IO.Path]::GetFullPath($destination).StartsWith($artifactPrefix,[StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $destination)){throw 'New owned-process evidence must belong to workspace artifacts'}
    }
    . (Join-Path $PSScriptRoot 'native-pad-io.ps1')
    $native=$null;$outputStream=$null;$errorStream=$null
    try {
        $outputStream=[IO.FileStream]::new($NativeStdoutFile,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::ReadWrite,1,[IO.FileOptions]::Asynchronous)
        $errorStream=[IO.FileStream]::new($NativeStderrFile,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::ReadWrite,1,[IO.FileOptions]::Asynchronous)
        $startInfo=[Diagnostics.ProcessStartInfo]::new()
        $startInfo.FileName=$exe;$startInfo.WorkingDirectory=$root
        $startInfo.UseShellExecute=$false;$startInfo.CreateNoWindow=$true
        $startInfo.RedirectStandardOutput=$true;$startInfo.RedirectStandardError=$true
        # Windows PowerShell 5.1/.NET Framework does not expose the .NET
        # Core-only ArgumentList collection.  Fall back to the single quoted
        # ELF argument so the owned hidden-Probe path works on both hosts.
        $argumentListProperty=$startInfo.GetType().GetProperty('ArgumentList')
        if($argumentListProperty){
            $startInfo.ArgumentList.Add($elf)
        }else{
            $startInfo.Arguments='"'+($elf -replace '"','\\"')+'"'
        }
        $native=[Diagnostics.Process]::Start($startInfo)
        $copyOut=$native.StandardOutput.BaseStream.CopyToAsync($outputStream)
        $copyErr=$native.StandardError.BaseStream.CopyToAsync($errorStream)
        Write-ProbeSessionJson $ProcessFile ([ordered]@{pid=$native.Id;launcher=$PID;executable=$exe;executable_sha256=(Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant();started_utc=$native.StartTime.ToUniversalTime().ToString('o');stdout=$NativeStdoutFile;stderr=$NativeStderrFile})
        $native.WaitForExit()
        $copyOut.GetAwaiter().GetResult();$copyErr.GetAwaiter().GetResult()
        $global:LASTEXITCODE=$native.ExitCode
    }finally {
        if($native -and -not $native.HasExited){Stop-Process -Id $native.Id -Force;$null=$native.WaitForExit(5000)}
        if($outputStream){$outputStream.Dispose()};if($errorStream){$errorStream.Dispose()}
    }
}else{& $exe $elf}

