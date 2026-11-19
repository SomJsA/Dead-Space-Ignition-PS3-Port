param(
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Profile='interactive-spu-fast-copy-33348-36498-36e58-20261108-v20',
    [ValidateRange(0,240)][int]$MaxFps=0,
    [ValidateSet('windowed','borderless','exclusive')][string]$WindowMode='borderless',
    [Alias('OutputWidth')][ValidateRange(320,16384)][int]$WindowWidth=3840,
    [Alias('OutputHeight')][ValidateRange(320,16384)][int]$WindowHeight=2160,
    [switch]$Diagnostics
)
$ErrorActionPreference='Stop'
throw 'v20 withdrawn: its independent 0x37DB0 oracle found GPR differences; use start-interactive-spu-fast-copy-20261108-v21.ps1'
$env:SPU_DISPATCH_CACHE='1'
$env:SPU_DISPATCH_NEGATIVE_CACHE='1'
$exe='port/ds-ignition/spu-image2-33348-36498-36e58-20261108-v20/DSIgnitionProbe.exe'
& (Join-Path $PSScriptRoot 'start-interactive-ball.ps1') -Executable $exe -Profile $Profile -MaxFps $MaxFps `
    -WindowMode $WindowMode -WindowWidth $WindowWidth -WindowHeight $WindowHeight -Diagnostics:$Diagnostics
