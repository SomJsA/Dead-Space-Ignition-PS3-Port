param([Parameter(Mandatory)][string]$OutputDirectory,[switch]$Shared)
$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Plan evidence must stay in artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing plan evidence is preserved'}
$null=New-Item -ItemType Directory -Path $output
$objects=Join-Path $output 'obj';$null=New-Item -ItemType Directory -Path $objects
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe';$video=Join-Path $root 'tools/ps3recomp/libs/video'
foreach($name in @('rsx_vertex_packet.c','rsx_vertex_packet.h','rsx_vertex_batch.c','rsx_vertex_batch.h','rsx_vertex_decode.c','rsx_vertex_decode.h','rsx_vertex_fetch.c')){
    Copy-Item -LiteralPath (Join-Path $video $name) -Destination $output
}
foreach($name in @('test-vertex-planned.c','vertex-packet-corpus.h')){Copy-Item -LiteralPath (Join-Path $PSScriptRoot ('fixtures/'+$name)) -Destination $output}
if($Shared){Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'fixtures/vertex-shared-edge.h') -Destination $output}
$exe=Join-Path $output 'vertex-planned-oracle.exe'
$compile=@('/nologo','/TC','/std:c17','/O2','/Z7','/D_CRT_SECURE_NO_WARNINGS','/clang:-ffp-contract=off','/clang:-frounding-math',
    "/I$output","/I$video","/I$root/tools/ps3recomp/include",('/Fo'+$objects+'/'),"/Fe$exe",
    (Join-Path $output 'test-vertex-planned.c'),(Join-Path $output 'rsx_vertex_packet.c'),(Join-Path $output 'rsx_vertex_batch.c'),
    (Join-Path $output 'rsx_vertex_decode.c'),(Join-Path $output 'rsx_vertex_fetch.c'),'/link','/DEBUG','/INCREMENTAL:NO',
    ('/PDB:'+(Join-Path $output 'vertex-planned-oracle.pdb')))
if($Shared){$compile=@('/DTEST_SHARED=1')+$compile}
ConvertTo-Json -InputObject (@($clang)+$compile)|Set-Content (Join-Path $output 'compile-command.json') -Encoding utf8
& $clang @compile *> (Join-Path $output 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'build.log') -Tail 18;throw 'Plan CPU oracle did not compile'}
$results=@()
foreach($mode in @('normal','nofreq')){
    [string[]]$arguments=@();if($mode -eq 'nofreq'){$arguments=@('--nofreq')}
    & $exe @arguments 1> (Join-Path $output ($mode+'.stdout.log')) 2> (Join-Path $output ($mode+'.stderr.log'))
    if($LASTEXITCODE){Get-Content (Join-Path $output ($mode+'.stderr.log')) -Tail 14;throw ('Plan oracle failed: '+$mode)}
    $r=Get-Content (Join-Path $output ($mode+'.stdout.log')) -Tail 1|ConvertFrom-Json
    if($r.nofreq -ne ($mode -eq 'nofreq') -or $r.accepted -lt 2000 -or $r.vertices -lt 100000 -or $r.bit_differences -or
        $r.zero_callback_rejections -lt 7 -or $r.late_capture_rejections -lt 1 -or -not $r.guards_passed -or
        -not $r.continuation_256_checked -or
        -not $r.failure_hash_and_counts_preserved){throw 'Planned append coverage incomplete'}
    if($Shared){
        if(-not $r.shared_layout -or -not $r.decoded_stream_identical -or $r.packet_and_raw_byte_identical -or $r.batch_byte_identical -or
            $r.shared_edge_rejections -lt 10 -or -not $r.shared_raw_bytes_saved -or -not $r.shared_callbacks_saved){throw 'Shared layout coverage incomplete'}
    }elseif(-not $r.packet_and_raw_byte_identical -or -not $r.batch_byte_identical){throw 'Separate layout changed bytes'}
    $results+=$r;$r|ConvertTo-Json -Compress
}
$hashes=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $output -Recurse -File){$hashes[$file.FullName.Substring($output.Length+1)]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
[ordered]@{results=$results;sha256=$hashes;state='correctness_passed_performance_pending';performance_validated=$false}|
    ConvertTo-Json -Depth 5|Set-Content (Join-Path $output 'report.json') -Encoding utf8
