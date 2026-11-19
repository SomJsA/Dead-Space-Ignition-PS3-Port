param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Evidence must stay in artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing snapshot copy evidence is preserved'}
$null=New-Item -ItemType Directory -Path $output
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
foreach($name in @('rsx_vertex_snapshot_copy.c','rsx_vertex_snapshot_copy.h')){Copy-Item -LiteralPath ('tools/ps3recomp/libs/video/'+$name) -Destination $output}
Copy-Item -LiteralPath scripts/fixtures/test-vertex-snapshot-copy.c -Destination $output
$producer='tools/ps3recomp/libs/video/rsx_d3d12_vertex_producer.inc'
$text=Get-Content -LiteralPath $producer -Raw
$begin=$text.IndexOf('if(good)for(u32 left=count;left;--left)')
$end=$text.IndexOf("`n    u32 mode;",$begin)
if($begin -lt 0 -or $end -le $begin){throw 'Actual renderer index loop boundaries changed; inspect before extracting'}
$loop=$text.Substring($begin,$end-$begin)
('static int actual_index_loop(u32* refs,u32 count,int sixteen) {'+"`n"+
    'int good=1;const u32 stride=sixteen?2:4;'+"`n"+$loop+"`nreturn good;}`n")|
    Set-Content (Join-Path $output 'actual-index-loop.inc') -Encoding utf8
[ordered]@{source=$producer;sha256=(Get-FileHash -LiteralPath $producer).Hash.ToLowerInvariant();
    scope='Exact actual renderer in-place BE16/BE32 decode loop, compared with independent forward decode; not a concurrent VM ownership test'}|
    ConvertTo-Json|Set-Content (Join-Path $output 'index-loop-source.json') -Encoding utf8
$exe=Join-Path $output 'snapshot-copy-test.exe';$pdb=Join-Path $output 'snapshot-copy-test.pdb'
$compile=@('/nologo','/TC','/std:c17','/O2','/Z7',"/I$output",('/Fo'+$output+'/'),"/Fe$exe",
    (Join-Path $output 'test-vertex-snapshot-copy.c'),(Join-Path $output 'rsx_vertex_snapshot_copy.c'),
    '/link','/DEBUG','/INCREMENTAL:NO',('/PDB:'+$pdb))
ConvertTo-Json -InputObject (@($clang)+$compile)|Set-Content (Join-Path $output 'compile-command.json') -Encoding utf8
& $clang @compile *> (Join-Path $output 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'build.log') -Tail 15;throw 'Native snapshot copy test did not compile'}
& $exe 1> (Join-Path $output 'stdout.log') 2> (Join-Path $output 'stderr.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'stderr.log') -Tail 10;throw 'Native snapshot safety test failed'}
$result=Get-Content (Join-Path $output 'stdout.log') -Tail 1|ConvertFrom-Json
if($result.valid_copies -ne 4096 -or -not $result.guard_preserved -or -not $result.reserved_stays_uncommitted -or $result.vectored_faults -or
    $result.actual_index_loop_cases -ne 512 -or $result.wide_index_rejections -ne 3 -or -not $result.index16_and_32_checked){throw 'Snapshot safety coverage incomplete'}
$hashes=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $output -File){$hashes[$file.Name]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
[ordered]@{result=$result;sha256=$hashes;performance_validated=$false}|ConvertTo-Json -Depth 4|Set-Content (Join-Path $output 'report.json') -Encoding utf8
$result|ConvertTo-Json -Compress
