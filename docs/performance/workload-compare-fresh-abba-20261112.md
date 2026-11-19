# Fresh workload compare-cache ABBA - 2026-11-12

> Resolution correction: candidate sessions `hc-stress-120-cab-20261112` and
> `hc-stress-120-cba-20261112` log `output=1280x720 scale=1`. These numbers are
> 720p CPU-path measurements, not native 4K results. See the
> [merge audit](research-merge-20261112.md#分辨率勘误).

## Why this experiment was rerun

The previous `build-native-image2-v5-20261112/DSIgnitionProbe.exe` was older
than the rebuilt main executable in the same directory. It could still contain
the withdrawn indexed-run-reuse code. A new Probe and matching PDB were built
from the current source before taking any new baseline:

- Baseline EXE SHA256:
  `b187add1d47e722f63547bf4f38814282362556dfc559e2c769be071211869cb`
- Baseline PDB SHA256:
  `bf4bcfdfbbc881249b1200cd98df4b4bb11ed2fe62b87f53664fbf8dd0f40055`
- Build: `build-native-image2-v5-probe2-20261112`

The candidate is the same build configuration with
`PORT_SPU_WORKLOAD_COMPARE_CACHE=ON` and
`PORT_SPU_WORKLOAD_COMPARE_CACHE_FORCE=ON`:

- Candidate EXE SHA256:
  `1f7535ec50633c91bd02b832820bfcc355f00a7d1d77b51a7aae7e7b0bd04b8f`
- Candidate PDB SHA256:
  `c70425249b37796c1ec3c4cd5124b27e623285cb7039d9e1459cb349f17afd2d`
- Build: `build-native-image2-v5-wlc2-20261112`

## Sampling correction

The earlier HLE-callsite table that placed `func_0001135C` and
`func_000397D4` at the top was not a CPU-time profile. Those callsites were
in-flight while the guest was sleeping.

A 2 ms `PS3_SAMPLE_MAIN` trace and a PDB-symbolized native stack sample agree:

- `func_00013F60` is mostly `precise_host_wait` (776 of 1167 samples).
- The render thread spends its executable-time leaves in
  `rsx_fetch_attrib`, `upload_tris_vp_ix`, `srv_write_ex`, and related RSX work.
- The SPU worker spends a measurable share in
  `spu_workload_content_hash`, `spu_context_init`, and the completed-LS copy.

Evidence:

- `artifacts/hc-stress-120-fpa-20261112-stack-symbols4.json`
- `artifacts/probe-20261112-042806-845.stderr.log`

## HardwareCrack 20-second ABBA

All runs used the same 1x guest clock, cap120, six-reflector HardwareCrack
layout, stress input, native resolution settings, shader preload, precise
sleep, direct SPURS staging, and image-2 v5 runtime flags. No stack sampler
was attached during the timed window.

| Order | Build | Effective FPS | p99 ms | p99.9 ms | Max ms | Worst 1 s presents |
|---:|---|---:|---:|---:|---:|---:|
| A1 | baseline | 39.14 | 35.10 | 40.08 | 40.67 | 37 |
| B1 | compare cache | 49.08 | 33.16 | 35.95 | 36.83 | 48 |
| B2 | compare cache | 43.41 | 35.93 | 39.04 | 40.86 | 43 |
| A2 | baseline | 39.18 | 34.27 | 37.18 | 37.47 | 38 |

Means:

- Baseline: 39.16 FPS.
- Compare cache: 46.25 FPS.
- Change: about +18.1%.
- The slower compare-cache round is still about +10.9% over baseline.

The candidate therefore clears the 3% promotion threshold. The p99 mean is
effectively unchanged, while p99.9 and max improve in one candidate round and
regress in the other. Those outliers remain recorded.

Raw evidence:

- `artifacts/hc-stress-120-baa-20261112-measurement-playing.json`
- `artifacts/hc-stress-120-cab-20261112-measurement-playing.json`
- `artifacts/hc-stress-120-cba-20261112-measurement-playing.json`
- `artifacts/hc-stress-120-bab-20261112-measurement-playing.json`

## Correctness

The existing exact-byte cache test passed:

```text
test_spu_workload_masked: ok
PASS real workload fingerprint path: all-byte mutation, ownership, size,
eviction, OOM fallback, protected tails, 8192 concurrent reads with runtime
switching
```

Evidence: `artifacts/workload-compare-test-20261112/run.log`.

## Decision and next bottleneck

Promote workload compare cache to the 120 Hz research candidate. It is not a
play-release change by itself and it does not make HardwareCrack close to
120 Hz. The measured gain is real but leaves roughly another 2.6x.

The next SPU targets are now concrete:

1. The completed-job snapshot performs a `256 KiB` copy after every job.
   Preserve `sys_spu_thread_read_LS` semantics without paying that copy when
   the handle is never read.
2. `spu_context_init` clears the embedded `256 KiB` local store on every job.
   A context/LS reuse design must prove zero-page semantics and avoid the
   regressions seen in v23-v26.
3. The render thread remains the other major constraint:
   `rsx_fetch_attrib` dominates executable leaves, with
   `upload_tris_vp_ix` and GPU fence waits behind it.

