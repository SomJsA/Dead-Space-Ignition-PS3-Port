# v9 SPURS WAIT_SIGNAL fast path

v9 adds a default-only fast path in `spu_taskset_wait_signal`: when the
task's guest `signalled` bit is already latched, it consumes that bit and
returns before releasing/reacquiring the serial lock or installing a
coherence watch. The original watched wait remains active whenever the
diagnostic `LBP_SYNC_ACK` or `LBP_WS_DRAIN` environment is enabled, and all
racing not-yet-signalled cases still use the original path.

Correctness tests passed: `test_spu_taskset_wake` 11/0 and
`test_spurs_signalled_atomic` 2/0.

The v9 hidden windows used internal 3840×2160, scale 3, cap60, 1x, RZ/MFC
lookup/geometry-extra settings. Results under the current loaded machine
period were HC median 23, TR median 36, and SO median 60. These are independent
stability windows, not an idle same-time A/B, so v9 remains private and
unproven. v5 remains the current candidate and formal entry is unchanged.
