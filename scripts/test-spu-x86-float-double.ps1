param([ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='spu-x86-float-double-20261103')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$sdk=Join-Path $root tools/ps3recomp
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing double oracle preserved'}
$null=New-Item -ItemType Directory -Path $folder
$vs=& 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe' -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
& (Join-Path $vs.Trim() 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$compiler='C:/Users/somjs/AppData/Local/Programs/LLVM/bin/clang-cl.exe'
$source=Join-Path $PSScriptRoot fixtures/test-spu-x86-float-double.c
$exe=Join-Path $folder double.exe
$compile=@('/nologo','/O2','/std:c17','/DSPU_X86_FLOAT_RZ=1','/clang:-mavx2','/clang:-mfma','/clang:-ffp-contract=off',('/I'+(Join-Path $sdk include)),('/I'+(Join-Path $sdk runtime/spu)),('/Fo'+(Join-Path $folder fixture.obj)),('/Fe'+$exe),$source)
$compile|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $folder compile-command.json) -Encoding utf8
& $compiler @compile *> (Join-Path $folder build.log)
if($LASTEXITCODE){Get-Content (Join-Path $folder build.log) -Tail 12;throw 'Double isolation fixture build failed'}
$stdout=Join-Path $folder stdout.log;$stderr=Join-Path $folder stderr.log
$owned=Start-Process -FilePath $exe -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
if(-not $owned.WaitForExit(45000)){$owned.Kill();$null=$owned.WaitForExit(5000);throw 'Own double fixture timed out'}
if($owned.ExitCode){Get-Content -LiteralPath $stderr -Tail 10;throw 'Double RN/state isolation fixture failed'}
$line=Get-Content -LiteralPath $stdout -Raw
if($line -notmatch 'vectors=4000000 operations=52000000 mismatches=0 directed_frds=2'){throw 'Insufficient double/state evidence'}
@{kind='Existing RN double behavior versus x86 scoped RZ;13 operations and sticky/control restoration';vectors=4000000;operations=52000000;mismatches=0;directed_frds=2;executable_sha256=(Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant();source_sha256=(Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant();stdout=$stdout;stderr=$stderr}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $folder report.json) -Encoding utf8
$line.Trim()
