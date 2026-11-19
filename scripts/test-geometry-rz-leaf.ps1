param(
 [Parameter(Mandatory=$true)][string]$ReplayBuild,
 [Parameter(Mandatory=$true)][string]$OutputDirectory,
 [ValidateSet('Od','O2','O3')][string[]]$OptimizationLevels=@('Od','O2')
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
(Get-Process -Id $PID).PriorityClass='BelowNormal'
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Keep CPU correctness tests separate from gameplay'}
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Existing correctness evidence is preserved'}
$build=Get-Content (Join-Path $ReplayBuild 'report.json') -Raw | ConvertFrom-Json
if(-not $build.leaf_rz_hoist -or -not $build.scoped_float_rz -or $build.cpu_target -ne 'avx2'){throw 'Expected an explicit RZ leaf prototype build'}
$command=Get-Content (Join-Path $ReplayBuild 'compile-command.json') -Raw | ConvertFrom-Json
$generatedSource=@($command | Where-Object {$_ -like '*spu_recomp.c'})
if($generatedSource.Count -ne 1 -or (Get-FileHash $generatedSource[0]).Hash.ToLowerInvariant() -cne $build.generation.generated_sha256){throw 'Prototype source identity changed'}
$helper=Join-Path (Split-Path $generatedSource[0]) 'geometry-leaf-rz-known-active.h'
if((Get-FileHash $helper).Hash.ToLowerInvariant() -cne $build.generation.rz_leaf_prototype.known_active_header_sha256){throw 'Prototype helper header changed'}
$null=New-Item -ItemType Directory -Path $output
$null=New-Item -ItemType Directory -Path (Join-Path $output obj)
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$sdk=Join-Path $root 'tools/ps3recomp'
if((Get-FileHash (Join-Path $sdk 'runtime/spu/spu_helpers.h')).Hash.ToLowerInvariant() -cne $build.helper_sha256){throw 'SDK helper changed after the replay build'}
$rows=@()
foreach($mode in $OptimizationLevels){
 $exe=Join-Path $output "numeric-$mode.exe"
 $optimization=if($mode -eq 'O3'){@('/O2','/clang:-O3')}else{@("/$mode")}
 $args=@('/nologo','/TC','/std:c17')+$optimization+@('/Z7','/DSPU_X86_FLOAT_RZ=1','/clang:-mavx2','/clang:-mfma','/clang:-ffp-contract=off',('/I'+(Split-Path $helper)),('/I'+(Join-Path $sdk include)),('/I'+(Join-Path $sdk runtime/spu)),('/Fe'+$exe),('/Fo'+(Join-Path $output "numeric-$mode.obj")),(Join-Path $PSScriptRoot 'fixtures/test-geometry-rz-known-active.c'),'/link','/DEBUG','/INCREMENTAL:NO',('/PDB:'+(Join-Path $output "numeric-$mode.pdb")))
 $args | ConvertTo-Json | Set-Content (Join-Path $output "numeric-$mode-command.json")
 if($mode -eq 'O3'){
  & $clang '-###' @args *> (Join-Path $output "numeric-$mode-driver.log")
  if($LASTEXITCODE){throw 'Numeric compiler frontend inspection failed'}
  $frontends=@(Get-Content (Join-Path $output "numeric-$mode-driver.log")|Where-Object {$_ -match '"-cc1"'})
  if(-not $frontends.Count){throw 'Numeric compiler frontend absent'}
  foreach($line in $frontends){$levels=@([regex]::Matches($line,'"(-O[0-3sz])"')|ForEach-Object {$_.Groups[1].Value});if(-not $levels.Count -or $levels[-1] -ne '-O3'){throw 'Expected actual O3 numeric frontend'}}
 }
 & $clang @args *> (Join-Path $output "numeric-$mode-compile.log")
 if($LASTEXITCODE){throw "Numeric $mode build failed"}
 & $exe *> (Join-Path $output "numeric-$mode-result.json")
 if($LASTEXITCODE){throw "Numeric $mode equality failed"}
 $rows+=Get-Content (Join-Path $output "numeric-$mode-result.json") -Raw | ConvertFrom-Json
}
$exe=Join-Path $output 'native-guards.exe'
$args=@($command | ForEach-Object {
 if($_ -like '/Fo*'){('/Fo'+(Join-Path $output obj)+'/')}
 elseif($_ -like '/Fe*'){('/Fe'+$exe)}
 elseif($_ -match '[\\/]fixtures[\\/]replay-geometry-(?:cost|caller)\.c$') {Join-Path $PSScriptRoot 'fixtures/test-geometry-rz-leaf.c'}
 else {$_}
})
$args=@('/DDSIGN_GEOMETRY_RZ_HOIST_TEST=1')+$args
$args=@($args|ForEach-Object {if($_ -like '/PDB:*'){('/PDB:'+(Join-Path $output 'native-guards.pdb'))}else{$_}})
if(@($args | Where-Object {$_ -match '[\\/]test-geometry-rz-leaf\.c$'}).Count -ne 1){throw 'The native guard driver was not selected'}
$args | ConvertTo-Json | Set-Content (Join-Path $output 'native-command.json')
& $clang @args *> (Join-Path $output 'native-compile.log')
if($LASTEXITCODE){throw 'Native guard test build failed'}
$saved=@{}
foreach($item in Get-ChildItem Env: | Where-Object {$_.Name -match '^(SPU_|SPURS_|DSIGN_|YDKJ_|LBP_|GH3_)'}){$saved[$item.Name]=$item.Value}
try{
 foreach($key in $saved.Keys){[Environment]::SetEnvironmentVariable($key,$null,'Process')}
 $env:SPU_FLOAT_RZ='1'
 $env:DSIGN_GEOMETRY_LEAF='4'
 $arguments=@(('"'+(Join-Path $root 'artifacts/geometry-caller-8770-native-01')+'"'),('"'+(Join-Path $root 'artifacts/geometry-leaf-8318-native-01')+'"'))
 $process=Start-Process -FilePath $exe -ArgumentList $arguments -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $output 'native-stdout.jsonl') -RedirectStandardError (Join-Path $output 'native-stderr.log')
 if(-not $process.WaitForExit(15000)){$process.Kill();throw 'Own native guard test exceeded its watchdog'}
 if($process.ExitCode){throw 'Native guard full-state equality failed'}
}finally{
 foreach($item in @(Get-ChildItem Env: | Where-Object {$_.Name -match '^(SPU_|SPURS_|DSIGN_|YDKJ_|LBP_|GH3_)'})){[Environment]::SetEnvironmentVariable($item.Name,$null,'Process')}
 foreach($key in $saved.Keys){[Environment]::SetEnvironmentVariable($key,$saved[$key],'Process')}
}
$native=@(Get-Content (Join-Path $output 'native-stdout.jsonl') | ForEach-Object {$_ | ConvertFrom-Json})
if($native.Count -ne 2 -or $native[1].leaf_full_context_comparisons -ne 80 -or $native[1].failures){throw 'Expected all native guard and scope cases'}
@{numeric=$rows;native=$native;prototype_sha256=$build.generation.generated_sha256;helper_sha256=$build.helper_sha256;production_modified=$false} | ConvertTo-Json -Depth 8 | Set-Content (Join-Path $output 'report.json')
@{numeric_checks=($rows | Measure-Object exact_and_dynamic_checks -Sum).Sum;native_comparisons=$native[1].leaf_full_context_comparisons;failures=0} | ConvertTo-Json -Compress
