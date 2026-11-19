param([Parameter(Mandatory)][string]$OutputDirectory,
    [string]$FormatOracle='artifacts/performance-research/gpu-decode-format-oracle-20261112-04/oracle-hardware')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory);$format=[IO.Path]::GetFullPath($FormatOracle)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
foreach($path in @($output,$format)){if(-not $path.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Materialization evidence must stay inside artifacts'}}
if(Test-Path -LiteralPath $output){throw 'Existing materialization evidence is preserved'}
$old=Get-Content -LiteralPath (Join-Path $format 'report.json') -Raw|ConvertFrom-Json
if($old.result.bit_differences -ne 0 -or $old.result.cases -lt 600000){throw 'Existing format oracle did not pass'}
$null=New-Item -ItemType Directory -Path $output
$objects=Join-Path $output 'obj';$null=New-Item -ItemType Directory -Path $objects
$inputHashes=[ordered]@{}
foreach($name in @('input-cases.bin','cpu-expected.bin')){
    $source=Join-Path $format $name;$digest=(Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant()
    if($digest -ne $old.sha256.$name){throw "Frozen format input identity differs: $name"}
    Copy-Item -LiteralPath $source -Destination $output;$inputHashes[$name]=$digest
}
$caseBytes=(Get-Item (Join-Path $output 'input-cases.bin')).Length
$expectedBytes=(Get-Item (Join-Path $output 'cpu-expected.bin')).Length
if($caseBytes%48 -or $expectedBytes -ne ($caseBytes/48)*16){throw 'Format input/reference sizes differ'}
[ordered]@{source_oracle=$format;cases=$caseBytes/48;sha256=$inputHashes;source_reference_sha256=$old.sha256.'rsx_vertex_fetch.c'}|
    ConvertTo-Json -Depth 4|Set-Content (Join-Path $output 'format-input-identity.json') -Encoding utf8
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$video=Join-Path $root 'tools/ps3recomp/libs/video'
foreach($name in @('rsx_vertex_packet.c','rsx_vertex_packet.h','rsx_vertex_batch.c','rsx_vertex_batch.h','rsx_vertex_decode.c','rsx_vertex_decode.h','rsx_vertex_fetch.c')){
    Copy-Item -LiteralPath (Join-Path $video $name) -Destination $output
}
foreach($name in @('test-vertex-materialize.c','vertex-packet-corpus.h')){
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot ('fixtures/'+$name)) -Destination $output
}
$exe=Join-Path $output 'vertex-materialize-oracle.exe'
$compile=@('/nologo','/TC','/std:c17','/O2','/Z7','/D_CRT_SECURE_NO_WARNINGS','/clang:-ffp-contract=off','/clang:-frounding-math',
    "/I$output","/I$video","/I$root/tools/ps3recomp/include",('/Fo'+$objects+'/'),"/Fe$exe",
    (Join-Path $output 'test-vertex-materialize.c'),(Join-Path $output 'rsx_vertex_packet.c'),(Join-Path $output 'rsx_vertex_batch.c'),
    (Join-Path $output 'rsx_vertex_decode.c'),(Join-Path $output 'rsx_vertex_fetch.c'),'/link','/DEBUG','/INCREMENTAL:NO',
    ('/PDB:'+(Join-Path $output 'vertex-materialize-oracle.pdb')))
ConvertTo-Json -InputObject (@($clang)+$compile)|Set-Content (Join-Path $output 'compile-command.json') -Encoding utf8
& $clang --version *> (Join-Path $output 'compiler-version.log')
& $clang @compile *> (Join-Path $output 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'build.log') -Tail 22;throw 'Materialization CPU build failed'}
$nm=Join-Path (Split-Path -Parent $clang) 'llvm-nm.exe'
& $nm --undefined-only (Join-Path $objects 'rsx_vertex_decode.obj') *> (Join-Path $output 'decoder-undefined-symbols.log')
if($LASTEXITCODE -or (Select-String -LiteralPath (Join-Path $output 'decoder-undefined-symbols.log') -Pattern 'vm_base|cellGcm|rsx_fetch|feget|feset|fenv')){throw 'Decoder has an unexpected live-VM or FP environment dependency'}
$results=@()
foreach($mode in @('normal','nofreq')){
    [string[]]$arguments=@((Join-Path $output 'input-cases.bin'),(Join-Path $output 'cpu-expected.bin'),(Join-Path $output 'format-actual.bin'))
    if($mode -eq 'nofreq'){$arguments+='--nofreq'}
    ConvertTo-Json -InputObject $arguments|Set-Content (Join-Path $output ($mode+'-args.json')) -Encoding utf8
    & $exe @arguments 1> (Join-Path $output ($mode+'.stdout.log')) 2> (Join-Path $output ($mode+'.stderr.log'))
    if($LASTEXITCODE){Get-Content (Join-Path $output ($mode+'.stderr.log')) -Tail 16;throw "Materialization oracle failed: $mode"}
    $result=Get-Content (Join-Path $output ($mode+'.stdout.log')) -Tail 1|ConvertFrom-Json
    if($result.nofreq -ne ($mode -eq 'nofreq') -or $result.packets -lt 2000 -or $result.packet_vertices -lt 50000 -or
       $result.packet_vertices -ne $result.materialized_stream_vertices -or $result.bit_differences -ne 0 -or $result.recovery_runs -ne 8 -or
       $result.preflight_rejections -lt 9 -or -not $result.live_vm_disabled -or -not $result.caller_fenv_preserved -or
       -not $result.guards_passed -or -not $result.late_failure_destinations_unchanged -or
       -not $result.takeover_rewinds_only_tail -or -not $result.later_gpu_tail_reuse_checked){throw 'Materialization coverage incomplete'}
    if($mode -eq 'normal' -and $result.format_cases -ne $caseBytes/48){throw 'Format coverage did not reach child'}
    if($mode -eq 'nofreq' -and $result.format_cases -ne 0){throw 'Unexpected repeated format run'}
    $results+=$result;$result|ConvertTo-Json -Compress
}
if((Get-FileHash -LiteralPath (Join-Path $output 'format-actual.bin')).Hash.ToLowerInvariant() -ne $inputHashes['cpu-expected.bin']){throw 'Full format output file differs from frozen original CPU reference'}
$hashes=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $output -Recurse -File){$hashes[$file.FullName.Substring($output.Length+1)]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
[ordered]@{results=$results;sha256=$hashes;state='correctness_passed_performance_pending';live_vm_dependencies=$false;
    renderer_gpu_path_enabled=$false;performance_validated=$false}|ConvertTo-Json -Depth 6|Set-Content (Join-Path $output 'report.json') -Encoding utf8
