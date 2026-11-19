param([ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='spu-x86-float-scope-20261103')
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
$sdk=Join-Path $root tools/ps3recomp
$spu=Join-Path $sdk runtime/spu
$folder=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $folder){throw 'Existing scope evidence preserved'}
$null=New-Item -ItemType Directory -Path $folder
$null=New-Item -ItemType Directory -Path (Join-Path $folder obj)
$vs=& 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe' -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
& (Join-Path $vs.Trim() 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$compiler='C:/Users/somjs/AppData/Local/Programs/LLVM/bin/clang-cl.exe'
$exe=Join-Path $folder scope.exe
$compile=@('/nologo','/O2','/Ob1','/Gy','/UNDEBUG','/std:c17','/D_CRT_SECURE_NO_WARNINGS','/DSPU_X86_FLOAT_RZ=1','/clang:-mavx2','/clang:-mfma','/clang:-ffp-contract=off','/clang:-fno-strict-aliasing','/clang:-fwrapv',('/Fo'+(Join-Path $folder obj)+'/'),('/Fe'+$exe))
foreach($include in @((Join-Path $sdk include),$spu,(Join-Path $spu tests),(Join-Path $sdk runtime/platform))){$compile+=('/I'+$include)}
$compile+=Join-Path $PSScriptRoot fixtures/test-spu-x86-float-scope.c
foreach($unit in @('spu_channels','spu_drain','spu_lockstep','spu_coherency','spu_workload','spurs_policy','spurs_job','spu_tsp_weak','spu_vm_pagemap','spurs_policy_blob_weak','spu_interp')){$compile+=Join-Path $spu ($unit+'.c')}
$compile+=@((Join-Path $sdk runtime/platform/guest_clock.c),(Join-Path $sdk runtime/platform/win32_compat.c),'/link','/OPT:REF','Synchronization.lib')
$compile|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $folder compile-command.json) -Encoding utf8
& $compiler @compile *> (Join-Path $folder build.log)
if($LASTEXITCODE){Get-Content (Join-Path $folder build.log) -Tail 16;throw 'Scope fixture build failed'}
$saved=@{}
foreach($item in Get-ChildItem Env:|Where-Object {$_.Name -match '^(SPU_|SPURS_|YDKJ_|LBP_|GH3_)'}){$saved[$item.Name]=$item.Value}
$rows=@()
try{
 foreach($key in $saved.Keys){Set-NativeProcessEnvironment $key $null}
 foreach($mode in @('0','1')){
  $env:SPU_FLOAT_RZ=$mode
  $stdout=Join-Path $folder ('mode-'+$mode+'.stdout.log');$stderr=Join-Path $folder ('mode-'+$mode+'.stderr.log')
  $owned=Start-Process -FilePath $exe -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
  if(-not $owned.WaitForExit(15000)){$owned.Kill();$null=$owned.WaitForExit(5000);throw 'Own scope fixture timed out'}
  if($owned.ExitCode){Get-Content -LiteralPath $stderr -Tail 10;throw ('Scope fixture failed for mode '+$mode)}
  $line=Get-Content -LiteralPath $stdout -Raw
  if($line -notmatch ('PASS checks=([0-9]+) enabled='+$mode+' .*host_state_restored=1')){throw 'Scope fixture did not confirm required mode/state checks'}
  $rows+=@{mode=$mode;checks=[int]$Matches[1];exit_code=$owned.ExitCode;stdout=$stdout;stderr=$stderr}
 }
}finally{
 Remove-Item Env:SPU_FLOAT_RZ -ErrorAction SilentlyContinue
 foreach($key in $saved.Keys){Set-NativeProcessEnvironment $key $saved[$key]}
}
@{kind='Actual x86 SPU scope: caller modes, return/halt/nesting, constant rounding, doubles and independent threads';executable_sha256=(Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant();cases=$rows}|ConvertTo-Json -Depth 6|Set-Content -LiteralPath (Join-Path $folder report.json) -Encoding utf8
$rows|ConvertTo-Json -Compress
