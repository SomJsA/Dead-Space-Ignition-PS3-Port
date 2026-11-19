param([ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='native-environment-20261102')
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot;$out=Join-Path $root ('artifacts/'+$Name)
if(Test-Path -LiteralPath $out){throw 'Existing evidence is preserved'}
$null=New-Item -ItemType Directory -Path $out
$vs=& 'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe' -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
& (Join-Path $vs.Trim() 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$cache=Get-Content (Join-Path $root 'port/ds-ignition/build-release-probe/CMakeCache.txt') | Where-Object {$_ -match '^CMAKE_C_COMPILER:[^=]+='} | Select-Object -First 1
$compiler=($cache -split '=',2)[1];$exe=Join-Path $out 'probe_env_presence.exe'
& $compiler /nologo /O2 (Join-Path $PSScriptRoot 'fixtures/probe_env_presence.c') ('/Fo'+(Join-Path $out 'test.obj')) ('/Fe'+$exe) *> (Join-Path $out 'build.log')
if($LASTEXITCODE){throw 'Environment fixture failed to compile'}
$key='IGNITION_ENV_FIXTURE';$previous=[Environment]::GetEnvironmentVariable($key,'Process')
try {
 [Environment]::SetEnvironmentVariable($key,$null,'Process')
 & $exe $key 1 '' *> (Join-Path $out 'old-null-binding.log')
 $reproduced=$LASTEXITCODE -eq 0
 foreach($case in @(@{value=$null;present=0;text=''},@{value='';present=1;text=''},@{value='value';present=1;text='value'},@{value=$null;present=0;text=''})){
  Set-NativeProcessEnvironment $key $case.value
  & $exe $key $case.present $case.text >> (Join-Path $out 'fixed.log')
  if($LASTEXITCODE){throw 'Native environment presence differs'}
 }
 [ordered]@{old_null_binding_reproduced=$reproduced;fixed_native_cases=4} | ConvertTo-Json | Set-Content (Join-Path $out 'report.json')
 Get-Content (Join-Path $out 'report.json')
}finally{Set-NativeProcessEnvironment $key $previous}
