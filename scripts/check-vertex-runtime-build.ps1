param([Parameter(Mandatory)][ValidatePattern('^build-vertex-[a-z0-9-]+$')][string]$BuildName,
    [Parameter(Mandatory)][string]$OutputDirectory,
    [ValidateSet('ON','OFF','Any')][string]$ExpectedVertexCompute='Any')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$project=Join-Path $root 'port/ds-ignition';$build=Join-Path $project $BuildName
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Build evidence must stay inside artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing runtime build evidence is preserved'}
$cacheFile=Join-Path $build 'CMakeCache.txt'
if(-not(Test-Path -LiteralPath $cacheFile)){throw 'Use an existing isolated vertex research build'}
$cache=@{}
foreach($line in Get-Content -LiteralPath $cacheFile){if($line -match '^([A-Za-z0-9_]+):[^=]+=(.*)$'){$cache[$Matches[1]]=$Matches[2]}}
if($cache.CMAKE_HOME_DIRECTORY.Replace('\','/') -ne $project.Replace('\','/')){throw 'CMake cache belongs to another source project'}
$null=New-Item -ItemType Directory -Path $output
Copy-Item -LiteralPath $cacheFile -Destination (Join-Path $output 'CMakeCache-before.txt')
$executable=Join-Path $build 'DSIgnitionProbe.exe'
$before=if(Test-Path -LiteralPath $executable){(Get-FileHash -LiteralPath $executable).Hash.ToLowerInvariant()}else{$null}
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$cmake=$cache.CMAKE_COMMAND
$configure=@('-S',$project,'-B',$build,'-G','Ninja')
$compile=@('--build',$build,'--target','ps3recomp_runtime','--parallel','4')
[ordered]@{configure=@($cmake)+$configure;build=@($cmake)+$compile;scope='Runtime static library only; no guest executable relink'}|
    ConvertTo-Json -Depth 4|Set-Content (Join-Path $output 'commands.json') -Encoding utf8
& $cmake @configure *> (Join-Path $output 'configure.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'configure.log') -Tail 18;throw 'Runtime project reconfigure failed'}
& $cmake @compile *> (Join-Path $output 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'build.log') -Tail 22;throw 'Project runtime compile failed'}
$after=if(Test-Path -LiteralPath $executable){(Get-FileHash -LiteralPath $executable).Hash.ToLowerInvariant()}else{$null}
if($before -ne $after){throw 'Runtime-only build unexpectedly changed the isolated game executable'}
Copy-Item -LiteralPath $cacheFile -Destination (Join-Path $output 'CMakeCache-after.txt')
$vertexOption=(Select-String -LiteralPath $cacheFile -Pattern '^PORT_RSX_VERTEX_COMPUTE:BOOL=(.*)$').Matches.Groups[1].Value
if($ExpectedVertexCompute -ne 'Any' -and $vertexOption -ne $ExpectedVertexCompute){throw 'Vertex compute option differs from the expected runtime build'}
$library=Join-Path $build 'ps3recomp_sdk/ps3recomp_runtime.lib'
if(-not(Test-Path -LiteralPath $library)){throw 'Expected project runtime archive is missing'}
$files=[ordered]@{}
$frozen=Join-Path $output 'frozen-runtime';$null=New-Item -ItemType Directory -Path $frozen
foreach($name in @('rsx_vertex_packet.c','rsx_vertex_batch.c','rsx_vertex_decode.c','rsx_d3d12_vertex_compute.c','rsx_vertex_snapshot_copy.c')){
    $object=Join-Path $build ('ps3recomp_sdk/CMakeFiles/ps3recomp_runtime.dir/libs/video/'+$name+'.obj')
    if(-not(Test-Path -LiteralPath $object)){throw "New native runtime object missing: $name"}
    $copy=Join-Path $frozen ($name+'.obj');Copy-Item -LiteralPath $object -Destination $copy
    $hash=(Get-FileHash -LiteralPath $object).Hash.ToLowerInvariant()
    if((Get-FileHash -LiteralPath $copy).Hash.ToLowerInvariant() -ne $hash){throw 'Frozen object identity differs'}
    $files[$name]=[ordered]@{path=$object;frozen=$copy;sha256=$hash}
}
$libCopy=Join-Path $frozen 'ps3recomp_runtime.lib';Copy-Item -LiteralPath $library -Destination $libCopy
$libHash=(Get-FileHash -LiteralPath $library).Hash.ToLowerInvariant()
if((Get-FileHash -LiteralPath $libCopy).Hash.ToLowerInvariant() -ne $libHash){throw 'Frozen library identity differs'}
[ordered]@{runtime_library=$library;frozen_library=$libCopy;runtime_library_sha256=$libHash;objects=$files;
    vertex_compute_option=$vertexOption;executable_unchanged=$true;executable_sha256=$after;performance_validated=$false}|
    ConvertTo-Json -Depth 5|Set-Content (Join-Path $output 'report.json') -Encoding utf8
Write-Output 'Native packet batch, CPU fallback and D3D12 executor compiled in the actual project runtime; game EXE unchanged.'
