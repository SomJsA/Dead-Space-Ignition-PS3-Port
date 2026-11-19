param(
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Profile='interactive-spu-33348-36498-36e58-20261108-v10',
    [ValidateRange(0,240)][int]$MaxFps=0,
    [ValidateSet('windowed','borderless','exclusive')][string]$WindowMode='borderless',
    [Alias('OutputWidth')][ValidateRange(320,16384)][int]$WindowWidth=3840,
    [Alias('OutputHeight')][ValidateRange(320,16384)][int]$WindowHeight=2160,
    [switch]$Diagnostics
)
$ErrorActionPreference='Stop'
$exe='port/ds-ignition/spu-image2-33348-36498-36e58-20261108-v10/DSIgnitionProbe.exe'
& (Join-Path $PSScriptRoot 'start-interactive-ball.ps1') -Executable $exe -Profile $Profile -MaxFps $MaxFps `
    -WindowMode $WindowMode -WindowWidth $WindowWidth -WindowHeight $WindowHeight -Diagnostics:$Diagnostics
