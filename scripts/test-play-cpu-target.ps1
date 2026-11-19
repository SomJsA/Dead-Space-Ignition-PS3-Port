# Integration test of launcher guards with .NET's AVX-512 exposure disabled.
# No game is launched. This is not CPU emulation or target-hardware testing.
param([ValidatePattern('^[A-Za-z0-9_-]+$')][string]$EvidenceName='avx2-preview-cpu-guard-20261103')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$output=Join-Path $root ('artifacts/'+$EvidenceName+'.json')
if(Test-Path -LiteralPath $output){throw 'Existing CPU guard evidence is preserved'}
$shell=(Get-Process -Id $PID).Path
$play=(Join-Path $root 'scripts/play-optimized.ps1').Replace("'","''")
$rows=@()
foreach($release in @('optimized-play-release-avx2-preview-v1-20261103','optimized-play-release-shader-preview-v5-20261103')){
 $body=@'
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
if([System.Runtime.Intrinsics.X86.Avx512F]::IsSupported -or [System.Runtime.Intrinsics.X86.Avx512Vbmi]::IsSupported){throw 'CLR mask did not disable AVX-512; this test is invalid'}
if(-not [System.Runtime.Intrinsics.X86.Avx2]::IsSupported -or -not [System.Runtime.Intrinsics.X86.Fma]::IsSupported){throw 'CLR mask lost AVX2/FMA; this test is invalid'}
& '__PLAY__' -PrepareOnly -ReleaseName '__RELEASE__'
'@
 $body=$body.Replace('__PLAY__',$play).Replace('__RELEASE__',$release)
 $start=[Diagnostics.ProcessStartInfo]::new($shell)
 $start.UseShellExecute=$false;$start.CreateNoWindow=$true;$start.WindowStyle='Hidden'
 $start.RedirectStandardOutput=$true;$start.RedirectStandardError=$true
 $start.StandardOutputEncoding=[Text.Encoding]::UTF8;$start.StandardErrorEncoding=[Text.Encoding]::UTF8
 $start.Environment['COMPlus_EnableAVX512']='0';$start.Environment['DOTNET_EnableAVX512']='0'
 $start.ArgumentList.Add('-NoProfile');$start.ArgumentList.Add('-Command');$start.ArgumentList.Add($body)
 $owned=[Diagnostics.Process]::Start($start)
 $stdout=$owned.StandardOutput.ReadToEndAsync();$stderr=$owned.StandardError.ReadToEndAsync()
 if(-not $owned.WaitForExit(30000)){$owned.Kill();throw 'Owned CPU guard shell timeout'}
 $text=$stdout.GetAwaiter().GetResult();$errors=$stderr.GetAwaiter().GetResult()
 if($release -like '*avx2*'){
  if($owned.ExitCode){throw ('AVX2 PrepareOnly failed under CLR mask: '+$errors)}
  $prepared=$text|ConvertFrom-Json
  if($prepared.cpu_target -ne 'avx2' -or $prepared.native_files_verified -ne 37 -or -not $prepared.renderer_defaults_verified){throw 'AVX2 guard preparation metadata differs'}
  if($prepared.cpu_avx512_supported -ne $false -or $prepared.cpu_compatibility_notice -notmatch 'AVX-512.*AVX2' -or $prepared.cpu_compatibility_notice -notmatch '性能可能有所下降'){throw 'Missing AVX-512 compatibility notice'}
 }else{
  if($owned.ExitCode -eq 0 -or $errors -notmatch 'requires AVX-512'){throw ('Existing V5 guard was not retained: '+$errors)}
 }
 $rows+=@{release=$release;exit_code=$owned.ExitCode;avx512_exposure_disabled=$true;avx2_fma_exposure_available=$true;expected_result_verified=$true}
}
# Also verify notice selection on the unmasked host without displaying it or launching a game.
$avx512OnHost=([System.Runtime.Intrinsics.X86.Avx512F]::IsSupported -and
 [System.Runtime.Intrinsics.X86.Avx512F+VL]::IsSupported -and
 [System.Runtime.Intrinsics.X86.Avx512Vbmi]::IsSupported -and
 [System.Runtime.Intrinsics.X86.Avx512Vbmi+VL]::IsSupported)
$control=(& (Join-Path $root 'scripts/play-optimized.ps1') -PrepareOnly -ReleaseName optimized-play-release-avx2-preview-v1-20261103)|ConvertFrom-Json
if($control.cpu_avx512_supported -ne $avx512OnHost -or [bool]$control.cpu_compatibility_notice -ne (-not $avx512OnHost)){throw 'Host notice selection differs from CPU support'}
$rows+=@{release='optimized-play-release-avx2-preview-v1-20261103';avx512_exposure_disabled=$false;host_avx512_supported=$avx512OnHost;notice_present=[bool]$control.cpu_compatibility_notice;expected_result_verified=$true}
@{kind='CLR launcher feature-exposure integration check; no game launched and no CPU emulated';cases=$rows}|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $output -Encoding utf8
Write-Output 'AVX2 preview and notice selection accepted; existing V5 correctly rejected without AVX-512 exposure'
