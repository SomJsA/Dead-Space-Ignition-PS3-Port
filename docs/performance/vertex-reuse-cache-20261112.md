# Vertex reuse and persistent-cache research - 2026-11-12

This experiment measured whether decoded RSX vertices repeat across frames
strongly enough to justify a cross-frame cache.

## Reuse measurement

The `VTX_STATS` diagnostic now reports:

- index reuse in the previous render epoch and within four epochs;
- decoded-content equality when the full diagnostic is enabled.

HardwareCrack 10-second cap120 windows after correcting frame accounting to
the actual `render_frame` submit epoch:

- distinct indices per frame: roughly 12k-15k in the heavily instrumented run;
- index reuse from previous epoch: usually 95.7%-100%;
- decoded-content equality from previous epoch: roughly 25%-35%;
- raw guest-byte hash reuse through the persistent-cache prototype: 64.5%.

The index reuse is very high, but dynamic vertex content means decoded-content
reuse is much lower. Any cache must validate guest bytes rather than index
identity alone.

## Persistent-cache prototype

The opt-in prototype added:

- a 256 MB persistent decoded-vertex upload buffer indexed by guest vertex;
- a descriptor key covering attribute formats, defaults, inline state, shader
  input mask and SIMD mode;
- an FNV hash of raw guest attribute bytes;
- direct use of original guest indices when cacheable;
- a GPU completion wait before the first cache write of a render epoch.

Functional smoke test: HC entered native gameplay and completed the planned
pause/resume checks. No crash was observed.

Same-binary HC cap120 10-second A/B without heavy VTX diagnostics:

| Path | Mean FPS | p99 | p999 | Max |
|---|---:|---:|---:|---:|
| Cache off | 40.564 | 34.654 ms | 39.933 ms | 42.950 ms |
| Cache on | 24.831 | 47.904 ms | 48.816 ms | 48.827 ms |

Change: about -38.8%. The cache hit rate was insufficient to offset hashing all
raw vertices and serializing before writes. The production prototype was
reverted.

## Next implication

Do not retry CPU-side full raw hashing. A future cache needs one of:

- guest-memory dirty-page/range tracking with low per-vertex validation cost;
- GPU compute decode into persistent buffers;
- a title-specific static-geometry classification with explicit invalidation.

The opt-in `VTX_STATS` reuse counters remain available for future scene
comparisons.
