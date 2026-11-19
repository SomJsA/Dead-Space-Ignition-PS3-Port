param(
    [string]$SessionFile='',
    [string]$Mask='0',
    [ValidateRange(1,600)][int]$Reports=4,
    [ValidateRange(0,255)][int]$LeftX=128,
    [ValidateRange(0,255)][int]$LeftY=128,
    [ValidateRange(0,255)][int]$RightX=128,
    [ValidateRange(0,255)][int]$RightY=128,
    [ValidateRange(0,10000)][int]$HoldMilliseconds=550,
    [switch]$Release
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$info=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
if($info.kind -ne 'hidden-native-probe' -or -not $info.pid -or $info.stage -like '*stopped*'){throw 'Not a live isolated native probe session'}
$owned=Get-Process -Id $info.pid -ErrorAction SilentlyContinue
$exe=Join-Path $root 'port/ds-ignition/build/DSIgnitionProbe.exe'
if($info.executable){$exe=[IO.Path]::GetFullPath($info.executable)}
if([IO.Path]::GetFileName($exe) -ne 'DSIgnitionProbe.exe' -or -not $exe.StartsWith((Join-Path $root 'port/ds-ignition/'),[StringComparison]::OrdinalIgnoreCase)){throw 'Invalid probe executable'}
if(-not $owned -or $owned.Path -ne $exe){throw 'Probe process is missing or has a different executable'}
$pad=[IO.Path]::GetFullPath($info.pad)
if(-not $pad.StartsWith((Join-Path $root 'artifacts/probe-pad-'),[StringComparison]::OrdinalIgnoreCase)){throw 'Refusing a non-probe PAD path'}
if($Mask -notmatch '^(0[xX][0-9a-fA-F]{1,4}|[0-9]{1,5})$'){throw 'Invalid button mask'}
function Wait-Admission {
 $w=[Diagnostics.Stopwatch]::StartNew()
 while((Get-Item -LiteralPath $pad).Length){
  if($w.Elapsed.TotalSeconds -gt 15){throw 'Probe has not admitted its internal PAD report'}
  Start-Sleep -Milliseconds 20
 }
}
Wait-Admission
Write-NativePadReport $pad "$Mask $Reports $LeftX $LeftY $RightX $RightY"
Wait-Admission
Start-Sleep -Milliseconds $HoldMilliseconds
if($Release){Write-NativePadReport $pad '0 1 128 128 128 128';Wait-Admission}
Write-Output "Probe $($info.pid) admitted mask=$Mask; physical inputs untouched"
