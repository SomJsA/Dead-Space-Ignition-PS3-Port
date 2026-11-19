# Interactive low-frame diagnosis: image-2 native path

2026-11-07. This is an isolated optimization note for the private probe; it does not change the formal entry and is not gameplay acceptance.

The clean interactive run `artifacts/interactive-ball-20261107-c/summary.json` reproduced low presents with `min=2.91`, `p10=26.0`, and `under50=81/244`, while `fifo_stalls=0` and `resync=0`. The earlier freeze was therefore a separate FIFO-launch configuration issue, not the remaining low-frame cause.

The diagnostic run with the candidate executable and no `DSIGN_DYNAMIC_KERNEL` setting showed `SPU_INTERP_STATS` at about **8.5M interpreted steps/s**. The top image-2 page was LS `0x36800` and the repeated entry was `0x36E58`; `PERF` reported RSX recording at only about 2–3% of the batch interval and about 97–98% outside recording. This identifies CPU-side runtime-loaded SPU code as the dominant path for this scene.

The candidate was already built with `PORT_DYNAMIC_KERNEL=True` and `PORT_DYNAMIC_KERNEL_HOOK=True`. Its exact-byte-guarded image-2 lift is defined by `port/ds-ignition/dynamic-kernel.json` and `port/ds-ignition/dynamic_kernel.c`. The interactive launcher had omitted the runtime selector, so the hook correctly remained in reference mode `0`.

After setting `DSIGN_DYNAMIC_KERNEL=2` in `scripts/start-interactive-ball.ps1`, the same diagnostic launch reported about **0.4M interpreted steps/s** and remained at 60 presents/s with no FIFO stalls or resyncs. This is a runtime-path correction to the existing candidate, not a new unverified byte transformation. The launcher keeps diagnostics opt-in through `-Diagnostics`; ordinary manual play has no `PERF`, `VTX_STATS`, or `SPU_INTERP_STATS` overhead.

The result is still provisional: the 60-present observation above is a diagnostic/menu window, not a three-game 20-second native-4K gameplay measurement. A later idle-machine pass must measure HardwareCrack, TraceRoute, and SystemOverride separately with the formal A/B protocol.
