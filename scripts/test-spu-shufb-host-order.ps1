param([switch]$CodegenOnly)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
(Get-Process -Id $PID).PriorityClass='BelowNormal'
if(Get-Process DSIgnitionProbe -ErrorAction SilentlyContinue){throw 'Keep CPU correctness builds separate from gameplay timing'}
$output=Join-Path $root 'artifacts/shufb-host-order-experiment-20261105'
$null=New-Item -ItemType Directory -Force -Path $output
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$sdk=Join-Path $root 'tools/ps3recomp'
if(-not $CodegenOnly){foreach($production in 0..1){foreach($mode in @('Od','O2')){
 $label="$mode-path$production"
 $exe=Join-Path $output "test-shufb-$label.exe"
 $defines=@()
 if($production){$defines+=@('/DSPU_SHUFB_HOST_ORDER=1')}
 & $clang /nologo /TC /std:c17 /arch:AVX2 /D_CRT_SECURE_NO_WARNINGS @defines "/$mode" "/I$sdk/include" "/I$sdk/runtime/spu" (Join-Path $PSScriptRoot 'fixtures/test-spu-shufb-host-order.c') "/Fe:$exe" "/Fo:$output/test-$label.obj" 2>&1 | Set-Content (Join-Path $output "compile-$label.log")
 if($LASTEXITCODE){Get-Content (Join-Path $output "compile-$label.log") -Tail 14;throw 'SHUFB correctness fixture compilation failed'}
 & $exe 2>&1 | Tee-Object -FilePath (Join-Path $output "test-$label.log")
 if($LASTEXITCODE){throw 'SHUFB host-order equivalence failed'}
}}}
$objdump=Join-Path (Split-Path -Parent $clang) 'llvm-objdump.exe'
foreach($production in 0..1){
 $obj=Join-Path $output "codegen-path$production.obj"
 $defines=@()
 if($production){$defines+=@('/DSPU_SHUFB_HOST_ORDER=1')}
 & $clang /nologo /c /TC /std:c17 /arch:AVX2 /O2 /clang:-finline-functions /D_CRT_SECURE_NO_WARNINGS @defines "/I$sdk/include" "/I$sdk/runtime/spu" (Join-Path $PSScriptRoot 'fixtures/probe-spu-shufb-codegen.c') "/Fo:$obj" 2>&1 | Set-Content (Join-Path $output "codegen-build-$production.log")
 if($LASTEXITCODE){throw 'SHUFB instruction probe compilation failed'}
 & $objdump -d --no-show-raw-insn --disassemble-symbols=shufb_probe $obj | Set-Content (Join-Path $output "codegen-path$production.asm")
 if($LASTEXITCODE){throw 'SHUFB instruction probe disassembly failed'}
}
