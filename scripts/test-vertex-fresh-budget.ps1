param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Fresh budget evidence must stay in artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing fresh budget evidence is preserved'}
$null=New-Item -ItemType Directory -Path $output
$objects=Join-Path $output 'obj';$null=New-Item -ItemType Directory -Path $objects
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe';$video=Join-Path $root 'tools/ps3recomp/libs/video'
$baseline=Join-Path $root 'artifacts/vertex-compute-game-avx2-20261113-r7/source/tools/ps3recomp/libs/video/rsx_vertex_batch.c'
if((Get-FileHash -LiteralPath $baseline).Hash.ToLowerInvariant() -ne '6222c09a1019fffcc9c07a69e17ad6bf7ca7642d2b1323f2c5c266f2a2abf1c1'){throw 'Frozen r7 baseline differs'}
Copy-Item -LiteralPath $baseline -Destination (Join-Path $output 'frozen-r7-batch.c')
foreach($name in @('rsx_vertex_batch.c','rsx_vertex_batch.h','rsx_vertex_packet.c','rsx_vertex_packet.h','rsx_vertex_decode.c','rsx_vertex_decode.h')){Copy-Item -LiteralPath (Join-Path $video $name) -Destination $output}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'fixtures/test-vertex-fresh-budget.c') -Destination $output
$common=@('/nologo','/TC','/std:c17','/O2','/Z7',"/I$output","/I$video","/I$root/tools/ps3recomp/include")
$rename=@('/Drsx_vertex_batch_append=r7_append','/Drsx_vertex_batch_packet_budget=r7_packet_budget','/Drsx_vertex_batch_run_begin=r7_begin',
    '/Drsx_vertex_batch_run_append=r7_run_append','/Drsx_vertex_batch_run_append_planned=r7_planned','/Drsx_vertex_batch_run_append_shared=r7_shared',
    '/Drsx_vertex_batch_run_end=r7_end','/Drsx_vertex_batch_run_rewind=r7_rewind','/Drsx_vertex_batch_reset=r7_reset','/Drsx_vertex_batch_status_name=r7_status')
$baselineArgs=@($common)+$rename+@('/c',(Join-Path $output 'frozen-r7-batch.c'),('/Fo'+$objects+'/r7.obj'))
ConvertTo-Json -InputObject (@($clang)+$baselineArgs)|Set-Content (Join-Path $output 'baseline-command.json') -Encoding utf8
& $clang @baselineArgs *> (Join-Path $output 'baseline-build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'baseline-build.log') -Tail 12;throw 'Frozen r7 compilation failed'}
$exe=Join-Path $output 'vertex-fresh-budget-oracle.exe'
$compile=@($common)+@(('/Fo'+$objects+'/'),"/Fe$exe",(Join-Path $output 'test-vertex-fresh-budget.c'),
    (Join-Path $output 'rsx_vertex_batch.c'),(Join-Path $output 'rsx_vertex_packet.c'),(Join-Path $output 'rsx_vertex_decode.c'),(Join-Path $objects 'r7.obj'),
    '/link','/DEBUG','/INCREMENTAL:NO',('/PDB:'+(Join-Path $output 'vertex-fresh-budget-oracle.pdb')))
ConvertTo-Json -InputObject (@($clang)+$compile)|Set-Content (Join-Path $output 'compile-command.json') -Encoding utf8
& $clang @compile *> (Join-Path $output 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'build.log') -Tail 12;throw 'Fresh budget oracle compilation failed'}
& $exe 1> (Join-Path $output 'stdout.log') 2> (Join-Path $output 'stderr.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'stderr.log') -Tail 12;throw 'Fresh budget differential failed'}
$r=Get-Content (Join-Path $output 'stdout.log') -Tail 1|ConvertFrom-Json
if($r.trials -ne 8192 -or -not $r.frozen_r7_differential -or -not $r.prefix_and_guards_identical -or -not $r.early_rejection_entire_storage_unchanged -or -not $r.callback_publication_preserved -or $r.zero_room_continuation_hits -lt 200){throw 'Fresh budget coverage incomplete'}
$hashes=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $output -Recurse -File){$hashes[$file.FullName.Substring($output.Length+1)]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
[ordered]@{result=$r;sha256=$hashes;state='correctness_passed_performance_pending';performance_validated=$false}|
    ConvertTo-Json -Depth 5|Set-Content (Join-Path $output 'report.json') -Encoding utf8
$r|ConvertTo-Json -Compress
