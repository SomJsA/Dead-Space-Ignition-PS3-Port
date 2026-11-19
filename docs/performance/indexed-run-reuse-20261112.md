# Indexed vertex-run reuse research - 2026-11-12

HardwareCrack submits roughly 90k indexed draw batches per second, averaging
about 200 indices per batch. The existing backend only reuses one deduplicated
vertex/index run when the previous draw record itself can be merged. This
experiment separated vertex-run reuse from draw-record reuse so batches with a
different material state could still share conversion stamps.

## Hash-key prototype

The first private prototype computed a descriptor key from all 16 vertex
attributes, defaults, inline state, input mask and SIMD mode.

Same-binary HC cap120 10-second ABBA with `D3D12_INDEX_RUN_REUSE` toggle:

| Build | Round 1 | Round 2 | Mean |
|---|---:|---:|---:|
| reuse off | 33.923 | 33.614 | 33.769 |
| reuse on | 42.324 | 43.430 | 42.877 |

Mean change: about +26.97%.

Single 10-second adjacent checks:

- TraceRoute: 60.009 -> 57.617 FPS (-4.0%) in the first pair; reverse ABBA
  averaged 59.998 -> 58.757 FPS (-2.07%).
- SystemOverride: 60.012 -> 60.001 FPS, neutral.

The HC result was large but TR regressed, so the candidate was not promoted.

## Vertex-epoch prototype

To remove the per-draw hash cost, `rsx_state` gained a vertex-state epoch and
the backend compared state pointer, epoch, input mask and SIMD mode.

HC cap120 10-second pair:

- off: 37.791 FPS.
- on: 39.267 FPS.
- mean change: about +3.9%.
- p99 changed from 31.007 to 34.939 ms.

This did not reproduce the hash-key gain and had worse tail latency. The epoch
increments also touch hot register-write paths, so the entire prototype was
reverted.

## Current conclusion

Cross-batch vertex-run reuse remains a high-priority structural idea, but the
state token must be:

- cheap enough for every draw;
- exactly equivalent to the full vertex-consumer state;
- instrumented with hit/miss and per-game regression metrics;
- verified against visible output before performance promotion.

Do not use a short-window HC gain alone to enable this path for TR/SO.

## Draw-boundary epoch candidate

A second epoch implementation moved generation increments to BEGIN/END vertex
flushes and inline-stream transitions. `VTX_STATS` reported about 67.5%
run-reuse hits on HardwareCrack and about 20.0% on TraceRoute.

The first performance comparison was invalid because its "reuse off" branch
also disabled the pre-existing `ix_can_continue` path. That artificially lowered
the baseline and produced the large apparent gains. The caller was corrected so
that an unset policy uses the original code path unchanged.

After correction, HardwareCrack cap120 10-second:

| Build | Mean FPS | p99 | Max |
|---|---:|---:|---:|
| true off | 35.977 | 32.579 ms | 42.648 ms |
| auto | 36.734 | 34.662 ms | 36.691 ms |

Mean change is only about +2.1%, below the 3% promotion threshold, and p99
regressed. All earlier run-reuse gains reported before this correction are
withdrawn.

## Visible-frame spot check

A TraceRoute off/on side-by-side showed the same board topology, HUD frames and
material layout. Laser phase and randomized decoration differed as expected
from separate gameplay windows; no missing mesh or obvious state-mixing was
visible.

For HardwareCrack, the auto-enabled final frame showed the complete native
board, units, HUD and colored tracks. The selected reuse-off captures were
black, so they were not a valid pixel oracle.

## Final decision

The complete run-reuse and vertex-epoch prototype was reverted from source.
The promising interaction is documented, but it does not have a valid state
token or repeatable performance margin and is not available as a default or
opt-in runtime path.
