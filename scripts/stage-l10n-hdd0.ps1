param(
    [Parameter(Mandatory=$true)][string]$BuildRoot,
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='full-mt-v1',
    [string]$OriginalHdd0='D:/DS2HLE/host/rpcs3-latest/dev_hdd0',
    [string]$GeometryBuildRoot=''
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$artifact=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))
$destination=[IO.Path]::GetFullPath((Join-Path $artifact "l10n-hdd0-$Name"))
if(-not $destination.StartsWith($artifact+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)){
    throw 'Localization HDD output escaped the artifacts directory'
}
if(Test-Path -LiteralPath $destination){throw 'Use a new staging name; existing resources are preserved'}
$BuildRoot=[IO.Path]::GetFullPath($BuildRoot)
$report=Get-Content -LiteralPath (Join-Path $BuildRoot 'build-report.json') -Raw | ConvertFrom-Json
$sourceTitle=Join-Path $OriginalHdd0 'game/NPUB30269'
$title=Join-Path $destination 'game/NPUB30269'
$usr=Join-Path $title 'USRDIR'
$resource=Join-Path $usr 'resource'
$sumotool=Join-Path $resource 'sumotool'
New-Item -ItemType Directory -Path $sumotool -Force | Out-Null
function Copy-Level([string]$Source,[string]$Target,[string[]]$Excluded){
    foreach($item in Get-ChildItem -LiteralPath $Source -Force){
        if($item.Name -in $Excluded){continue}
        $targetItem=Join-Path $Target $item.Name
        if($item.PSIsContainer){New-Item -ItemType Junction -Path $targetItem -Target $item.FullName | Out-Null}
        else{Copy-Item -LiteralPath $item.FullName -Destination $targetItem}
    }
}
Copy-Level $sourceTitle $title 'USRDIR'
Copy-Level (Join-Path $sourceTitle 'USRDIR') $usr 'resource'
$ownedFolders=@('sumotool','packetattack')
if($GeometryBuildRoot){$ownedFolders+=@('hardwarecrack','softwarehack','systemoverride')}
Copy-Level (Join-Path $sourceTitle 'USRDIR/resource') $resource $ownedFolders
foreach($folder in $ownedFolders){
    $targetFolder=Join-Path $resource $folder
    New-Item -ItemType Directory -Path $targetFolder -Force | Out-Null
    if((Get-Item -LiteralPath $targetFolder).LinkType){throw 'Writable resource directories must not be links'}
    foreach($item in Get-ChildItem -LiteralPath (Join-Path $sourceTitle "USRDIR/resource/$folder") -File){
        Copy-Item -LiteralPath $item.FullName -Destination (Join-Path $targetFolder $item.Name)
    }
}
if((Get-Item -LiteralPath $sumotool).LinkType){throw 'The writable sumotool directory must not be a link'}
foreach($entry in $report.resources){
    if($entry.file -notmatch '^[A-Za-z0-9_]+_en\.(stz|dat)$'){throw 'Invalid staged resource name'}
    $sourceFile=Join-Path $BuildRoot $entry.file
    if((Get-FileHash -LiteralPath $sourceFile -Algorithm SHA256).Hash -ne $entry.sha256){throw 'Built resource checksum mismatch'}
    $target=if($entry.target_path){$entry.target_path}else{'resource/sumotool/'+$entry.file}
    if($target -notmatch '^resource/(sumotool/[A-Za-z0-9_]+_en\.stz|packetattack/paassets_en\.dat)$' -or [IO.Path]::GetFileName($target) -ne $entry.file){throw 'Invalid resource target path'}
    $targetFile=Join-Path $usr $target
    Copy-Item -LiteralPath $sourceFile -Destination $targetFile -Force
    if((Get-FileHash -LiteralPath $targetFile -Algorithm SHA256).Hash -ne $entry.sha256){throw 'Staged resource checksum mismatch'}
    foreach($companion in $entry.companions){
        if($companion.file -notmatch '^paassets_en\.(rel|gpu)$' -or $entry.file -ne 'paassets_en.dat'){throw 'Invalid companion resource'}
        $sourceCompanion=Join-Path $BuildRoot $companion.file
        if((Get-FileHash -LiteralPath $sourceCompanion -Algorithm SHA256).Hash -ne $companion.sha256){throw 'Companion checksum mismatch'}
        Copy-Item -LiteralPath $sourceCompanion -Destination (Join-Path (Split-Path -Parent $targetFile) $companion.file) -Force
    }
}
$geometryCount=0
if($GeometryBuildRoot){
    $GeometryBuildRoot=[IO.Path]::GetFullPath($GeometryBuildRoot)
    $geometry=Get-Content -LiteralPath (Join-Path $GeometryBuildRoot 'geometry-build-report.json') -Raw | ConvertFrom-Json
    foreach($entry in $geometry.resources){
        if($entry.target_path -notmatch '^resource/(hardwarecrack|softwarehack|systemoverride)/[a-z]+set\.zi[fg]$' -or [IO.Path]::GetFileName($entry.target_path) -ne $entry.file){throw 'Invalid geometry resource target'}
        $original=Join-Path (Join-Path $sourceTitle 'USRDIR') $entry.target_path
        $sourceFile=Join-Path $GeometryBuildRoot $entry.file
        if(-not $entry.all_decoded_bytes_equal -or (Get-FileHash -LiteralPath $original).Hash -ne $entry.source_sha256 -or (Get-FileHash -LiteralPath $sourceFile).Hash -ne $entry.sha256){throw 'Geometry resource validation failed'}
        $targetFile=Join-Path $usr $entry.target_path
        if((Get-Item -LiteralPath (Split-Path -Parent $targetFile)).LinkType){throw 'Refusing to write geometry through a source junction'}
        Copy-Item -LiteralPath $sourceFile -Destination $targetFile -Force
        if((Get-FileHash -LiteralPath $targetFile).Hash -ne $entry.sha256){throw 'Staged geometry checksum mismatch'}
        $geometryCount++
    }
    if($geometryCount -ne 6){throw 'Expected all six geometry resources'}
}
$manifest=[ordered]@{hdd0=$destination;source_title=$sourceTitle;build=$BuildRoot;english_files=$report.resources.Count;geometry_files=$geometryCount;geometry_build=$GeometryBuildRoot;original_resources_modified=$false}
$manifest | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $destination 'localization-stage.json')
$manifest | ConvertTo-Json -Compress
