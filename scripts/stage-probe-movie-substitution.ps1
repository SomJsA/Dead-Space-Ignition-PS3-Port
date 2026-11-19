param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+\.bik$')][string]$Movie,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name,
    [ValidateSet('comic1_4.bik','comic1_1.bik')][string]$Slot='comic1_4.bik',
    [string]$BaseHdd0='artifacts/l10n-hdd0-full-mt-ui-v5'
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$artifact=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))
$destination=[IO.Path]::GetFullPath((Join-Path $artifact "probe-movie-hdd0-$Name"))
if(-not $destination.StartsWith($artifact+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)){throw 'Test HDD root escaped artifacts'}
if(Test-Path -LiteralPath $destination){throw 'Existing movie test staging is preserved'}
$BaseHdd0=[IO.Path]::GetFullPath($BaseHdd0)
$sourceTitle=Join-Path $BaseHdd0 'game/NPUB30269'
$sourceUsr=Join-Path $sourceTitle 'USRDIR'
$sourceResource=Join-Path $sourceUsr 'resource'
$sourceMovies=Join-Path $sourceResource 'movies'
$sourceMovie=Join-Path $sourceMovies $Movie
if(-not(Test-Path -LiteralPath $sourceMovie -PathType Leaf)){throw 'Selected original movie missing'}
$title=Join-Path $destination 'game/NPUB30269'
$usr=Join-Path $title 'USRDIR'
$resource=Join-Path $usr 'resource'
$movies=Join-Path $resource 'movies'
New-Item -ItemType Directory -Path $movies -Force | Out-Null
function Copy-ReadOnlyLevel([string]$Source,[string]$Target,[string]$Except){
    foreach($item in Get-ChildItem -LiteralPath $Source -Force){
        if($item.Name -eq $Except){continue}
        $dest=Join-Path $Target $item.Name
        if($item.PSIsContainer){New-Item -ItemType Junction -Path $dest -Target $item.FullName | Out-Null}
        else{Copy-Item -LiteralPath $item.FullName -Destination $dest}
    }
}
Copy-ReadOnlyLevel $sourceTitle $title 'USRDIR'
Copy-ReadOnlyLevel $sourceUsr $usr 'resource'
Copy-ReadOnlyLevel $sourceResource $resource 'movies'
if((Get-Item -LiteralPath $movies).LinkType){throw 'Writable test movies directory must not be a link'}
foreach($intro in @('eahd.bik','blood.bik')){
    Copy-Item -LiteralPath (Join-Path $sourceMovies $intro) -Destination (Join-Path $movies $intro)
}
$originalHash=(Get-FileHash -LiteralPath $sourceMovie -Algorithm SHA256).Hash.ToLowerInvariant()
$target=Join-Path $movies $Slot
Copy-Item -LiteralPath $sourceMovie -Destination $target
if((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant() -ne $originalHash){throw 'Copied movie differs from selected original bytes'}
$report=[ordered]@{
    kind='isolated native Probe movie substitution fixture';hdd0=$destination;base_hdd0=$BaseHdd0
    loaded_slot=$Slot;actual_original_movie=$Movie;actual_original_sha256=$originalHash
    source_movie=$sourceMovie;copied_movie=$target;original_resources_modified=$false
    scope='Exercises real BIK decoding and native-clock overlay. Not a normal plot route, unlock or win. Only the owned test HDD points the known resume slot to another original movie.'
}
$report | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $destination 'movie-substitution.json') -Encoding utf8
$report | ConvertTo-Json -Depth 5 -Compress
