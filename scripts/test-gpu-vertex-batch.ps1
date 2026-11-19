param([Parameter(Mandatory)][string]$OutputDirectory,[string]$CaptureRoot='',[switch]$Shared)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'GPU batch evidence must stay inside artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing GPU batch evidence is preserved'}
if($Shared -and $CaptureRoot){throw 'Shared real capture replay needs its own source-lifetime model; use actual game regressions'}
$captureBefore=[ordered]@{};$realPackets=0;$realIndices=0
function Get-CaptureFiles {
    foreach($name in @('hc-capture','tr-capture','so-capture')){
        Get-Item -LiteralPath (Join-Path $CaptureRoot ($name+'.trigger'))
        Get-ChildItem -LiteralPath (Join-Path $CaptureRoot $name) -File
    }
}
if($CaptureRoot){
    $CaptureRoot=[IO.Path]::GetFullPath($CaptureRoot)
    if(-not $CaptureRoot.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Capture input must stay inside artifacts'}
    foreach($name in @('hc-capture','tr-capture','so-capture')){
        $directory=Join-Path $CaptureRoot $name
        $arm=Get-Content -LiteralPath ($directory+'.trigger') -Raw|ConvertFrom-Json
        $done=Get-Content -LiteralPath (Join-Path $directory 'capture.done.json') -Raw|ConvertFrom-Json
        $meta=@(Get-ChildItem -LiteralPath $directory -Filter 'draw-*.json'|ForEach-Object {Get-Content -LiteralPath $_.FullName -Raw|ConvertFrom-Json})
        $accepted=@($meta|Where-Object {$_.status -eq 0 -and $_.files_written})
        if($arm.kind -ne 'gameplay packet capture arm' -or $arm.speed -ne 1 -or $arm.render_width -ne 3840 -or $arm.render_height -ne 2160 -or
           $done.attempts -ne $meta.Count -or $done.written -ne $accepted.Count -or $done.written -ne @(Get-ChildItem -LiteralPath $directory -Filter '*.complete').Count -or
           $done.written -lt 1 -or $done.postcheck_changed){throw "Incomplete or unstable real capture: $name"}
        foreach($sample in $accepted){
            if($sample.pid -ne $arm.pid -or $sample.render_width -ne 3840 -or $sample.render_height -ne 2160 -or
               -not $sample.postcheck_performed -or -not $sample.postcheck_readable -or -not $sample.postcheck_bytes_equal -or
               -not $sample.postcheck_mapping_equal -or -not $sample.postcheck_indices_equal){throw 'Real capture identity/postcheck differs'}
            $realIndices+=$sample.count
        }
        $realPackets+=$done.written
    }
    foreach($file in Get-CaptureFiles){$captureBefore[$file.FullName.Substring($CaptureRoot.Length+1)]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
}
$null=New-Item -ItemType Directory -Path $output
$captureBefore|ConvertTo-Json|Set-Content (Join-Path $output 'capture-sha256-before.json') -Encoding utf8
$modes=@('normal','nofreq','runs');if($CaptureRoot){$modes+='real'}
[ordered]@{kind='GPU immutable batch differential';planned_modes=$modes;capture_root=$CaptureRoot;
    performance_validated=$false;renderer_gpu_path_enabled=$false}|ConvertTo-Json -Depth 4|
    Set-Content (Join-Path $output 'test-plan.json') -Encoding utf8
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$video=Join-Path $root 'tools/ps3recomp/libs/video'
foreach($name in @('rsx_vertex_packet.c','rsx_vertex_packet.h','rsx_vertex_batch.c','rsx_vertex_batch.h','rsx_vertex_fetch.c')){
    Copy-Item -LiteralPath (Join-Path $video $name) -Destination $output
}
foreach($name in @('test-gpu-vertex-batch.cpp','gpu-packet-runner.h','vertex-packet-corpus.h','gpu-vertex-packet.hlsl','gpu-vertex-decode.hlsl')){
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot ('fixtures/'+$name)) -Destination $output
}
$commands=@();$objects=@()
foreach($name in @('rsx_vertex_packet','rsx_vertex_batch','rsx_vertex_fetch')){
    $object=Join-Path $output ($name+'.obj');$objects+=$object
    $arguments=@('/nologo','/TC','/std:c17','/O2','/Z7','/D_CRT_SECURE_NO_WARNINGS','/clang:-ffp-contract=off','/clang:-frounding-math',
        "/I$output","/I$video","/I$root/tools/ps3recomp/include",'/c',(Join-Path $output ($name+'.c')),"/Fo$object")
    $commands+=,(@($clang)+$arguments)
    ConvertTo-Json -InputObject (@($clang)+$arguments)|Set-Content (Join-Path $output ($name+'-command.json')) -Encoding utf8
    & $clang @arguments *> (Join-Path $output ($name+'-build.log'))
    if($LASTEXITCODE){Get-Content (Join-Path $output ($name+'-build.log')) -Tail 14;throw "GPU batch C compile failed: $name"}
}
$hostObject=Join-Path $output 'host.obj'
$arguments=@('/nologo','/TP','/std:c++17','/EHsc','/O2','/Z7','/D_CRT_SECURE_NO_WARNINGS','/clang:-ffp-contract=off','/clang:-frounding-math',
    "/I$output","/I$video","/I$root/tools/ps3recomp/include",'/c',(Join-Path $output 'test-gpu-vertex-batch.cpp'),"/Fo$hostObject")
$commands+=,(@($clang)+$arguments)
ConvertTo-Json -InputObject (@($clang)+$arguments)|Set-Content (Join-Path $output 'host-command.json') -Encoding utf8
& $clang @arguments *> (Join-Path $output 'host-build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'host-build.log') -Tail 18;throw 'GPU batch host compile failed'}
$exe=Join-Path $output 'gpu-vertex-batch-oracle.exe'
$arguments=@('/nologo',$hostObject)+$objects+@("/Fe$exe",'/link','/DEBUG','/INCREMENTAL:NO',
    ('/PDB:'+(Join-Path $output 'gpu-vertex-batch-oracle.pdb')),'d3d12.lib','dxgi.lib','d3dcompiler.lib')
$commands+=,(@($clang)+$arguments)
ConvertTo-Json -InputObject (@($clang)+$arguments)|Set-Content (Join-Path $output 'link-command.json') -Encoding utf8
[ordered]@{commands=$commands}|ConvertTo-Json -Depth 5|Set-Content (Join-Path $output 'commands.json') -Encoding utf8
& $clang --version *> (Join-Path $output 'compiler-version.log')
& $clang @arguments *> (Join-Path $output 'link.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'link.log') -Tail 14;throw 'GPU batch link failed'}
$results=@()
foreach($mode in $modes){
    [string[]]$arguments=@((Join-Path $output 'gpu-vertex-packet.hlsl'),(Join-Path $output $mode))
    if($mode -eq 'nofreq'){$arguments+='--nofreq'}
    if($mode -eq 'runs'){$arguments+='--runs'}
    if($mode -eq 'real'){$arguments+=@('--capture-root',$CaptureRoot)}
    if($Shared){$arguments+='--shared'}
    ConvertTo-Json -InputObject $arguments|Set-Content (Join-Path $output ($mode+'-args.json')) -Encoding utf8
    & $exe @arguments 1> (Join-Path $output ($mode+'.stdout.log')) 2> (Join-Path $output ($mode+'.stderr.log'))
    if($LASTEXITCODE){Get-Content (Join-Path $output ($mode+'.stderr.log')) -Tail 20;throw "GPU batch differential failed: $mode"}
    $result=Get-Content (Join-Path $output ($mode+'.stdout.log')) -Tail 1|ConvertFrom-Json
    if($result.nofreq -ne ($mode -eq 'nofreq') -or $result.real_capture -ne ($mode -eq 'real') -or
       $result.job_bit_differences -ne 0 -or $result.stream_bit_differences -ne 0 -or $result.guard_differences -ne 0 -or
       $result.debug_errors -ne 0 -or -not $result.debug_layer -or $result.software -or $result.negative_scenarios -ne 4 -or
       -not $result.invalid_remap_rejected -or -not $result.owned_source_mutation_test -or $result.valid_dispatches -ne 1 -or
       $result.unique_jobs -ge $result.index_references){throw 'GPU batch result coverage incomplete'}
    if($result.shared_layout -ne $Shared.IsPresent){throw 'GPU shared-mode identity differs'}
    if($Shared -and $mode -ne 'runs' -and (-not $result.shared_raw_bytes_saved -or -not $result.shared_callbacks_saved)){throw 'GPU did not exercise merged sources'}
    if($mode -eq 'real'){
        if($result.packets -ne $realPackets -or $result.index_references -ne $realIndices){throw 'Real capture batch count differs'}
    }elseif($mode -eq 'runs'){
        if($result.packets -ne 12 -or $result.continuation_runs -ne 4 -or $result.indexed_draw_plan_count -ne 4 -or
           $result.index_references -ne 3072 -or $result.unique_jobs -ne 1024){throw 'GPU continuation coverage incomplete'}
    }elseif($result.packets -lt 400 -or $result.index_references -lt 10000){throw 'Synthetic GPU batch coverage too small'}
    $results+=$result;$result|ConvertTo-Json -Compress
}
$unchanged=$true
if($CaptureRoot){
    $after=@(Get-CaptureFiles)
    if($after.Count -ne $captureBefore.Count){$unchanged=$false}
    foreach($name in $captureBefore.Keys){$path=Join-Path $CaptureRoot $name
        if(-not(Test-Path -LiteralPath $path) -or $captureBefore[$name] -ne (Get-FileHash -LiteralPath $path).Hash.ToLowerInvariant()){$unchanged=$false}}
}
$hashes=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $output -Recurse -File){$hashes[$file.FullName.Substring($output.Length+1)]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
[ordered]@{results=$results;sha256=$hashes;capture_unchanged=$unchanged;state='correctness_passed_performance_pending';
    renderer_gpu_path_enabled=$false;synchronization_proven=$false;performance_validated=$false;
    limitations='Offline snapshots from different draws/frames/scenes; consolidation and job counts are not measured gameplay speedups.'}|
    ConvertTo-Json -Depth 6|Set-Content (Join-Path $output 'report.json') -Encoding utf8
if(-not $unchanged){throw 'Capture evidence changed during batch replay'}
