param([Parameter(Mandatory)][string]$OutputDirectory,[switch]$Warp)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'GPU packet evidence must stay inside artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing GPU packet evidence preserved'}
$null=New-Item -ItemType Directory -Path $output
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$video=Join-Path $root 'tools/ps3recomp/libs/video'
foreach($file in @('rsx_vertex_packet.c','rsx_vertex_packet.h','rsx_vertex_fetch.c')){
    Copy-Item -LiteralPath (Join-Path $video $file) -Destination (Join-Path $output $file)
}
foreach($file in @('test-gpu-vertex-packet.cpp','gpu-packet-runner.h','vertex-packet-corpus.h','gpu-vertex-packet.hlsl','gpu-vertex-decode.hlsl')){
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot ('fixtures/'+$file)) -Destination (Join-Path $output $file)
}
$exe=Join-Path $output 'gpu-packet-oracle.exe'
[ordered]@{kind='GPU draw packet oracle';planned_modes=@('normal','nofreq');requested_software=[bool]$Warp;
    performance_validated=$false;scope='Synthetic packets; no live guest synchronization or renderer activation'}|
    ConvertTo-Json -Depth 4|Set-Content (Join-Path $output 'test-plan.json') -Encoding utf8
$commands=@();$objects=@()
foreach($file in @('rsx_vertex_packet','rsx_vertex_fetch')){
    $object=Join-Path $output ($file+'.obj');$objects+=$object
    $options=@('/nologo','/TC','/std:c17','/O2','/Z7','/clang:-ffp-contract=off','/clang:-frounding-math',
        "/I$output","/I$video","/I$root/tools/ps3recomp/include",'/c',(Join-Path $output ($file+'.c')),"/Fo$object")
    $commands+=,(@($clang)+$options)
    ConvertTo-Json -InputObject ([string[]](@($clang)+$options))|
        Set-Content (Join-Path $output ($file+'-command.json')) -Encoding utf8
    & $clang @options *> (Join-Path $output ($file+'-build.log'))
    if($LASTEXITCODE){Get-Content (Join-Path $output ($file+'-build.log')) -Tail 15;throw "GPU packet C build failed: $file"}
}
$hostObject=Join-Path $output 'host.obj'
$hostOptions=@('/nologo','/TP','/std:c++17','/EHsc','/O2','/Z7','/clang:-ffp-contract=off','/clang:-frounding-math',
    "/I$output","/I$video","/I$root/tools/ps3recomp/include",'/c',(Join-Path $output 'test-gpu-vertex-packet.cpp'),"/Fo$hostObject")
$commands+=,(@($clang)+$hostOptions)
ConvertTo-Json -InputObject ([string[]](@($clang)+$hostOptions))|
    Set-Content (Join-Path $output 'host-command.json') -Encoding utf8
& $clang @hostOptions *> (Join-Path $output 'host-build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'host-build.log') -Tail 20;throw 'GPU packet host build failed'}
$linkOptions=@('/nologo',$hostObject)+$objects+@("/Fe$exe",'/link','/DEBUG','/INCREMENTAL:NO',
    ('/PDB:'+(Join-Path $output 'gpu-packet-oracle.pdb')),'d3d12.lib','dxgi.lib','d3dcompiler.lib')
$commands+=,(@($clang)+$linkOptions)
ConvertTo-Json -InputObject ([string[]](@($clang)+$linkOptions))|
    Set-Content (Join-Path $output 'link-command.json') -Encoding utf8
[ordered]@{kind='GPU draw packet oracle; independent of renderer';commands=$commands;requested_software=[bool]$Warp}|
    ConvertTo-Json -Depth 5|Set-Content (Join-Path $output 'commands.json') -Encoding utf8
& $clang --version *> (Join-Path $output 'compiler-version.log')
& $clang @linkOptions *> (Join-Path $output 'link.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'link.log') -Tail 16;throw 'GPU packet link failed'}
$results=@();$shader=Join-Path $output 'gpu-vertex-packet.hlsl'
foreach($mode in @('normal','nofreq')){
    [string[]]$arguments=@($shader,(Join-Path $output $mode))
    if($mode -eq 'nofreq'){$arguments+='--nofreq'}
    if($Warp){$arguments+='--warp'}
    ConvertTo-Json -InputObject $arguments|Set-Content (Join-Path $output ($mode+'-args.json')) -Encoding utf8
    & $exe @arguments 1> (Join-Path $output ($mode+'.stdout.log')) 2> (Join-Path $output ($mode+'.stderr.log'))
    if($LASTEXITCODE){Get-Content (Join-Path $output ($mode+'.stderr.log')) -Tail 28;throw "GPU packet oracle failed: $mode"}
    $result=Get-Content (Join-Path $output ($mode+'.stdout.log')) -Tail 1|ConvertFrom-Json
    if($result.nofreq -ne ($mode -eq 'nofreq') -or $result.software -ne [bool]$Warp){throw 'Requested oracle mode did not reach child'}
    if($result.bit_differences -ne 0 -or $result.guard_differences -ne 0 -or $result.debug_errors -ne 0 -or
       $result.negative_scenarios -ne 3 -or $result.vertices -lt 10000 -or -not $result.owned_snapshot_mutation_test){throw 'GPU packet coverage incomplete'}
    $results+=$result;$result|ConvertTo-Json -Compress
}
$hashes=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $output -Recurse -File){
    $relative=$file.FullName.Substring($output.Length+1)
    $hashes[$relative]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()
}
[ordered]@{results=$results;sha256=$hashes;state='correctness_passed_performance_pending';
    limitations='Synthetic VM/draw snapshots only. Live guest synchronization and real draw capture remain unverified; not enabled by renderer.'}|
    ConvertTo-Json -Depth 6|Set-Content (Join-Path $output 'report.json') -Encoding utf8
