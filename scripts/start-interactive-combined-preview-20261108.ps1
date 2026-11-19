param(
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Profile='interactive-combined-preview-33348-36498-36e58-20261108',
    [ValidateRange(0,240)][int]$MaxFps=0,
    [ValidateSet('windowed','borderless','exclusive')][string]$WindowMode='borderless',
    [Alias('OutputWidth')][ValidateRange(320,16384)][int]$WindowWidth=3840,
    [Alias('OutputHeight')][ValidateRange(320,16384)][int]$WindowHeight=2160,
    [switch]$Diagnostics
)
$ErrorActionPreference='Stop'
$env:SPU_DISPATCH_CACHE='1'
$env:SPU_DISPATCH_NEGATIVE_CACHE='1'
$env:SPU_MFC_LOOKUP_CACHE='1'
$env:SPU_INTERP_DECODE_CACHE='1'
$env:SPU_LOOKUP_ADDRESS_FILTER='1'
$env:SPU_FLOAT_RZ='1'
$env:D3D12_IGNITION_SCALE='3'
$env:DSIGN_GEOMETRY_EXTRA='1'
$env:DSIGN_GEOMETRY_LEAF='180'
$exe='port/ds-ignition/spu-image2-33348-36498-36e58-20261108-quiet-preview/DSIgnitionProbe.exe'
& (Join-Path $PSScriptRoot 'start-interactive-ball.ps1') -Executable $exe -Profile $Profile -MaxFps $MaxFps `
    -WindowMode $WindowMode -WindowWidth $WindowWidth -WindowHeight $WindowHeight -Diagnostics:$Diagnostics
