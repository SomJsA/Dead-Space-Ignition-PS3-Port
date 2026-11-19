# v10 WAIT_SIGNAL trace removal

v10 keeps the v9 latched-signal fast path and makes WAIT_SIGNAL timing/log
output opt-in through `SPU_WAIT_TRACE=1`. The default game path no longer
calls `ps3_ms_now()` or periodically writes WAIT_SIGNAL diagnostics. The
watching and timeout logic remains unchanged, including the diagnostic
`LBP_SYNC_ACK` and `LBP_WS_DRAIN` paths.

Regression tests passed: `test_spu_taskset_wake` 11/0 and
`test_spurs_signalled_atomic` 2/0. Hidden HC/TR/SO windows reported medians
23/35.5/60 under the loaded machine period, with no freeze, unimplemented
opcode, runaway, or channel errors. v10 remains private and unproven; v5 is
still the candidate for later idle-machine real-play comparison.
