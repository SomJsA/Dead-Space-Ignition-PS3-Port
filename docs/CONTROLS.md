# Controls

This project follows the RPCS3 `Default.yml` XInput assignment used for the
oracle run.

| PlayStation | Xbox / RPCS3 | `PAD_FILE` mask |
|---|---|---:|
| Cross | A | `0x4000` |
| Circle | B | `0x2000` |
| Square | X | `0x8000` |
| Triangle | Y | `0x1000` |
| D-pad Up | Up | `0x0010` |
| D-pad Right | Right | `0x0020` |
| D-pad Down | Down | `0x0040` |
| D-pad Left | Left | `0x0080` |
| L1 | LB | `0x0400` |
| R1 | RB | `0x0800` |
| L2 | LT | `0x0100` |
| R2 | RT | `0x0200` |
| L3 | Left-stick click | `0x0002` |
| R3 | Right-stick click | `0x0004` |
| Select | Back | `0x0001` |
| Start | Start | `0x0008` |

In Dead Space Ignition menus, Circle is Back and Cross is Select.

The port's keyboard fallback uses:

| PlayStation | Keyboard |
|---|---|
| D-pad and left stick (full deflection) | Arrow keys |
| Cross | `Z` |
| Circle | `X` |
| Square | `A` |
| Triangle | `S` |
| L1 / R1 | `Q` / `W` |
| L2 / R2 | `1` / `2` |
| Select | Tab |
| Start | Enter |

Keyboard input only works while the game window has focus. XInput controllers,
when present, take priority and use the same mapping as RPCS3.
Right stick and L3/R3 currently have no keyboard bindings.

Experimental guest pacing: **F6** cycles 1x/2x/4x; **F7** restores 1x while
the game window has focus. The title bar reports the rate beside real FPS.
From the host, `scripts/speedctl.ps1 -VM -Speed 2` changes the VM control file;
use `-Speed 1` to reset. Movies can be skipped with two separate Cross presses
(keyboard Z), releasing between them. Restore 1x before timed puzzles.
See [the Chinese playing guide](../PLAYING.md) for minigame rules, guides,
performance limits and the scope of the experimental pacing control.

For VM automation, use `scripts/padctl.ps1` with the VM's pad file. It accepts
PS button names directly:

```powershell
.\scripts\padctl.ps1 -PadFile C:\DSIgnition\port\pad.txt -Button cross
.\scripts\padctl.ps1 -PadFile C:\DSIgnition\port\pad.txt -Button circle
.\scripts\padctl.ps1 -PadFile C:\DSIgnition\port\pad.txt -Button down,circle
.\scripts\padctl.ps1 -PadFile C:\DSIgnition\port\pad.txt -Stick 128,0,128,128 -Hold 30
```

The file format is `<mask> <positive reports> [lx ly rx ry]`. Four optional
axes use `0..255`, centred at `128`; a zero mask allows stick-only input.
Hold counts fresh input reports, rather than calls made while draining them.
Use `vm-launch-port.ps1 -Profile -NoAutoPress` for manual gameplay checks.

RPCS3 oracle automation through `scripts/virtual_pad.py` accepts both Xbox
names and the same PS names:

```powershell
Set-Content artifacts\rpcs3-pad.txt -Value "press cross" -NoNewline
Set-Content artifacts\rpcs3-pad.txt -Value "press circle" -NoNewline
```

For a title that drives a cursor or camera from the sticks, the port also
supports:

```text
PAD_STICK=lx,ly,rx,ry[,from_seconds,to_seconds]
PAD_SWEEP=seconds_per_step[,from_seconds,to_seconds]
```

Stick coordinates are `0..255`, with `128` centred. `PAD_STICK` can be limited
to the gameplay phase so it does not disturb the title menus; `PAD_SWEEP`
cycles through centre, four left-stick directions, then four right-stick
directions. It can use the same delayed window, for example
`PAD_SWEEP=3,180,360`.
