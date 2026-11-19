param(
    [string]$SessionFile='',
    [Parameter(Mandatory=$true)][ValidatePattern('^(0x)?[0-9A-Fa-f]{1,8}$')][string]$Address,
    [Parameter(Mandatory=$true)][ValidateRange(1,4194304)][int]$Bytes,
    [Parameter(Mandatory=$true)][string]$Output
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'native-pad-io.ps1')
$root=Split-Path -Parent $PSScriptRoot
if(-not $SessionFile){$SessionFile=Join-Path $root 'artifacts/probe-current.json'}
$session=Get-Content -LiteralPath $SessionFile -Raw | ConvertFrom-Json
$owned=Get-Process -Id $session.pid -ErrorAction SilentlyContinue
if($session.kind -ne 'hidden-native-probe' -or $session.stage -like '*stopped*' -or -not $owned -or $owned.ProcessName -ne 'DSIgnitionProbe' -or $owned.Path -ne $session.executable){throw 'Only a live isolated native Probe can be inspected'}
if((Get-FileHash -LiteralPath $session.executable -Algorithm SHA256).Hash.ToLowerInvariant() -ne $session.executable_sha256){throw 'Probe executable changed after launch'}
$trigger=[IO.Path]::GetFullPath($session.flags.DSIGN_MEM_TRIGGER)
$artifacts=[IO.Path]::GetFullPath((Join-Path $root 'artifacts'))+[IO.Path]::DirectorySeparatorChar
$Output=[IO.Path]::GetFullPath($Output)
if(-not $trigger.StartsWith($artifacts,[StringComparison]::OrdinalIgnoreCase) -or -not $Output.StartsWith($artifacts,[StringComparison]::OrdinalIgnoreCase)){throw 'Memory protocol and output must belong to workspace artifacts'}
if((Test-Path -LiteralPath $Output) -or (Test-Path -LiteralPath ($Output+'.json'))){throw 'Existing memory evidence is preserved'}
$nativeAddress=[Convert]::ToUInt32(($Address -replace '^0x',''),16)
if([uint64]$nativeAddress+$Bytes -gt 0x20000000){throw 'Request lies outside native main memory'}
if(Test-Path -LiteralPath $trigger){throw 'Previous memory request remains pending'}
$response=$trigger+'.bin'
if(Test-Path -LiteralPath $response){Remove-Item -LiteralPath $response}
Write-NativePadReport $trigger ('{0:X8} {1:X}' -f $nativeAddress,$Bytes)
$clock=[Diagnostics.Stopwatch]::StartNew()
while($clock.Elapsed.TotalSeconds -lt 10){
    if($owned.HasExited){throw 'Owned Probe exited during read'}
    if((Test-Path -LiteralPath $response) -and -not(Test-Path -LiteralPath $trigger)){
        try {
            $first=[IO.File]::ReadAllBytes($response)
            if($first.Length -eq $Bytes){
                Start-Sleep -Milliseconds 20
                $second=[IO.File]::ReadAllBytes($response)
                if([Convert]::ToBase64String($first) -eq [Convert]::ToBase64String($second)){
                    [IO.File]::WriteAllBytes($Output,$second)
                    $record=[ordered]@{kind='read-only owned Probe memory';pid=$session.pid;session_stamp=$session.stamp;executable_sha256=$session.executable_sha256;address=('0x{0:X8}' -f $nativeAddress);bytes=$Bytes;output=$Output;sha256=(Get-FileHash -LiteralPath $Output -Algorithm SHA256).Hash.ToLowerInvariant();guest_writes=$false;input_generated=$false}
                    $record | ConvertTo-Json | Set-Content -LiteralPath ($Output+'.json') -Encoding utf8
                    $record | ConvertTo-Json -Compress
                    return
                }
            }
        }catch [IO.IOException]{}
    }
    Start-Sleep -Milliseconds 20
}
throw 'Native memory read did not complete before deadline'
