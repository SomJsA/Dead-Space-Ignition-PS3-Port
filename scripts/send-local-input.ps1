param(
    [string]$Mask='0',
    [ValidateRange(1,600)][int]$Reports=4,
    [ValidateRange(0,255)][int]$LeftX=128,
    [ValidateRange(0,255)][int]$LeftY=128,
    [ValidateRange(0,255)][int]$RightX=128,
    [ValidateRange(0,255)][int]$RightY=128,
    [ValidateRange(0,10000)][int]$HoldMilliseconds=550,
    [ValidateRange(1,60)][int]$TimeoutSeconds=15,
    [switch]$Release
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
$info=Get-Content (Join-Path $root 'artifacts/local-debug-current.json') -Raw|ConvertFrom-Json
if($Mask -notmatch '^(0[xX][0-9a-fA-F]{1,4}|[0-9]{1,5})$'){throw 'Invalid button mask'}
function Wait-Admission {
    $watch=[Diagnostics.Stopwatch]::StartNew()
    while((Get-Item -LiteralPath $info.pad).Length){
        if($watch.Elapsed.TotalSeconds -gt $TimeoutSeconds){throw 'Guest has not admitted PAD_FILE; leave the report intact'}
        Start-Sleep -Milliseconds 20
    }
}
Wait-Admission
Write-NativePadReport $info.pad "$Mask $Reports $LeftX $LeftY $RightX $RightY"
Wait-Admission
Start-Sleep -Milliseconds $HoldMilliseconds
if($Release){
    Write-NativePadReport $info.pad '0 1 128 128 128 128'
    Wait-Admission
}
Write-Output "Guest admitted mask=$Mask sticks=$LeftX,$LeftY,$RightX,$RightY release=$Release"
