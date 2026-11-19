param([Parameter(Mandatory)][string]$OutputDirectory,
    [string]$BatchOracle='artifacts/performance-research/gpu-vertex-batch-20261113-02/oracle')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory);$inputRoot=[IO.Path]::GetFullPath($BatchOracle)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
foreach($path in @($output,$inputRoot)){if(-not $path.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Replay paths must stay inside artifacts'}}
if(Test-Path -LiteralPath $output){throw 'Existing replay evidence is preserved'}
$report=Get-Content -LiteralPath (Join-Path $inputRoot 'report.json') -Raw|ConvertFrom-Json
if($report.results.Count -ne 4 -or -not $report.capture_unchanged){throw 'Expected complete immutable GPU batch oracle'}
$selected=[ordered]@{}
foreach($mode in @('normal','nofreq','runs','real')){
    foreach($name in @('valid/input-0.bin','valid/input-1.bin','valid/input-2.bin','valid/root-constants.bin','valid/gpu-actual.bin',
        'remapped-indices.bin','draw-ranges.bin','draw-plan.bin','original-cpu-stream.bin')){
        $relative=($mode+'/'+$name).Replace('/',[IO.Path]::DirectorySeparatorChar)
        $digest=(Get-FileHash -LiteralPath (Join-Path $inputRoot $relative)).Hash.ToLowerInvariant()
        if($digest -ne $report.sha256.$relative){throw "GPU batch input identity differs: $relative"}
        $selected[$relative]=$digest
    }
}
$null=New-Item -ItemType Directory -Path $output
[ordered]@{source=$inputRoot;sha256=$selected}|ConvertTo-Json -Depth 4|Set-Content (Join-Path $output 'input-identity.json') -Encoding utf8
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$video=Join-Path $root 'tools/ps3recomp/libs/video'
foreach($name in @('rsx_vertex_packet.h','rsx_vertex_batch.h','rsx_vertex_decode.h','rsx_vertex_decode.c')){
    Copy-Item -LiteralPath (Join-Path $video $name) -Destination $output
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'fixtures/replay-vertex-materialize.cpp') -Destination $output
$object=Join-Path $output 'decoder.obj'
$compile=@('/nologo','/TC','/std:c17','/O2','/Z7','/D_CRT_SECURE_NO_WARNINGS',"/I$output","/I$video","/I$root/tools/ps3recomp/include",
    '/c',(Join-Path $output 'rsx_vertex_decode.c'),"/Fo$object")
ConvertTo-Json -InputObject (@($clang)+$compile)|Set-Content (Join-Path $output 'decoder-command.json') -Encoding utf8
& $clang @compile *> (Join-Path $output 'decoder-build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'decoder-build.log') -Tail 16;throw 'Replay decoder build failed'}
$exe=Join-Path $output 'vertex-materialize-replay.exe'
$hostObject=Join-Path $output 'replay.obj'
$compile=@('/nologo','/TP','/std:c++17','/EHsc','/O2','/Z7',"/I$output","/I$video","/I$root/tools/ps3recomp/include",
    '/c',(Join-Path $output 'replay-vertex-materialize.cpp'),"/Fo$hostObject")
ConvertTo-Json -InputObject (@($clang)+$compile)|Set-Content (Join-Path $output 'host-command.json') -Encoding utf8
& $clang --version *> (Join-Path $output 'compiler-version.log')
& $clang @compile *> (Join-Path $output 'host-build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'host-build.log') -Tail 18;throw 'Materialization replay build failed'}
$link=@('/nologo',$hostObject,$object,"/Fe$exe",'/link','/DEBUG','/INCREMENTAL:NO',
    ('/PDB:'+(Join-Path $output 'vertex-materialize-replay.pdb')))
ConvertTo-Json -InputObject (@($clang)+$link)|Set-Content (Join-Path $output 'link-command.json') -Encoding utf8
& $clang @link *> (Join-Path $output 'link.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'link.log') -Tail 16;throw 'Materialization replay link failed'}
$arguments=@($inputRoot,(Join-Path $output 'replay'))
ConvertTo-Json -InputObject $arguments|Set-Content (Join-Path $output 'run-args.json') -Encoding utf8
& $exe @arguments 1> (Join-Path $output 'replay.stdout.log') 2> (Join-Path $output 'replay.stderr.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'replay.stderr.log') -Tail 15;throw 'Materialization replay failed'}
$result=Get-Content (Join-Path $output 'replay.stdout.log') -Tail 1|ConvertFrom-Json
if($result.mode_count -ne 4 -or $result.index_references -lt 40000 -or $result.unique_jobs -lt 20000 -or $result.bit_differences -ne 0 -or
   $result.materialized_ranges -lt 1000 -or $result.materialized_ranges -ne $result.fenv_checks -or
   -not $result.guards_passed -or -not $result.original_cpu_and_gpu_equal){throw 'Replay coverage incomplete'}
$unchanged=$true
foreach($name in $selected.Keys){if((Get-FileHash -LiteralPath (Join-Path $inputRoot $name)).Hash.ToLowerInvariant() -ne $selected[$name]){$unchanged=$false}}
$hashes=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $output -Recurse -File){$hashes[$file.FullName.Substring($output.Length+1)]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
[ordered]@{result=$result;input_unchanged=$unchanged;sha256=$hashes;state='correctness_passed_performance_pending';
    renderer_gpu_path_enabled=$false;performance_validated=$false}|ConvertTo-Json -Depth 5|Set-Content (Join-Path $output 'report.json') -Encoding utf8
$result|ConvertTo-Json -Compress
if(-not $unchanged){throw 'Frozen input changed during replay'}
