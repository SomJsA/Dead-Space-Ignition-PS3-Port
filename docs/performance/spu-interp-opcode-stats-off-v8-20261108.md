# v8 interpreter diagnostic-hook removal

v8 makes the opcode-statistics hook compile-time optional. When
`SPU_INTERP_OPCODE_STATS_DIAGNOSTIC` is absent, `spu_opcode_stats_note()` is an
empty inline function, so the normal interpreter loop has no diagnostic call or
environment check. The v5 dynamic-kernel manifest and guest semantics are unchanged.

Binary SHA256: `aebaaf992f9352091949c2af1d87b845e1e4c6831b100d708c61e99ab92957c4`.

The hidden windows were run at internal 3840×2160 with scale 3, cap60, 1x,
`SPU_FLOAT_RZ=1`, `SPU_MFC_LOOKUP_CACHE=1`, and `DSIGN_GEOMETRY_EXTRA=1`:

- HC: 30 samples, median 25, p10 23, min 16.
- TR: 30 samples, median 30.255, p10 16, min 15.54.
- SO: 30 samples, median 60, p10 60, min 59.

The machine was under substantial background load and these are not an idle,
same-time A/B. v8 remains a private unproven build; v5 remains the current
candidate. Formal entry and audio scope are unchanged.
