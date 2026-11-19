# image-2 `0x37DB0` native experiments — rejected

Two private experiments attempted to remove the remaining interpreter path at `0x37DB0`.

The v6 experiment split `0x37DB0` into a fourth native function. It produced a valid lift with no unsupported instructions and preserved the existing `0x36E58` entry/return oracle, but the hidden 30-second runs were inconsistent across games: HC reached a median 48.6 presents/s, while TR reached only 35.5 presents/s (p10 16). Forcing `PS3_SPU_DIRECT=0` did not recover TR (median 32.5), so the regression is not explained by the direct tail-call switch.

The v7 experiment preserved the v5 function boundary and replaced only the separately emitted interpreted stub with the native `0x37DB0` body. It still failed the independent HC run: 31 samples, median 23 presents/s, p10 23, max 26. TR remained at a median 35.5. It is rejected and must not replace v5.

The first v20 aligned host-`memmove` fast-copy prototype is also rejected. Its full `0x36E58/0x36498` oracle passed, but an independent real `0x37DB0` capture found 31 GPR-byte differences because the fast path did not reproduce the generated body's observable `r2/r3/r4/r6/r7/r8/r13/r14/r15` clobbers. v20 SHA256 is `d51ac0bb7193a410eb93fa64dc76ea2d7cdbc4d9180ddaba9603abe248b57f36`.

v21 fixes those clobbers and passes both the full entry oracle and the independent aligned 4 KB `0x37DB0` oracle. It remains a private candidate only; the current loaded-machine hidden window is not a performance acceptance and must be rechecked with adjacent idle-machine A/B.

The reason for the boundary-sensitive behavior is now recorded: v5 already contains the bytes at `0x37DB0` inline in the `0x36E58` native function; only calls from `0x33348` use the separate interpreted stub. Splitting or replacing that stub changes a live call/return path whose correctness is not proven for all title inputs.

Artifacts:

- v6 binary SHA256: `7cf0e98aa7bdfd027b903cd0607c3519eaae498e5db870e1d4183cbaf31a9196`.
- v7 binary SHA256: `20b590b57bf8a25ad46d65d8624dafbb5484d415ac5fea577ebb33eccdc8559a`.
- v7 generated source SHA256: `c0774b7df040e5c4e3fed4bb8d12dd0a261bac0f2d44502e07fe0f6762a16909`.
- v7 manifest SHA256: `67e624813275544e43c7547ebe3d77b4196834167631026ef5e71297aa273208`.

The formal entry remains unchanged. The v5 private candidate remains the optimization candidate until the later idle-machine real-play measurements.
