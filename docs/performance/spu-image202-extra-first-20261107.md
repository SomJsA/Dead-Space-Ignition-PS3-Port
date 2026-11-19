# Image-202 supplementary-entry dispatch fix

2026-11-07. Private SPU-cost candidate; formal entry unchanged and no three-minigame acceptance.

The image-202 supplementary table was being registered after the original job table. The SPU function registry is first-match-wins for an `(LS address, image)` pair, so the original entries shadowed the supplementary native bodies even when `DSIGN_GEOMETRY_EXTRA=1`. `port/ds-ignition/spu/lifted/jobmods_register.c` now registers the supplementary table first, then the original table. The change is still runtime-gated by `DSIGN_GEOMETRY_EXTRA=1`.

The isolated build is `port/ds-ignition/build-spu-image202-extra-20261107/DSIgnitionProbe.exe`, SHA256 `f8954a6da5555d3ac32a1dc51a43f7e7e4aa66c0b1b086a751f107be892fbddc`; PDB SHA256 `b5468b8d7de8154f3e493f3a88746aa4bc423671706acbd6e9fbf14e7f366c52`. The runtime self-check in `artifacts/probe-20261107-201511-858.stderr.log` reports `bc0c->img=202`, `d1cc->img=202`, `fe8c->img=202`, registry size `1615`.

CPU replay of the real softwarehack snapshot `artifacts/spu-image202-softwarehack-20261107` against the generated extra entries produced zero byte differences for all 128 GPRs and the full 256 KB local store at both `0xBC0C -> 0xD1CC` and derived `0xBC44 -> 0xD1CC`. Evidence: `artifacts/image202-entry-replay-20261107/report.json`.

In the hidden native 4K run `artifacts/probe-20261107-201511-858.stderr.log`, after `softwarehack/hack_1_1.hack` opened, the previous image-202 interpreter window (about 10–18M steps/s) no longer appeared. The remaining interpreter samples were image 2 dynamic code, with observed windows of 7.2M, 2.3M and 1.1M steps/s; image-2 `0x36E58` remains the next SPU target. This candidate therefore removes a confirmed image-202 dispatch waste, but it does not solve the residual image-2 body and is not a formal FPS result.

For the interactive ball launcher only, `scripts/start-interactive-ball.ps1` now enables `SPU_INTERP_DECODE_CACHE=1`. Earlier isolated evidence recorded about 6% lower process CPU with this cache and no established FPS change; the three-game A/B remains pending when the machine is idle.

Audio remains paused. Do not package this isolated binary as the formal entry or call the preview accepted.
