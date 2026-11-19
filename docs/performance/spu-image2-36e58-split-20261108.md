# Image-2 0x36E58 split candidate

2026-11-08. Isolated SPU investigation; no formal entry switch and no performance acceptance.

The wide image-2 lift was previously rejected after its live native path failed to return. A reference-mode run now proves that the original interpreter does return from `0x36E58` to `0x0711C`, with a complete before/after snapshot in `artifacts/image2-wide-reference-20261108`. The offline replay reaches an uncaptured channel-16 write at `0x3324C`, so the body is not a pure CPU function and the external channel boundary must remain explicit.

The new split candidate lifts only `0x36E58..0x37F44` (4,332 bytes). It does not register `0x33348`; `0x36498` and channel-bearing `0x32E70` are explicit live-interpreter stubs. Build: `port/ds-ignition/build-spu-image2-36e58-only-20261108/DSIgnitionProbe.exe`, SHA256 `61d20a18ca76d91695cd7c7d34f1db04f619011736c720c8290bcefc1870a094`; PDB SHA256 `a25e0f5be60dc8643c38675f6b174d2a3f4f6697ed60e68dfd258894b94152f0`.

The hidden native run `artifacts/probe-20261107-215308-435.stderr.log` reports `verified=1`, dispatches the native body, and returns to `0x0711C` without freezing. However, the same run still shows interpreter windows of 8.4M, 11.9M, 8.9M, 2.9M and 3.3M steps/s, with entries at `0x36E58`, `0x36498` and `0x32E70`. This means the split is a valid control-flow experiment but has not yet demonstrated a net SPU-cost reduction; it stays isolated.

The decode-cache implementation remains correct: the POSIX test reports 10M decoded/cache comparisons, live replacement, PC aliases and two workers passing, plus the handoff, SMC, pure-interpreter and capture cases. The interactive launcher keeps `SPU_INTERP_DECODE_CACHE=1` enabled based on earlier CPU evidence.

Next work is to model the channel-bearing `0x32E70` boundary or isolate a smaller internal loop whose entry and return do not cross it. The wide candidate remains rejected, audio remains paused, and the three-minigame 20-second validation gate is still open.
