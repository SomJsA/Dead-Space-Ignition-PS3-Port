param(
    [Parameter(Mandatory)]
    [ValidateSet("Start", "Stop", "Status", "IP", "SSH", "CopyIn", "CopyOut")]
    [string]$Action,

    [string]$Command,
    [string]$Local,
    [string]$Remote
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$vmx = Join-Path $root "vm\winbox-dsignition\winbox-golden.vmx"
$vmrun = "C:\Program Files (x86)\VMware\VMware Workstation\vmrun.exe"
$leases = "C:\ProgramData\VMware\vmnetdhcp.leases"
$key = if ($env:DSH_VM_KEY) {
    $env:DSH_VM_KEY
} else {
    "E:\Virtual Machines\winbox-golden\assets\winbox_ed25519"
}
$user = "dsh"

function Invoke-Vmrun {
    param([string[]]$Arguments)
    & $vmrun -T ws @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "vmrun failed with exit code $LASTEXITCODE"
    }
}

function Get-VmIp {
    if (-not (Test-Path -LiteralPath $vmx)) {
        throw "VMX not found: $vmx"
    }
    $macLine = Select-String -LiteralPath $vmx -Pattern '^ethernet0\.generatedAddress\s*=\s*"([^"]+)"' |
        Select-Object -First 1
    if (-not $macLine) {
        throw "VM has no generated MAC yet. Start it once, then retry."
    }
    $mac = $macLine.Matches[0].Groups[1].Value
    if (-not (Test-Path -LiteralPath $leases)) {
        throw "VMware DHCP lease file not found: $leases"
    }
    $text = Get-Content -LiteralPath $leases -Raw
    $pattern = "(?ms)lease\s+(?<ip>\d{1,3}(?:\.\d{1,3}){3})\s*\{[^}]*?hardware ethernet\s+" +
               [regex]::Escape($mac) + "\s*;"
    $leaseMatches = [regex]::Matches($text, $pattern)
    if ($leaseMatches.Count -eq 0) {
        throw "No DHCP lease found for MAC $mac"
    }
    return $leaseMatches[$leaseMatches.Count - 1].Groups["ip"].Value
}

switch ($Action) {
    "Start" {
        $running = & $vmrun -T ws list
        if ($running -notcontains $vmx) {
            Invoke-Vmrun @("start", $vmx, "nogui")
        }
        Write-Host "VM started: $vmx"
    }
    "Stop" {
        Invoke-Vmrun @("stop", $vmx, "soft")
        Write-Host "VM stopped: $vmx"
    }
    "Status" {
        & $vmrun -T ws list
    }
    "IP" {
        Get-VmIp
    }
    "SSH" {
        if (-not (Test-Path -LiteralPath $key)) {
            throw "SSH key not found. Set DSH_VM_KEY."
        }
        if (-not $Command) {
            throw "SSH requires -Command."
        }
        $ip = Get-VmIp
        & ssh.exe -i $key -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL -o LogLevel=ERROR `
            -o BatchMode=yes -o ConnectTimeout=10 "$user@$ip" $Command
        exit $LASTEXITCODE
    }
    "CopyIn" {
        if (-not $Local -or -not $Remote) {
            throw "CopyIn requires -Local and -Remote."
        }
        $ip = Get-VmIp
        & scp.exe -i $key -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL -o LogLevel=ERROR `
            -r $Local "$user@${ip}:$Remote"
        exit $LASTEXITCODE
    }
    "CopyOut" {
        if (-not $Local -or -not $Remote) {
            throw "CopyOut requires -Remote and -Local."
        }
        $ip = Get-VmIp
        & scp.exe -i $key -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL -o LogLevel=ERROR `
            -r "$user@${ip}:$Remote" $Local
        exit $LASTEXITCODE
    }
}

