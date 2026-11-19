param(
    [string[]]$Button = @(),

    [ValidateCount(4, 4)]
    [ValidateRange(0, 255)]
    [int[]]$Stick,

    [string]$PadFile = "pad.txt",
    [ValidateRange(1, 1000)]
    [int]$Hold = 40
)

$masks = @{
    select   = 0x0001
    l3       = 0x0002
    r3       = 0x0004
    start    = 0x0008
    up       = 0x0010
    right    = 0x0020
    down     = 0x0040
    left     = 0x0080
    l2       = 0x0100
    r2       = 0x0200
    l1       = 0x0400
    r1       = 0x0800
    triangle = 0x1000
    circle   = 0x2000
    cross    = 0x4000
    square   = 0x8000
}

$aliases = @{
    back = "select"
    a    = "cross"
    b    = "circle"
    x    = "square"
    y    = "triangle"
    lb   = "l1"
    rb   = "r1"
    lt   = "l2"
    rt   = "r2"
    ls   = "l3"
    rs   = "r3"
}

$mask = 0
foreach ($name in $Button) {
    $key = $name.Trim().ToLowerInvariant()
    if ($aliases.ContainsKey($key)) {
        $key = $aliases[$key]
    }
    if (-not $masks.ContainsKey($key)) {
        throw "Unknown button '$name'. Use: $($masks.Keys -join ', ')"
    }
    $mask = $mask -bor $masks[$key]
}

if (-not $mask -and -not $Stick) { throw "Specify -Button or -Stick lx,ly,rx,ry." }
$report = "0x{0:X4} {1}" -f $mask, $Hold
if ($Stick) { $report += " " + ($Stick -join " ") }
Set-Content -LiteralPath $PadFile -Value $report -NoNewline
Write-Output $report
