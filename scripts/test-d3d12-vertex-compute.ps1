param([Parameter(Mandatory)][string]$OutputDirectory,
    [string]$BatchOracle='artifacts/performance-research/gpu-vertex-batch-20261113-02/oracle')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory);$inputRoot=[IO.Path]::GetFullPath($BatchOracle)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
foreach($path in @($output,$inputRoot)){if(-not $path.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Executor evidence must stay inside artifacts'}}
if(Test-Path -LiteralPath $output){throw 'Existing executor evidence is preserved'}
$old=Get-Content -LiteralPath (Join-Path $inputRoot 'report.json') -Raw|ConvertFrom-Json
if($old.results.Count -ne 4 -or -not $old.capture_unchanged){throw 'Expected complete frozen batch oracle'}
$inputs=[ordered]@{}
foreach($mode in @('normal','nofreq','runs','real')){
    foreach($name in @('valid/input-0.bin','valid/input-1.bin','valid/input-2.bin','valid/gpu-actual.bin','draw-ranges.bin','remapped-indices.bin','original-cpu-stream.bin')){
        $relative=($mode+'/'+$name).Replace('/',[IO.Path]::DirectorySeparatorChar)
        $hash=(Get-FileHash -LiteralPath (Join-Path $inputRoot $relative)).Hash.ToLowerInvariant()
        if($old.sha256.$relative -ne $hash){throw "Frozen input changed: $relative"}
        $inputs[$relative]=$hash
    }
}
$null=New-Item -ItemType Directory -Path $output
[ordered]@{source=$inputRoot;sha256=$inputs;purpose='Native C reusable executor, fence state machine and actual VB/IB graphics consumer'}|
    ConvertTo-Json -Depth 4|Set-Content (Join-Path $output 'input-identity.json') -Encoding utf8
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$video=Join-Path $root 'tools/ps3recomp/libs/video'
foreach($name in @('rsx_d3d12_vertex_compute.c','rsx_d3d12_vertex_compute.h','rsx_vertex_batch.h','rsx_vertex_packet.h','rsx_vertex_decode.h')){
    Copy-Item -LiteralPath (Join-Path $video $name) -Destination $output
}
foreach($name in @('test-d3d12-vertex-compute.cpp','vertex-compute-ia.hlsl','gpu-vertex-packet.hlsl','gpu-vertex-decode.hlsl')){
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot ('fixtures/'+$name)) -Destination $output
}
$object=Join-Path $output 'executor.obj'
$compile=@('/nologo','/TC','/std:c17','/O2','/Z7','/D_CRT_SECURE_NO_WARNINGS',"/I$output","/I$video","/I$root/tools/ps3recomp/include",
    '/c',(Join-Path $output 'rsx_d3d12_vertex_compute.c'),"/Fo$object")
ConvertTo-Json -InputObject (@($clang)+$compile)|Set-Content (Join-Path $output 'executor-command.json') -Encoding utf8
& $clang --version *> (Join-Path $output 'compiler-version.log')
& $clang @compile *> (Join-Path $output 'executor-build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'executor-build.log') -Tail 22;throw 'Native executor C build failed'}
$hostObject=Join-Path $output 'host.obj'
$compile=@('/nologo','/TP','/std:c++17','/EHsc','/O2','/Z7','/D_CRT_SECURE_NO_WARNINGS',"/I$output","/I$video","/I$root/tools/ps3recomp/include",
    '/c',(Join-Path $output 'test-d3d12-vertex-compute.cpp'),"/Fo$hostObject")
ConvertTo-Json -InputObject (@($clang)+$compile)|Set-Content (Join-Path $output 'host-command.json') -Encoding utf8
& $clang @compile *> (Join-Path $output 'host-build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'host-build.log') -Tail 22;throw 'Executor test host build failed'}
$exe=Join-Path $output 'd3d12-vertex-compute-oracle.exe'
$link=@('/nologo',$hostObject,$object,"/Fe$exe",'/link','/DEBUG','/INCREMENTAL:NO',
    ('/PDB:'+(Join-Path $output 'd3d12-vertex-compute-oracle.pdb')),'d3d12.lib','dxgi.lib','d3dcompiler.lib')
ConvertTo-Json -InputObject (@($clang)+$link)|Set-Content (Join-Path $output 'link-command.json') -Encoding utf8
& $clang @link *> (Join-Path $output 'link.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'link.log') -Tail 18;throw 'Executor oracle link failed'}
$arguments=@($inputRoot,(Join-Path $output 'gpu-vertex-packet.hlsl'),(Join-Path $output 'vertex-compute-ia.hlsl'),(Join-Path $output 'run'))
ConvertTo-Json -InputObject $arguments|Set-Content (Join-Path $output 'run-args.json') -Encoding utf8
& $exe @arguments 1> (Join-Path $output 'oracle.stdout.log') 2> (Join-Path $output 'oracle.stderr.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'oracle.stderr.log') -Tail 22;throw 'Native executor lifecycle/graphics oracle failed'}
$result=Get-Content (Join-Path $output 'oracle.stdout.log') -Tail 1|ConvertFrom-Json
if($result.submissions -ne 20 -or $result.raster_references -ne 178052 -or $result.raster_words -ne 11395328 -or
   $result.api_rejections -lt 100 -or $result.gated_busy_checks -ne 4 -or $result.resource_reuses -ne 12 -or
   $result.stale_lease_checks -lt 12 -or $result.debug_errors -ne 0 -or -not $result.debug_layer -or $result.software -or
   -not $result.native_c_executor -or -not $result.producer_poisoned -or -not $result.graphics_consumer_checked){throw 'Executor oracle coverage incomplete'}
$unchanged=$true
foreach($name in $inputs.Keys){if($inputs[$name] -ne (Get-FileHash -LiteralPath (Join-Path $inputRoot $name)).Hash.ToLowerInvariant()){$unchanged=$false}}
$hashes=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $output -Recurse -File){$hashes[$file.FullName.Substring($output.Length+1)]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
[ordered]@{result=$result;input_unchanged=$unchanged;sha256=$hashes;state='correctness_passed_performance_pending';
    renderer_game_path_connected=$false;performance_validated=$false;limitations='Offscreen native executor/graphics integration, not actual gameplay or an A/B.'}|
    ConvertTo-Json -Depth 5|Set-Content (Join-Path $output 'report.json') -Encoding utf8
$result|ConvertTo-Json -Compress
if(-not $unchanged){throw 'Frozen inputs changed during executor test'}
