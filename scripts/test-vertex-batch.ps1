param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Batch evidence must stay inside artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing batch evidence is preserved'}
$null=New-Item -ItemType Directory -Path $output
$objects=Join-Path $output 'obj';$null=New-Item -ItemType Directory -Path $objects
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$video=Join-Path $root 'tools/ps3recomp/libs/video'
foreach($name in @('rsx_vertex_packet.c','rsx_vertex_packet.h','rsx_vertex_fetch.c','rsx_vertex_batch.c','rsx_vertex_batch.h')){
    Copy-Item -LiteralPath (Join-Path $video $name) -Destination $output
}
foreach($name in @('test-vertex-batch.c','vertex-packet-corpus.h')){
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot ('fixtures/'+$name)) -Destination $output
}
$exe=Join-Path $output 'vertex-batch-oracle.exe'
$compile=@('/nologo','/TC','/std:c17','/O2','/Z7','/D_CRT_SECURE_NO_WARNINGS',
    '/clang:-ffp-contract=off','/clang:-frounding-math',"/I$output","/I$video","/I$root/tools/ps3recomp/include",
    ('/Fo'+$objects+'/'),"/Fe$exe",(Join-Path $output 'test-vertex-batch.c'),(Join-Path $output 'rsx_vertex_packet.c'),
    (Join-Path $output 'rsx_vertex_batch.c'),(Join-Path $output 'rsx_vertex_fetch.c'),
    '/link','/DEBUG','/INCREMENTAL:NO',('/PDB:'+(Join-Path $output 'vertex-batch-oracle.pdb')))
ConvertTo-Json -InputObject (@($clang)+$compile)|Set-Content (Join-Path $output 'compile-command.json') -Encoding utf8
& $clang --version *> (Join-Path $output 'compiler-version.log')
& $clang @compile *> (Join-Path $output 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'build.log') -Tail 20;throw 'Batch CPU oracle build failed'}
$results=@()
foreach($mode in @('normal','nofreq')){
    [string[]]$arguments=@();if($mode -eq 'nofreq'){$arguments=@('--nofreq')}
    ConvertTo-Json -InputObject $arguments|Set-Content (Join-Path $output ($mode+'-args.json')) -Encoding utf8
    & $exe @arguments 1> (Join-Path $output ($mode+'.stdout.log')) 2> (Join-Path $output ($mode+'.stderr.log'))
    if($LASTEXITCODE){Get-Content (Join-Path $output ($mode+'.stderr.log')) -Tail 12;throw "Batch CPU differential failed: $mode"}
    $result=Get-Content (Join-Path $output ($mode+'.stdout.log')) -Tail 1|ConvertFrom-Json
    if($result.nofreq -ne ($mode -eq 'nofreq') -or $result.packets -lt 2000 -or $result.bit_differences -ne 0 -or
       $result.rejections -lt 18 -or -not $result.guards_passed -or -not $result.global_index_mapping -or
       $result.jobs -ge $result.vertices -or -not $result.continuation_256_chunks -or
       -not $result.continuation_rollback_checked -or -not $result.first_cached_value_preserved -or
       -not $result.tail_rewind_prefix_and_rejections_checked -or $result.rejections -lt 36){throw 'Batch CPU oracle coverage incomplete'}
    $results+=$result;$result|ConvertTo-Json -Compress
}
$hashes=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $output -File -Recurse){$hashes[$file.FullName.Substring($output.Length+1)]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
[ordered]@{results=$results;sha256=$hashes;state='correctness_passed_performance_pending';renderer_gpu_path_enabled=$false}|
    ConvertTo-Json -Depth 6|Set-Content (Join-Path $output 'report.json') -Encoding utf8
