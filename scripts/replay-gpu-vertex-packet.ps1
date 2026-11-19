param([Parameter(Mandatory)][string]$CaptureDirectory,[Parameter(Mandatory)][string]$OutputDirectory,
    [switch]$ExpectDifferences,[switch]$SyntheticCapture)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory);$capture=[IO.Path]::GetFullPath($CaptureDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
foreach($path in @($output,$capture)){if(-not $path.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Replay evidence must stay in artifacts'}}
if(Test-Path -LiteralPath $output){throw 'Existing replay evidence is preserved'}
$done=Get-Content -LiteralPath (Join-Path $capture 'capture.done.json') -Raw|ConvertFrom-Json
$metadata=@(Get-ChildItem -LiteralPath $capture -Filter 'draw-*.json'|ForEach-Object {Get-Content -LiteralPath $_.FullName -Raw|ConvertFrom-Json})
$complete=@(Get-ChildItem -LiteralPath $capture -Filter '*.complete')
if($done.written -ne $complete.Count -or $done.written -lt 1 -or $metadata.Count -ne $done.attempts){throw 'Capture completion accounting is inconsistent'}
$accepted=@($metadata|Where-Object {$_.status -eq 0 -and $_.files_written})
if($accepted.Count -ne $done.written){throw 'Capture payload accounting is inconsistent'}
$changed=@($accepted|Where-Object {-not $_.postcheck_performed -or -not $_.postcheck_readable -or
    -not $_.postcheck_bytes_equal -or -not $_.postcheck_mapping_equal -or -not $_.postcheck_indices_equal})
if($ExpectDifferences -and -not $SyntheticCapture){throw 'Expected differences are allowed only for an explicit synthetic negative test'}
if(-not $SyntheticCapture){
    $arm=Get-Content -LiteralPath ($capture+'.trigger') -Raw|ConvertFrom-Json
    if($arm.kind -ne 'gameplay packet capture arm' -or $arm.speed -ne 1){throw 'Live capture requires a 1x gameplay arm manifest'}
    foreach($sample in $accepted){
        if($sample.pid -ne $arm.pid -or $sample.render_width -ne $arm.render_width -or $sample.render_height -ne $arm.render_height){throw 'Live capture differs from armed PID/render size'}
    }
}
$null=New-Item -ItemType Directory -Path $output
$before=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $capture -File){$before[$file.Name]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
$before|ConvertTo-Json|Set-Content (Join-Path $output 'capture-sha256-before.json') -Encoding utf8
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
foreach($name in @('replay-gpu-vertex-packet.cpp','gpu-packet-runner.h','gpu-vertex-packet.hlsl','gpu-vertex-decode.hlsl')){
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot ('fixtures/'+$name)) -Destination $output
}
Copy-Item -LiteralPath (Join-Path $root 'tools/ps3recomp/libs/video/rsx_vertex_packet.h') -Destination $output
$exe=Join-Path $output 'gpu-packet-replay.exe'
$compile=@('/nologo','/TP','/std:c++17','/EHsc','/O2','/Z7',"/I$output",
    "/I$root/tools/ps3recomp/libs/video","/I$root/tools/ps3recomp/include",
    (Join-Path $output 'replay-gpu-vertex-packet.cpp'),('/Fo'+(Join-Path $output 'replay.obj')),"/Fe$exe",
    '/link','/DEBUG','/INCREMENTAL:NO',('/PDB:'+(Join-Path $output 'gpu-packet-replay.pdb')),'d3d12.lib','dxgi.lib','d3dcompiler.lib')
ConvertTo-Json -InputObject (@($clang)+$compile)|Set-Content (Join-Path $output 'compile-command.json') -Encoding utf8
& $clang --version *> (Join-Path $output 'compiler-version.log')
& $clang @compile *> (Join-Path $output 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'build.log') -Tail 18;throw 'GPU replay build failed'}
$arguments=@((Join-Path $output 'gpu-vertex-packet.hlsl'),$capture,(Join-Path $output 'replay'))
ConvertTo-Json -InputObject $arguments|Set-Content (Join-Path $output 'replay-args.json') -Encoding utf8
& $exe @arguments 1> (Join-Path $output 'replay.stdout.log') 2> (Join-Path $output 'replay.stderr.log')
$code=$LASTEXITCODE
$result=Get-Content -LiteralPath (Join-Path $output 'replay.stdout.log') -Tail 1|ConvertFrom-Json
$valid=$code -eq [int][bool]$ExpectDifferences -and ($result.bit_differences -gt 0) -eq [bool]$ExpectDifferences -and
    $result.guard_differences -eq 0 -and $result.failure_mask -eq 0 -and $result.debug_errors -eq 0 -and
    $result.debug_layer -and -not $result.software -and $result.draws -eq $done.written -and
    (($changed.Count -gt 0) -eq [bool]$ExpectDifferences)
$unchanged=$true
if(@(Get-ChildItem -LiteralPath $capture -File).Count -ne $before.Count){$unchanged=$false}
foreach($name in $before.Keys){
    $path=Join-Path $capture $name
    if(-not(Test-Path -LiteralPath $path) -or $before[$name] -ne (Get-FileHash -LiteralPath $path).Hash.ToLowerInvariant()){$unchanged=$false}
}
$hashes=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $output -File -Recurse){$hashes[$file.FullName.Substring($output.Length+1)]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
[ordered]@{capture=$capture;synthetic_capture=[bool]$SyntheticCapture;expected_differences=[bool]$ExpectDifferences;
    child_exit_code=$code;result=$result;changed_postchecks=$changed.Count;capture_unchanged=$unchanged;
    checks_passed=($valid -and $unchanged);sha256=$hashes;performance_validated=$false;
    synchronization_proven=$false;renderer_gpu_path_enabled=$false}|
    ConvertTo-Json -Depth 6|Set-Content (Join-Path $output 'report.json') -Encoding utf8
$result|ConvertTo-Json -Compress
if(-not $valid -or -not $unchanged){throw 'GPU replay validation failed; all evidence retained'}
