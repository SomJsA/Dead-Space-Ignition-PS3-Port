# Publish a whole report atomically. The native reader briefly holds a Windows
# file handle; retry replacement while it closes instead of truncating a report
# in place or aborting an otherwise valid autonomous replay.
function Set-NativeProcessEnvironment([string]$Name,[AllowNull()][AllowEmptyString()][object]$Value) {
    if($Name -notmatch '^[A-Za-z_][A-Za-z0-9_]*$'){throw 'Invalid environment variable name'}
    # PowerShell can bind $null to String.Empty in SetEnvironmentVariable.
    # Native getenv(name) then returns a non-NULL pointer and enables flags
    # tested by presence. Remove the entry explicitly; preserve real empties.
    if($null -eq $Value){Remove-Item -LiteralPath ('Env:'+$Name) -ErrorAction SilentlyContinue}
    else{Set-Item -LiteralPath ('Env:'+$Name) -Value ([string]$Value)}
}

function Write-NativePadReport([string]$Path,[string]$Report) {
    $temporary="$Path.$PID.pending"
    [IO.File]::WriteAllText($temporary,$Report,[Text.UTF8Encoding]::new($false))
    $watch=[Diagnostics.Stopwatch]::StartNew()
    try {
        while($true){
            try {
                # .NET Framework (Windows PowerShell 5.1) has no three-argument
                # File.Move(source,destination,overwrite) overload. PowerShell's
                # Move-Item -Force maps to the Windows replace operation and
                # keeps the retry behavior when the reader briefly holds the
                # destination.
                if(Test-Path -LiteralPath $Path){
                    Move-Item -LiteralPath $temporary -Destination $Path -Force
                }else{
                    [IO.File]::Move($temporary,$Path)
                }
                break
            }
            catch [IO.IOException], [UnauthorizedAccessException] {
                if($watch.Elapsed.TotalSeconds -gt 3){throw}
                Start-Sleep -Milliseconds 10
            }
        }
    } finally {
        if(Test-Path -LiteralPath $temporary){Remove-Item -LiteralPath $temporary}
    }
}

# Session readers/indexers can briefly hold the JSON too. Publish a complete
# UTF-8 document with the same bounded replacement retry instead of truncating.
function Write-ProbeSessionJson([string]$Path,$Session) {
    Write-NativePadReport $Path ($Session | ConvertTo-Json -Depth 10)
}
