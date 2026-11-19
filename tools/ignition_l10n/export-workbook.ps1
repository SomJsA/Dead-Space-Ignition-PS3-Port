param(
    [string]$Catalog='artifacts/l10n-export/catalog.json',
    [string]$AssetAudit='',
    [string]$OutputDirectory='',
    [string]$DependencyRoot=(Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/node')
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$node=Join-Path $DependencyRoot 'bin/node.exe'
$modules=Join-Path $DependencyRoot 'node_modules'
if(-not(Test-Path -LiteralPath $node) -or -not(Test-Path -LiteralPath $modules)){
    throw 'Bundled Node runtime is missing. Locate it with load_workspace_dependencies and pass -DependencyRoot.'
}
if(-not [IO.Path]::IsPathRooted($Catalog)){$Catalog=Join-Path $root $Catalog}
if($AssetAudit -and -not [IO.Path]::IsPathRooted($AssetAudit)){$AssetAudit=Join-Path $root $AssetAudit}
if(-not $OutputDirectory){$OutputDirectory=Join-Path $root ('outputs/ignition-l10n-'+(Get-Date -Format 'yyyyMMdd-HHmmss'))}
elseif(-not [IO.Path]::IsPathRooted($OutputDirectory)){$OutputDirectory=Join-Path $root $OutputDirectory}
$work=Join-Path $root 'artifacts/l10n-work'
New-Item -ItemType Directory -Force -Path $work | Out-Null
$junction=Join-Path $work 'node_modules'
if(-not(Test-Path -LiteralPath $junction)){
    New-Item -ItemType Junction -Path $junction -Target $modules | Out-Null
}
elseif((Get-Item -LiteralPath $junction).Target -ne $modules){
    throw 'The workbook work directory points at a different dependency tree.'
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'export_workbook.mjs') -Destination (Join-Path $work 'export-workbook.mjs') -Force
& $node (Join-Path $work 'export-workbook.mjs') $root $OutputDirectory $Catalog $AssetAudit
if($LASTEXITCODE -ne 0){throw 'Workbook export failed'}
