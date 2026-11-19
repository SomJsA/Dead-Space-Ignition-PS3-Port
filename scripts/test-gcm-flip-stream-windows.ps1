param([Parameter(Mandatory)][string]$OutputDirectory,[switch]$MarkerLineage)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing GCM oracle evidence is preserved'}
$null=New-Item -ItemType Directory -Path $output
(Get-Process -Id $PID).PriorityClass='BelowNormal'
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$sdk=Join-Path $root 'tools/ps3recomp'
$exe=Join-Path $output 'gcm-flip-stream.exe'
$fixture=if($MarkerLineage){'fixtures/test-gcm-flip-marker-windows.c'}else{'fixtures/test-gcm-flip-stream-windows.c'}
$args=@('/nologo','/TC','/std:c17','/O2','/clang:-O3','/Gy','/Gw','/Z7',('/I'+(Join-Path $sdk include)),('/I'+(Join-Path $sdk 'libs/video')),
    ('/Fe'+$exe),('/Fo'+(Join-Path $output 'gcm-flip-stream.obj')),(Join-Path $PSScriptRoot $fixture),
    '/link','/DEBUG','/OPT:REF','/INCREMENTAL:NO',('/PDB:'+(Join-Path $output 'gcm-flip-stream.pdb')))
$args|ConvertTo-Json|Set-Content (Join-Path $output 'compile-command.json')
& $clang '-###' @args *> (Join-Path $output 'compiler-driver.log')
if($LASTEXITCODE){throw 'GCM oracle compiler inspection failed'}
& $clang @args *> (Join-Path $output 'compile.log')
if($LASTEXITCODE){throw 'GCM oracle compile failed; raw errors preserved'}
$savedPath=$env:RSX_FRAME_LINEAGE_PATH;$savedRun=$env:RSX_FRAME_LINEAGE_RUN_ID
try {
    if($MarkerLineage){
        $env:RSX_FRAME_LINEAGE_PATH=Join-Path $output 'frame-lineage.jsonl'
        $env:RSX_FRAME_LINEAGE_RUN_ID=[Guid]::NewGuid().ToString('N')
    }else{$env:RSX_FRAME_LINEAGE_PATH=$null;$env:RSX_FRAME_LINEAGE_RUN_ID=$null}
    & $exe *> (Join-Path $output 'run.log')
    $nativeExit=$LASTEXITCODE
} finally {$env:RSX_FRAME_LINEAGE_PATH=$savedPath;$env:RSX_FRAME_LINEAGE_RUN_ID=$savedRun}
[ordered]@{native_exit_code=$nativeExit;executable_sha256=(Get-FileHash $exe).Hash.ToLowerInvariant()}|
    ConvertTo-Json|Set-Content (Join-Path $output 'native-result.json')
if($nativeExit){throw ('Actual GCM flip stream oracle failed: '+$nativeExit)}
[ordered]@{state='actual_gcm_flip_stream_oracle_passed';executable_sha256=(Get-FileHash $exe).Hash.ToLowerInvariant();
    test_source_sha256=(Get-FileHash (Join-Path $sdk 'libs/video/tests/test_gcm_flip_stream.c')).Hash.ToLowerInvariant();
    gcm_source_sha256=(Get-FileHash (Join-Path $sdk 'libs/video/cellGcmSys.c')).Hash.ToLowerInvariant();
    checks=@(Select-String -LiteralPath (Join-Path $output 'run.log') -Pattern '^\[PASS\]').Count;
    marker_lineage=$MarkerLineage.IsPresent;
    performance_validated=$false;unique_game_frames_proven=$false;goal_complete=$false}|
    ConvertTo-Json|Set-Content (Join-Path $output 'report.json')
Write-Output 'Actual GCM FIFO/flip completion oracle passed'
