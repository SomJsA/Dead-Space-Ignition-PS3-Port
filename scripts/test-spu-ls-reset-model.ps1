param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'LS model evidence must stay in artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing LS model evidence is preserved'}
$null=New-Item -ItemType Directory -Path $output
$sdk=Join-Path $root 'tools/ps3recomp';$sources=@('runtime/spu/spu_context.h','include/ps3emu/ps3types.h','include/ps3emu/log_first.h')
foreach($file in $sources){$to=Join-Path $output ('sdk/'+$file);$null=New-Item -ItemType Directory -Force -Path (Split-Path -Parent $to);Copy-Item -LiteralPath (Join-Path $sdk $file) -Destination $to}
Copy-Item -LiteralPath scripts/fixtures/test-spu-ls-reset-model.c -Destination $output
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe';$exe=Join-Path $output 'spu-ls-reset-model.exe'
$arguments=@('/nologo','/TC','/std:c17','/O2','/Z7','/D_CRT_SECURE_NO_WARNINGS',('/I'+$output+'/sdk/runtime/spu'),
    (Join-Path $output 'test-spu-ls-reset-model.c'),('/Fo'+$output+'/model.obj'),('/Fe'+$exe),'/link','/DEBUG','/INCREMENTAL:NO',
    ('/PDB:'+$output+'/spu-ls-reset-model.pdb'),'kernel32.lib','psapi.lib')
ConvertTo-Json -InputObject (@($clang)+$arguments)|Set-Content (Join-Path $output 'compile-command.json') -Encoding utf8
& $clang @arguments *> (Join-Path $output 'build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'build.log') -Tail 12;throw 'LS model compilation failed'}
& $exe 1> (Join-Path $output 'stdout.jsonl') 2> (Join-Path $output 'stderr.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'stderr.log') -Tail 8;throw 'LS model correctness failed'}
$rows=@(Get-Content (Join-Path $output 'stdout.jsonl')|ForEach-Object {$_|ConvertFrom-Json})
if($rows.Count -ne 13 -or -not $rows[0].correctness -or -not $rows[0].full_ls_and_arch_state -or -not $rows[0].previous_snapshot_lifetime){throw 'LS model coverage incomplete'}
$hashes=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $output -Recurse -File){$hashes[$file.FullName.Substring($output.Length+1)]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
[ordered]@{state='mechanism_model_correctness_passed_performance_unvalidated';correctness=$rows[0];timings=@($rows|Select-Object -Skip 1);sha256=$hashes;
    production_spurs_changed=$false;performance_validated=$false;limitations=@('Deterministic staging/reset/snapshot model; no SPURS/MFC or geometry execution.',
    'Two footprints and forward/reverse orders; timings and page faults do not establish whole-game FPS or old regression causality.') }|
    ConvertTo-Json -Depth 6|Set-Content (Join-Path $output 'report.json') -Encoding utf8
$rows[0]|ConvertTo-Json -Compress
