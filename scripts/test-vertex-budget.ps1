param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Budget evidence must stay in artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing budget evidence is preserved'}
$null=New-Item -ItemType Directory -Path $output
$objects=Join-Path $output 'obj';$null=New-Item -ItemType Directory -Path $objects
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe';$video=Join-Path $root 'tools/ps3recomp/libs/video'
$baseline=Join-Path $root 'artifacts/vertex-compute-game-avx2-20261113-r5/source/tools/ps3recomp/libs/video/rsx_vertex_batch.c'
if((Get-FileHash -LiteralPath $baseline).Hash.ToLowerInvariant() -ne '32a58a69603178005431192fc6bbc549fa4a99766db9db153217e9570e90a82b'){throw 'Frozen r5 baseline differs'}
Copy-Item -LiteralPath $baseline -Destination (Join-Path $output 'frozen-r5-batch.c')
foreach($name in @('rsx_vertex_batch.c','rsx_vertex_batch.h','rsx_vertex_packet.c','rsx_vertex_packet.h')){Copy-Item -LiteralPath (Join-Path $video $name) -Destination $output}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'fixtures/test-vertex-budget.c') -Destination $output
$common=@('/nologo','/TC','/std:c17','/O2','/Z7',"/I$output","/I$video","/I$root/tools/ps3recomp/include")
$rename=@('/Drsx_vertex_batch_append=r5_append','/Drsx_vertex_batch_run_begin=r5_begin','/Drsx_vertex_batch_run_append=r5_run_append',
    '/Drsx_vertex_batch_run_append_planned=r5_planned','/Drsx_vertex_batch_run_end=r5_end','/Drsx_vertex_batch_run_rewind=r5_rewind',
    '/Drsx_vertex_batch_reset=r5_reset','/Drsx_vertex_batch_status_name=r5_status')
$baselineArgs=@($common)+$rename+@('/c',(Join-Path $output 'frozen-r5-batch.c'),('/Fo'+$objects+'/r5.obj'))
ConvertTo-Json -InputObject (@($clang)+$baselineArgs)|Set-Content (Join-Path $output 'baseline-command.json') -Encoding utf8
& $clang @baselineArgs *> (Join-Path $output 'baseline-build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'baseline-build.log') -Tail 12;throw 'Frozen r5 compilation failed'}
$exe=Join-Path $output 'vertex-budget-oracle.exe'
$compile=@($common)+@(('/Fo'+$objects+'/'),"/Fe$exe",(Join-Path $output 'test-vertex-budget.c'),
    (Join-Path $output 'rsx_vertex_batch.c'),(Join-Path $output 'rsx_vertex_packet.c'),(Join-Path $objects 'r5.obj'),
    '/link','/DEBUG','/INCREMENTAL:NO',('/PDB:'+(Join-Path $output 'vertex-budget-oracle.pdb')))
ConvertTo-Json -InputObject (@($clang)+$compile)|Set-Content (Join-Path $output 'compile-command.json') -Encoding utf8
& $clang @compile *> (Join-Path $output 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'build.log') -Tail 12;throw 'Budget oracle compilation failed'}
& $exe 1> (Join-Path $output 'stdout.log') 2> (Join-Path $output 'stderr.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'stderr.log') -Tail 12;throw 'Budget differential failed'}
$r=Get-Content (Join-Path $output 'stdout.log') -Tail 1|ConvertFrom-Json
if($r.trials -ne 8192 -or -not $r.frozen_r5_differential -or -not $r.prefix_and_guards_identical -or -not $r.early_rejection_entire_storage_unchanged){throw 'Budget coverage incomplete'}
$hashes=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $output -Recurse -File){$hashes[$file.FullName.Substring($output.Length+1)]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
[ordered]@{result=$r;sha256=$hashes;state='correctness_passed_performance_pending';performance_validated=$false}|
    ConvertTo-Json -Depth 5|Set-Content (Join-Path $output 'report.json') -Encoding utf8
$r|ConvertTo-Json -Compress
