param(
    [string]$SessionFile='',
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$info=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $info.pid -ErrorAction SilentlyContinue
$exe=Join-Path $root 'port/ds-ignition/build/DSIgnitionProbe.exe'
if($info.executable){$exe=[IO.Path]::GetFullPath($info.executable)}
if([IO.Path]::GetFileName($exe) -ne 'DSIgnitionProbe.exe' -or -not $exe.StartsWith((Join-Path $root 'port/ds-ignition/'),[StringComparison]::OrdinalIgnoreCase)){throw 'Invalid probe executable'}
if($info.kind -ne 'hidden-native-probe' -or -not $owned -or $owned.Path -ne $exe){throw 'Not a live isolated native probe'}
$capture=[IO.Path]::GetFullPath($info.capture)
$trigger=[IO.Path]::GetFullPath($info.capture_trigger)
if(-not $capture.StartsWith((Join-Path $root 'artifacts/probe-capture-'),[StringComparison]::OrdinalIgnoreCase) -or $trigger -ne ($capture+'.trigger')){throw 'Invalid probe capture path'}
$output=Join-Path $root "artifacts/$Name.jpg"
if(Test-Path -LiteralPath $output){throw 'Choose a new capture name; existing evidence is preserved'}
if(Test-Path -LiteralPath $trigger){throw 'Another capture is pending'}
$before=@(Get-ChildItem -LiteralPath $capture -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name)
Write-NativePadReport $trigger '1'
$watch=[Diagnostics.Stopwatch]::StartNew()
do {
    $frame=Get-ChildItem -LiteralPath $capture -Directory -ErrorAction SilentlyContinue | Where-Object {$_.Name -notin $before} | Sort-Object Name | Select-Object -Last 1
    $bmp=if($frame){Join-Path $frame.FullName 'backbuffer.bmp'}else{''}
    if($watch.Elapsed.TotalSeconds -gt 20){throw 'No new final backbuffer; leave probe intact for diagnosis'}
    Start-Sleep -Milliseconds 100
}while((Test-Path -LiteralPath $trigger) -or -not $bmp -or -not(Test-Path -LiteralPath $bmp))
Start-Sleep -Milliseconds 300
$encodeScript='import sys; from PIL import Image; im=Image.open(sys.argv[1]); im.thumbnail((1280,720)); im.convert(chr(82)+chr(71)+chr(66)).save(sys.argv[2],quality=85)'
$encoded=$false;$lastEncodeOutput=$null
for($attempt=1;$attempt -le 5;$attempt++){
    $previousErrorAction=$ErrorActionPreference
    try {
        # Windows PowerShell promotes native stderr to a terminating
        # NativeCommandError under Stop, even with 2>&1.  Capture it while
        # retrying because a just-created BMP can still be locked/incomplete.
        $ErrorActionPreference='Continue'
        $lastEncodeOutput=& (Join-Path $root '.venv/Scripts/python.exe') -c $encodeScript $bmp $output 2>&1
        $encodeExit=$LASTEXITCODE
    } finally {$ErrorActionPreference=$previousErrorAction}
    if($encodeExit -eq 0 -and (Test-Path -LiteralPath $output)){$encoded=$true;break}
    Remove-Item -LiteralPath $output -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds (250*$attempt)
}
if(-not $encoded){throw "Could not encode probe preview after 5 attempts: $lastEncodeOutput"}
[ordered]@{path=$output;bytes=(Get-Item -LiteralPath $output).Length;source=$bmp;kind='native-final-backbuffer';visible=$false;performance_proof=$false} | ConvertTo-Json -Compress
