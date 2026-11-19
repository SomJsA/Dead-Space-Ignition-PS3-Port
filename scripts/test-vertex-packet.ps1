param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Packet evidence must stay inside artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing packet evidence is preserved'}
$null=New-Item -ItemType Directory -Path $output
$objects=Join-Path $output 'obj';$null=New-Item -ItemType Directory -Path $objects
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$video=Join-Path $root 'tools/ps3recomp/libs/video'
foreach($name in @('rsx_vertex_packet.c','rsx_vertex_packet.h','rsx_vertex_fetch.c')){
    Copy-Item -LiteralPath (Join-Path $video $name) -Destination (Join-Path $output $name)
}
foreach($name in @('test-vertex-packet.c','vertex-packet-corpus.h')){
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot ('fixtures/'+$name)) -Destination (Join-Path $output $name)
}
$exe=Join-Path $output 'vertex-packet-oracle.exe'
$compile=@('/nologo','/TC','/std:c17','/O2','/Z7','/clang:-ffp-contract=off','/clang:-frounding-math',
    "/I$output","/I$video","/I$root/tools/ps3recomp/include",('/Fo'+$objects+'/'),"/Fe$exe",
    (Join-Path $output 'test-vertex-packet.c'),(Join-Path $output 'rsx_vertex_packet.c'),(Join-Path $output 'rsx_vertex_fetch.c'),
    '/link','/DEBUG','/INCREMENTAL:NO',('/PDB:'+(Join-Path $output 'vertex-packet-oracle.pdb')))
[ordered]@{kind='Draw packet CPU differential oracle; no renderer integration';command=@($clang)+$compile}|
    ConvertTo-Json -Depth 4|Set-Content (Join-Path $output 'compile-command.json') -Encoding utf8
& $clang --version *> (Join-Path $output 'compiler-version.log')
& $clang @compile *> (Join-Path $output 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'build.log') -Tail 20;throw 'Packet oracle build failed'}
$results=@()
foreach($mode in @('normal','nofreq')){
    [string[]]$arguments=@()
    if($mode -eq 'nofreq'){$arguments=@('--nofreq')}
    ConvertTo-Json -InputObject $arguments | Set-Content (Join-Path $output ($mode+'-args.json')) -Encoding utf8
    & $exe @arguments 1> (Join-Path $output ($mode+'.stdout.log')) 2> (Join-Path $output ($mode+'.stderr.log'))
    if($LASTEXITCODE){Get-Content (Join-Path $output ($mode+'.stderr.log')) -Tail 18;throw "Packet differential failed: $mode"}
    $result=Get-Content (Join-Path $output ($mode+'.stdout.log')) -Tail 1|ConvertFrom-Json
    if($result.nofreq -ne ($mode -eq 'nofreq')){throw "Requested packet mode did not reach child: $mode"}
    if($result.bit_differences -ne 0 -or $result.packets -lt 2000 -or -not $result.owned_snapshot_mutation_test){throw 'Packet coverage incomplete'}
    $results+=$result
    $result|ConvertTo-Json -Compress
}
$hashes=[ordered]@{}
foreach($file in @('vertex-packet-oracle.exe','vertex-packet-oracle.pdb','rsx_vertex_packet.c','rsx_vertex_packet.h',
    'rsx_vertex_fetch.c','test-vertex-packet.c','vertex-packet-corpus.h')){
    $hashes[$file]=(Get-FileHash -LiteralPath (Join-Path $output $file)).Hash.ToLowerInvariant()
}
[ordered]@{results=$results;sha256=$hashes;state='correctness_passed_performance_pending';gpu_packet_consumer_validated=$false}|
    ConvertTo-Json -Depth 6|Set-Content (Join-Path $output 'report.json') -Encoding utf8
