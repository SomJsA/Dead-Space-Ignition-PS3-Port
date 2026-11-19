# Host architecture experiments - 2026-11-12

These experiments test whether compiling the lifted PPU and runtime for a
richer host ISA improves the 120 Hz research candidate without changing guest
semantics.

## `-march=native`, reference-host candidate

Binary SHA256:
`4091737abcfc21102377c93d2cc40ab9930f676b8a97ae0358f09c785e3b42b4`

Two adjacent HardwareCrack cap120 10-second rounds:

| Round | Baseline | Native | Change |
|---|---:|---:|---:|
| 1 | 37.575 FPS | 38.720 FPS | +3.05% |
| 2 | 35.824 FPS | 38.773 FPS | +8.23% |
| Mean | 36.699 FPS | 38.747 FPS | +5.58% |

TraceRoute was neutral: 59.999 FPS baseline and 59.992 FPS native.

SystemOverride:

- Baseline rounds: 60.001 and 59.998 FPS.
- Native rounds: 59.599 and 59.992 FPS.
- One native round contained an 84.882 ms interval, so the candidate is not
  accepted for distribution or a stable-60 claim.

Linked ISA audit:

- Decoded instructions: 13,294,648
- AVX-512 candidate instructions: 232,947
- Evidence: `artifacts/native-arch-isa-20261112.json`

The binary is therefore tied to the AVX-512-capable 9950X reference machine.
It remains a private reference-host candidate, not a general compatibility
build.

## `-march=x86-64-v3`, rejected

Binary SHA256:
`ff073b43c0a9a75695ca0e8d290903b001a8b9aee1d691dda5886a9fc74c1931`

One adjacent HardwareCrack cap120 10-second comparison:

| Build | Mean FPS | p99 | p999 | Max |
|---|---:|---:|---:|---:|
| Baseline | 35.824 | 36.354 ms | 37.898 ms | 38.325 ms |
| x86-64-v3 | 33.798 | 36.541 ms | 38.737 ms | 39.222 ms |

Change: about -5.66%. The candidate was rejected without running the other
games.

## Current decision

- Keep the opt-in build infrastructure.
- Use `-march=native` only for measurements on the named reference host.
- Do not package or distribute either architecture experiment.
- Continue structural work on the RSX vertex path and CPU/GPU pipeline.

## 20-second correction

The earlier 10-second native result did not survive a longer ABBA with identical
options and the narrow image-2 v5 manifest. Only `-march=native` differed.

| Build | Round 1 | Round 2 | Mean |
|---|---:|---:|---:|
| general x86-64 | 37.605 | 38.947 | 38.276 |
| `-march=native` | 41.175 | 37.547 | 39.361 |

Mean change: about +2.84%, below the 3% promotion threshold. The 1% low moved in
opposite directions across the two rounds, and native still contains 232,947
AVX-512 instruction candidates.

Decision: `-march=native` is not a promoted gameplay performance candidate. It
remains an opt-in reference-host research build only.
