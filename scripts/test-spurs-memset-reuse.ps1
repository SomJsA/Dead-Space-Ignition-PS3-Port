param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'SPURS evidence must stay in artifacts'}
if(Test-Path -LiteralPath $output){throw 'Existing SPURS evidence is preserved'}
$null=New-Item -ItemType Directory -Path $output
$sdk=Join-Path $root 'tools/ps3recomp';$spu=Join-Path $sdk 'runtime/spu'
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$units=@('spu_drain','spu_lockstep','spu_coherency','spu_workload','spurs_policy',
    'spu_tsp_weak','spu_vm_pagemap','spurs_policy_blob_weak','spu_interp')
$common=@('/nologo','/TC','/std:c17','/O2','/MD','/Z7','/UNDEBUG','/D_CRT_SECURE_NO_WARNINGS',
    '/clang:-fno-strict-aliasing','/clang:-fwrapv','/clang:-ffp-contract=off',
    ('/I'+$sdk+'/include'),('/I'+$spu),('/I'+$sdk+'/runtime/platform'))
$obj=Join-Path $output 'common-objects';$null=New-Item -ItemType Directory -Path $obj
$sources=@($units|ForEach-Object {Join-Path $spu ($_+'.c')})
$sources+=@(Join-Path $sdk 'runtime/platform/guest_clock.c';Join-Path $sdk 'runtime/platform/win32_compat.c')
$arguments=$common+@('/c',('/Fo'+$obj+'/'))+$sources
ConvertTo-Json -InputObject (@($clang)+$arguments)|Set-Content (Join-Path $output 'common-command.json') -Encoding utf8
& $clang @arguments *> (Join-Path $output 'common-build.log')
if($LASTEXITCODE){Get-Content (Join-Path $output 'common-build.log') -Tail 18;throw 'SPURS common compilation failed'}
$saved=@{};foreach($item in Get-ChildItem Env: | Where-Object {$_.Name -match '^(SPU_|SPURS_|DSIGN_|YDKJ_|LBP_|GH3_)'}){$saved[$item.Name]=$item.Value}
$results=[ordered]@{}
try{
    foreach($key in $saved.Keys){[Environment]::SetEnvironmentVariable($key,$null,'Process')}
    foreach($mode in @('baseline','discard','memset')){
        $folder=Join-Path $output $mode;$null=New-Item -ItemType Directory -Path $folder
        $defines=@('/DSPURS_JOB_STAGE_DIRECT=1')
        if($mode -ne 'baseline'){$defines+='/DSPURS_JOB_CONTEXT_REUSE=1'}
        if($mode -eq 'memset'){$defines+='/DSPURS_JOB_REUSE_LS_MEMSET=1'}
        $exe=Join-Path $folder 'spurs-job-oracle.exe'
        $arguments=$common+$defines+@((Join-Path $root 'scripts/fixtures/test-spurs-memset-reuse.c'),
            ('/Fo'+$folder+'/'),('/Fe'+$exe))+@(Get-ChildItem -LiteralPath $obj -Filter *.obj|ForEach-Object {$_.FullName})+
            @('/link','/DEBUG','/INCREMENTAL:NO',('/PDB:'+$folder+'/spurs-job-oracle.pdb'),'Synchronization.lib')
        ConvertTo-Json -InputObject (@($clang)+$arguments)|Set-Content (Join-Path $folder 'compile-command.json') -Encoding utf8
        & $clang @arguments *> (Join-Path $folder 'build.log')
        if($LASTEXITCODE){Get-Content (Join-Path $folder 'build.log') -Tail 18;throw ('SPURS fixture compilation failed: '+$mode)}
        & $exe (Join-Path $folder 'states.bin') 1> (Join-Path $folder 'stdout.log') 2> (Join-Path $folder 'stderr.log')
        if($LASTEXITCODE){Get-Content (Join-Path $folder 'stderr.log') -Tail 15;throw ('SPURS fixture failed: '+$mode)}
        $row=Get-Content (Join-Path $folder 'stdout.log') -Tail 1|ConvertFrom-Json
        if($row.generations -ne 64 -or -not $row.full_arch_and_ls_capture -or -not $row.mfc_cleanup){throw 'SPURS coverage incomplete'}
        $results[$mode]=[ordered]@{result=$row;state_sha256=(Get-FileHash (Join-Path $folder 'states.bin')).Hash.ToLowerInvariant();
            executable_sha256=(Get-FileHash $exe).Hash.ToLowerInvariant()}
    }
}finally{foreach($key in $saved.Keys){[Environment]::SetEnvironmentVariable($key,$saved[$key],'Process')}}
if($results.baseline.state_sha256 -ne $results.memset.state_sha256 -or $results.baseline.state_sha256 -ne $results.discard.state_sha256){throw 'Full staged/completed LS or architectural bytes differ'}
# Freeze the SDK C/header trees supplying this fixture and its common units.
$freeze=Join-Path $output 'source'
foreach($part in @('include','runtime/spu','runtime/platform')){
    foreach($file in Get-ChildItem -LiteralPath (Join-Path $sdk $part) -File -Recurse | Where-Object {$_.Extension -in @('.c','.h','.inc')}){
        $rel=$file.FullName.Substring($root.Length+1);$to=Join-Path $freeze $rel
        $null=New-Item -ItemType Directory -Force -Path (Split-Path -Parent $to);Copy-Item -LiteralPath $file.FullName -Destination $to
    }
}
foreach($rel in @('scripts/fixtures/test-spurs-memset-reuse.c','scripts/test-spurs-memset-reuse.ps1')){
    $to=Join-Path $freeze $rel;$null=New-Item -ItemType Directory -Force -Path (Split-Path -Parent $to);Copy-Item -LiteralPath (Join-Path $root $rel) -Destination $to
}
$hashes=[ordered]@{}
foreach($file in Get-ChildItem -LiteralPath $output -Recurse -File){$hashes[$file.FullName.Substring($output.Length+1)]=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
[ordered]@{state='real_runner_correctness_passed_performance_pending';modes=$results;
    full_state_identical=$true;nested_outer_preserved=$true;allocator_failure_and_busy_fallback=$true;
    simultaneous_worker_context_and_ls_isolation=$true;global_snapshot_completions_serialized=$true;
    performance_validated=$false;sha256=$hashes;limitations=@('Synthetic guest job entry; real runner, channels, MFC and coherency implementation.',
    'Physical embedded LS/pointer identity excluded from cross-build architectural comparison.',
    'Legacy global latest-snapshot publication is not a concurrent-reader or general thread-safety guarantee.')}|
    ConvertTo-Json -Depth 7|Set-Content (Join-Path $output 'report.json') -Encoding utf8
Write-Output ('Full runner state identical: '+$results.memset.state_sha256)
