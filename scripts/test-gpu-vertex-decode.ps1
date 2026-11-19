param(
    [Parameter(Mandatory)][string]$OutputDirectory,
    [switch]$Warp
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$artifacts=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($artifacts,[StringComparison]::OrdinalIgnoreCase)){throw 'Oracle evidence must stay inside project artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing GPU oracle evidence is preserved'}
$null=New-Item -ItemType Directory -Path $output
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$video=Join-Path $root 'tools/ps3recomp/libs/video'
$source=Join-Path $output 'test-gpu-vertex-decode.cpp'
$reference=Join-Path $output 'rsx_vertex_fetch.c'
$shader=Join-Path $output 'gpu-vertex-decode.hlsl'
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'fixtures/test-gpu-vertex-decode.cpp') -Destination $source
Copy-Item -LiteralPath (Join-Path $video 'rsx_vertex_fetch.c') -Destination $reference
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'fixtures/gpu-vertex-decode.hlsl') -Destination $shader
$exe=Join-Path $output 'gpu-vertex-oracle.exe'
$pdb=Join-Path $output 'gpu-vertex-oracle.pdb'
$cpuObject=Join-Path $output 'reference.obj'
$hostObject=Join-Path $output 'host.obj'
$cpuArgs=@('/nologo','/TC','/std:c17','/O2','/Z7','/clang:-ffp-contract=off','/clang:-frounding-math',
    "/I$video","/I$root/tools/ps3recomp/include",'/c',$reference,"/Fo$cpuObject")
$hostArgs=@('/nologo','/TP','/std:c++17','/EHsc','/O2','/Z7','/clang:-ffp-contract=off','/clang:-frounding-math',
    "/I$video","/I$root/tools/ps3recomp/include",'/c',$source,"/Fo$hostObject")
$linkArgs=@('/nologo',$hostObject,$cpuObject,"/Fe$exe",'/link',
    '/DEBUG','/INCREMENTAL:NO',"/PDB:$pdb",'d3d12.lib','dxgi.lib','d3dcompiler.lib')
[ordered]@{kind='Standalone GPU format oracle; not game integration or performance acceptance';
    cpu_compile=@($clang)+$cpuArgs;host_compile=@($clang)+$hostArgs;link=@($clang)+$linkArgs;warp=[bool]$Warp;
    scope='Format bits and defaults only; guest mapping, frequency, DMA visibility, draw ordering and actual game performance remain separate work'} |
    ConvertTo-Json -Depth 6 | Set-Content (Join-Path $output 'test-plan.json') -Encoding utf8
& $clang --version *> (Join-Path $output 'compiler-version.log')
& $clang @cpuArgs *> (Join-Path $output 'cpu-build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'cpu-build.log') -Tail 12;throw 'CPU reference compile failed'}
& $clang @hostArgs *> (Join-Path $output 'host-build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'host-build.log') -Tail 16;throw 'GPU host compile failed'}
& $clang @linkArgs *> (Join-Path $output 'link.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'link.log') -Tail 16;throw 'GPU oracle link failed'}
$runArgs=@($shader,$output)
if($Warp){$runArgs+='--warp'}
$runArgs | ConvertTo-Json | Set-Content (Join-Path $output 'run-args.json') -Encoding utf8
& $exe @runArgs 1> (Join-Path $output 'oracle.stdout.log') 2> (Join-Path $output 'oracle.stderr.log')
$exitCode=$LASTEXITCODE
$summary=Get-Content (Join-Path $output 'oracle.stdout.log') -Tail 1
if($exitCode){Get-Content (Join-Path $output 'oracle.stderr.log') -Tail 28;Write-Output $summary;throw "GPU bit-equivalence oracle failed: $exitCode"}
$result=$summary | ConvertFrom-Json
if($result.software -ne [bool]$Warp){throw 'Requested GPU adapter mode did not reach child'}
if($result.bit_differences -ne 0 -or $result.guard_differences -ne 0 -or -not $result.partial_thread_group -or
    $result.debug_errors -ne 0 -or $result.cases -lt 500000 -or $result.rounding_modes -ne 4){throw 'Oracle coverage incomplete'}
$hashes=[ordered]@{}
foreach($file in @('gpu-vertex-oracle.exe','gpu-vertex-oracle.pdb','gpu-vertex-decode.hlsl','rsx_vertex_fetch.c',
    'test-gpu-vertex-decode.cpp','input-cases.bin','cpu-expected.bin','gpu-actual.bin','gpu-guarded-output.bin','shader.dxbc')){
    $hashes[$file]=(Get-FileHash -LiteralPath (Join-Path $output $file)).Hash.ToLowerInvariant()
}
[ordered]@{result=$result;sha256=$hashes;state='correctness_passed_performance_pending';game_backend_changed=$false} |
    ConvertTo-Json -Depth 5 | Set-Content (Join-Path $output 'report.json') -Encoding utf8
Write-Output $summary
