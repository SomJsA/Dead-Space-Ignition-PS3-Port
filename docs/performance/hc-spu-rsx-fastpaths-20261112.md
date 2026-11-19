# HC SPU snapshot removal and RSX decoder inlining - 2026-11-12

> Resolution correction from the merge audit: the inspected sessions for the
> candidate EXEs below log `output=1280x720 scale=1`. The ~51.78 FPS result is
> a 720p experiment, not a native 4K baseline. See
> [merge audit](research-merge-20261112.md#分辨率勘误). Historical measurements
> remain below; new stress cohorts explicitly request and verify render scale.

## Starting point

The current-source baseline after the withdrawn indexed-run-reuse work was
`39.16 FPS` on the HardwareCrack 20-second ABBA window. Workload compare cache
raised that to `46.25 FPS`.

The next frozen starting point includes compare cache and retains all default
completion semantics:

- Build: `probe-freeze-wlc2-20261112`
- EXE SHA256:
  `1f7535ec50633c91bd02b832820bfcc355f00a7d1d77b51a7aae7e7b0bd04b8f`

## Removed unused completed-LS snapshot

`ps3_sampler_start` was run with `SPU_LSREAD_TRACE=1` from process startup
through HardwareCrack, TraceRoute, and SystemOverride gameplay. The trace
registers the first 12 chain-handle `sys_spu_thread_read_ls` calls and found
zero in all three scenes.

The existing completed-job path nevertheless copied `256 KiB` after every
SPURS job. A default-on CMake option now preserves that behavior:
`PORT_SPURS_JOB_LS_SNAPSHOT=ON`. The research candidate uses
`PORT_SPURS_JOB_LS_SNAPSHOT=OFF`, where no completed-store copy is retained
and chain-handle `read_ls` is explicitly unsupported.

HardwareCrack 20-second ABBA:

| Order | Build | Effective FPS | p99 ms | p99.9 ms | Max ms |
|---:|---|---:|---:|---:|---:|
| A1 | snapshot on | 40.97 | 38.09 | 120.35 | 128.02 |
| B1 | snapshot off | 48.32 | 28.84 | 31.82 | 32.12 |
| B2 | snapshot off | 49.90 | 25.34 | 31.93 | 32.08 |
| A2 | snapshot on | 42.37 | 33.44 | 37.04 | 37.84 |

Mean: `41.67 -> 49.11 FPS`, about `+17.9%`. The snapshot-on A1 round contained
a 128 ms outlier; it is retained rather than discarded.

TraceRoute and SystemOverride both stayed at a 60.00 FPS median, 60.00 minimum,
and 60.00 maximum over their 10-second candidate windows. Their full stderr
logs also contained zero `[spu-readls]` records.

## Rejected context reuse

Separately enabling `PORT_SPURS_JOB_CONTEXT_REUSE=ON` on top of the
snapshot-off candidate removed the per-job `256 KiB` context clear but
regressed severely:

| Order | Build | FPS | p99 ms |
|---:|---|---:|---:|
| A1 | context reuse off | 48.73 | 26.07 |
| B1 | context reuse on | 15.41 | 69.70 |
| B2 | context reuse on | 15.45 | 71.72 |
| A2 | context reuse off | 47.83 | 29.39 |

Mean: `48.28 -> 15.43 FPS`, about `-68%`. This independently rejects the
context/LS reuse design on the current runtime; it is not carried forward.

## Inlined float and half decoders

The PDB stack sampler placed the largest render executable-leaf group in
`rsx_fetch_attrib`. Disassembly showed the float and half paths still calling
out-of-line `rsx_rd_bef` / `rsx_rd_half_be` once per component.

The public functions retain their ABI. Internal always-inline helpers now
perform the identical byte swap and half conversion for the fetch loops.

This candidate does not enable the older SSSE3 vertex path.

HardwareCrack 20-second ABBA:

| Order | Build | Effective FPS | p99 ms | p99.9 ms | Max ms |
|---:|---|---:|---:|---:|---:|
| A1 | out-of-line decoders | 47.49 | 28.47 | 34.21 | 34.86 |
| B1 | inline decoders | 51.02 | 27.27 | 30.89 | 31.92 |
| B2 | inline decoders | 52.53 | 24.18 | 29.43 | 31.49 |
| A2 | out-of-line decoders | 47.51 | 30.15 | 32.10 | 35.07 |

Mean: `47.50 -> 51.78 FPS`, about `+9.0%`. Mean p99 improves from about
29.31 ms to 25.73 ms.

Candidate identity:

- EXE SHA256:
  `37e5813424ec6c347266c2a99c9c2648a2a1aa3111a1b7ccd1d9ec64cefe9591`
- PDB SHA256:
  `cc82fe18f6c985b73a3162f2865e9073018e59a075d6f8bc7e4412326931a0a2`

Vertex conversion oracle passed twice (normal and `VP_NOFREQ`) over 384,000
vertices, 24,576,000 float components, all formats, random/edge masks,
mapping changes, and four rounding modes:

```text
PASS vertices=384000 float_components=24576000 formats=all
masks=edge-and-random inline=1 mapping_changes=1 rounding_modes=4
```

Evidence: `artifacts/prepared-vertex-inline-20261112/`.

## Cumulative result and remaining gap

Cumulative HardwareCrack throughput from the fresh current-source baseline is
about `39.16 -> 51.78 FPS`, or `+32.2%`. The 120 Hz target still needs about
another `2.32x`.

The next structural priority remains the render thread. In the sampled HC
window, `rsx_fetch_attrib` was still the largest executable leaf even after
the inlining experiment. The next useful work is a draw-level attribute plan
that removes repeated offset, divisor, resolve, and type dispatch per vertex,
without adding the failed hash-heavy persistent cache.

## Follow-up rejections

The current best research candidate remains:

- workload compare-cache forced on;
- completed SPURS job LS snapshot disabled after all three tested scenes showed
  zero chain-handle `sys_spu_thread_read_ls` calls;
- RSX float/half decoder helpers inlined;
- prepared vertex plan off;
- SPURS job context reuse off.

The following follow-ups were measured and rejected:

| Candidate | HC result | Decision |
|---|---:|---|
| prepared vertex plan | 49.87 -> 47.47 FPS | -4.8%, keep off |
| VBMI replacing scoped RZ | 51.88 -> 35.05 FPS | -32.5%, keep RZ |
| enabled-only fetch | 48.44 -> 48.59 FPS | +0.3%, p99 worse |
| fixed type/size unrolling | 49.77 -> 47.89 FPS | -3.8% |
| missing-component-only constants | 51.15 -> 49.07 FPS | -4.1% |
| SRV descriptor cache | 50.21 -> 51.00 FPS | +1.6%, below 3% gate |
| whole-draw batch cache | 50.34 -> 40.57 FPS | -19% |
| index decode-only cache | 50.74 -> 45.43 FPS | -10.5% |
| `spu_shufb` high-bit fast return | 46.79 -> 47.19 FPS | +0.9%, noisy |
| cached `VTX_POS` off check | 50.02 -> 47.87 FPS | -4.3% |

`DSIGN_GEOMETRY_RZ_HOIST` was also rechecked across two independent ABBA
groups. Combined throughput was about `49.01 -> 50.79 FPS` (+3.6%) and average
p99 improved, but p99.9 regressed because two candidate rounds contained
~50 ms outliers. It remains an opt-in research build and is not folded into
the stable research baseline.

These results show that the current compact loops are highly sensitive to code
layout. More caching or branch layers do not help. The remaining credible
routes are structural:

1. GPU-side vertex decode / indexed upload to remove CPU vertex expansion.
2. A bounded CPU/GPU pipeline that overlaps FIFO processing and submission.
3. A dedicated RSX vertex path that writes only shader-required attributes and
   avoids the 256-byte `VPSlot` representation.
4. Further SPU gains only at proven job/function boundaries, not another
   context-reuse cache.

