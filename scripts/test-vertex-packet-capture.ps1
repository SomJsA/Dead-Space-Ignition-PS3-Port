param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Evidence must stay inside artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing capture evidence is preserved'}
$null=New-Item -ItemType Directory -Path $output
$objects=Join-Path $output 'obj';$null=New-Item -ItemType Directory -Path $objects
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$video=Join-Path $root 'tools/ps3recomp/libs/video'
foreach($name in @('rsx_vertex_packet.c','rsx_vertex_packet.h','rsx_vertex_fetch.c','rsx_vertex_packet_capture.c','rsx_vertex_packet_capture.h')){
    Copy-Item -LiteralPath (Join-Path $video $name) -Destination (Join-Path $output $name)
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'fixtures/test-vertex-packet-capture.c') -Destination $output
$exe=Join-Path $output 'vertex-packet-capture-test.exe'
$compile=@('/nologo','/TC','/std:c17','/O2','/Z7','/clang:-ffp-contract=off','/clang:-frounding-math',
    '/D_CRT_SECURE_NO_WARNINGS','/DRSX_VERTEX_PACKET_CAPTURE=1',"/I$output","/I$video","/I$root/tools/ps3recomp/include",('/Fo'+$objects+'/'),"/Fe$exe",
    (Join-Path $output 'test-vertex-packet-capture.c'),(Join-Path $output 'rsx_vertex_packet.c'),
    (Join-Path $output 'rsx_vertex_packet_capture.c'),(Join-Path $output 'rsx_vertex_fetch.c'),
    '/link','/DEBUG','/INCREMENTAL:NO',('/PDB:'+(Join-Path $output 'vertex-packet-capture-test.pdb')))
ConvertTo-Json -InputObject (@($clang)+$compile) | Set-Content (Join-Path $output 'compile-command.json') -Encoding utf8
& $clang --version *> (Join-Path $output 'compiler-version.log')
& $clang @compile *> (Join-Path $output 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'build.log') -Tail 20;throw 'Capture test build failed'}
$results=@()
foreach($mode in @('index16','index32','drift','existing')){
    $target=Join-Path $output $mode
    if($mode -eq 'existing'){
        $null=New-Item -ItemType Directory -Path $target
        'preserved'|Set-Content (Join-Path $target 'keep.txt') -Encoding ascii
    }
    & $exe $target $mode 1> (Join-Path $output ($mode+'.stdout.log')) 2> (Join-Path $output ($mode+'.stderr.log'))
    if($LASTEXITCODE){throw "Capture test failed: $mode"}
    if($mode -eq 'existing'){
        if(@(Get-ChildItem -LiteralPath $target).Count -ne 1 -or (Get-Content (Join-Path $target 'keep.txt')) -ne 'preserved'){throw 'Existing evidence was modified'}
        continue
    }
    $meta=Get-Content -LiteralPath (Join-Path $target 'draw-0001.json') -Raw | ConvertFrom-Json
    $done=Get-Content -LiteralPath (Join-Path $target 'capture.done.json') -Raw | ConvertFrom-Json
    if($meta.status -ne 0 -or -not $meta.files_written -or -not $meta.postcheck_performed -or
       $meta.first -ne 1 -or $meta.count -ne 128 -or $meta.index16 -ne ($mode -eq 'index16') -or
       $meta.render_width -ne 3840 -or $meta.render_height -ne 2160 -or $meta.nofreq -or
       -not $meta.postcheck_mapping_equal -or -not $meta.postcheck_indices_equal -or
       $meta.postcheck_bytes_equal -ne ($mode -ne 'drift') -or $done.written -ne 1 -or $done.attempts -ne 1 -or
       $done.postcheck_changed -ne [int]($mode -eq 'drift') -or
       -not(Test-Path (Join-Path $target 'draw-0001.complete'))){throw "Capture metadata validation failed: $mode"}
    $results+=[ordered]@{mode=$mode;count=$meta.count;postcheck_bytes_equal=$meta.postcheck_bytes_equal}
}
$hashes=[ordered]@{}
Get-ChildItem -LiteralPath $output -File -Recurse | ForEach-Object {$hashes[$_.FullName.Substring($output.Length+1)]=(Get-FileHash -LiteralPath $_.FullName).Hash.ToLowerInvariant()}
[ordered]@{tests=$results;existing_directory_preserved=$true;sha256=$hashes;performance_validated=$false}|
    ConvertTo-Json -Depth 5|Set-Content (Join-Path $output 'report.json') -Encoding utf8
$results|ConvertTo-Json -Compress
