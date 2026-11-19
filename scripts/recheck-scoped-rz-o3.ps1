param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop';$root=Split-Path -Parent $PSScriptRoot;Set-Location -LiteralPath $root
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $output)){throw 'Choose a fresh artifacts directory'}
$null=New-Item -ItemType Directory -Path $output
$vswhere='C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe'
$vs=(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
& (Join-Path $vs 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation|Out-Null
$clang=Join-Path $env:LOCALAPPDATA 'Programs/LLVM/bin/clang-cl.exe'
$cases=@()
foreach($test in @('test_spu_float_neon','test_spu_float_exact','test_spu_helpers','test_spu_float_est')){
    $cases+=@{name=$test;origin='artifacts/scoped-rz-math-20261113-01';command=($test+'-args.json');exe=($test+'.exe');modes=@('1')}
}
$cases+=@{name='runtime-scope';origin='artifacts/scoped-rz-runtime-scope-20261113-01';command='compile-command.json';exe='scope.exe';modes=@('0','1')}
$cases+=@{name='double-rn';origin='artifacts/scoped-rz-double-20261113-01';command='compile-command.json';exe='double.exe';modes=@('1')}
$cases+=@{name='native-8770';origin='artifacts/scoped-rz-native-8770-20261113-01';command='compile-command.json';exe='replay-caller.exe';modes=@('1')}
$saved=@{};foreach($item in Get-ChildItem Env:|Where-Object {$_.Name -match '^(SPU_|SPURS_|DSIGN_|YDKJ_|LBP_|GH3_)'}){$saved[$item.Name]=$item.Value}
$results=@()
try{
    foreach($key in $saved.Keys){[Environment]::SetEnvironmentVariable($key,$null,'Process')}
    foreach($case in $cases){
        $origin=[IO.Path]::GetFullPath($case.origin);$folder=Join-Path $output $case.name
        $null=New-Item -ItemType Directory -Path $folder
        $null=New-Item -ItemType Directory -Path (Join-Path $folder 'obj')
        foreach($header in Get-ChildItem -LiteralPath $origin -Filter *.h){Copy-Item -LiteralPath $header.FullName -Destination $folder}
        $compile=@(Get-Content -LiteralPath (Join-Path $origin $case.command) -Raw|ConvertFrom-Json|ForEach-Object {$_.Replace($origin,$folder)})
        # Preserve all prior switches and inputs, adding the game optimization
        # level last. Keep symbols for any later compiler-level investigation.
        $link=[array]::IndexOf($compile,'/link')
        if($link -lt 0){$compile+=@('/clang:-O3','/Z7','/link')}else{$compile=@($compile[0..($link-1)])+@('/clang:-O3','/Z7')+@($compile[$link..($compile.Count-1)])}
        $compile+=@('/DEBUG','/INCREMENTAL:NO',('/PDB:'+(Join-Path $folder 'oracle.pdb')))
        ConvertTo-Json -InputObject (@($clang)+$compile)|Set-Content (Join-Path $folder 'compile-command.json') -Encoding utf8
        & $clang '-###' @compile *> (Join-Path $folder 'compiler-driver.log')
        if($LASTEXITCODE){throw ('Compiler driver inspection failed: '+$case.name)}
        $units=@(Get-Content (Join-Path $folder 'compiler-driver.log')|Where-Object {$_ -match '"-cc1"'})
        if(-not $units.Count){throw 'Actual compiler frontend command absent'}
        foreach($unit in $units){$opts=@([regex]::Matches($unit,'"(-O[0-3sz])"')|ForEach-Object {$_.Groups[1].Value});if(-not $opts.Count -or $opts[-1] -ne '-O3'){throw 'O3 did not reach the actual compiler frontend'}}
        & $clang @compile *> (Join-Path $folder 'build.log')
        if($LASTEXITCODE){Get-Content (Join-Path $folder 'build.log') -Tail 10;throw ('O3 compilation failed: '+$case.name)}
        $exe=Join-Path $folder $case.exe;$runs=@()
        foreach($mode in $case.modes){
            $env:SPU_FLOAT_RZ=$mode;$argv=@()
            if($case.name -eq 'native-8770'){$env:DSIGN_GEOMETRY_LEAF='4';$argv=@((Join-Path $root 'artifacts/geometry-caller-8770-native-01'))}
            & $exe @argv 1> (Join-Path $folder ('mode-'+$mode+'.stdout.log')) 2> (Join-Path $folder ('mode-'+$mode+'.stderr.log'))
            if($LASTEXITCODE){Get-Content (Join-Path $folder ('mode-'+$mode+'.stderr.log')) -Tail 10;throw ('O3 oracle failed: '+$case.name+' mode='+$mode)}
            $runs+=@{mode=$mode;exit_code=$LASTEXITCODE;argv=$argv}
        }
        $results+=@{name=$case.name;compiler_frontend_units=$units.Count;optimization='O3';runs=$runs;
            executable_sha256=(Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant();pdb_sha256=(Get-FileHash (Join-Path $folder 'oracle.pdb')).Hash.ToLowerInvariant()}
        $results|ConvertTo-Json -Depth 6|Set-Content (Join-Path $output 'cases.json') -Encoding utf8
    }
}finally{Remove-Item Env:SPU_FLOAT_RZ,Env:DSIGN_GEOMETRY_LEAF -ErrorAction SilentlyContinue;foreach($key in $saved.Keys){[Environment]::SetEnvironmentVariable($key,$saved[$key],'Process')}}
[ordered]@{state='scoped_rz_O3_oracles_passed';cases=$results;performance_validated=$false}|
    ConvertTo-Json -Depth 7|Set-Content (Join-Path $output 'report.json') -Encoding utf8
Write-Output ('O3 actual frontend and oracle checks passed: '+$results.Count+' executables')
