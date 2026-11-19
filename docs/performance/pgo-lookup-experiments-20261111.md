# PGO and PPU lookup experiments - 2026-11-11

This record covers two evidence-driven experiments from the merged LLVM profile
of HardwareCrack, TraceRoute and SystemOverride. Both are private experiments;
neither changes the formal entry point.

## Profile collection

PGO instrumentation was built with the same gameplay options used by the
current 4K research baseline:

- `PORT_PERF_O3=ON`
- AVX2/FMA SPU runtime SIMD, scoped x86 RZ, host-order `shufb`
- geometry leaf registers, direct SPURS staging and workload compare cache
- address-filter and decode-cache paths

Raw profiles:

- `artifacts/pgo-20261111/raw/hc-*.profraw`
- `artifacts/pgo-20261111/raw/tr-*.profraw`
- `artifacts/pgo-20261111/raw/so-*.profraw`

Merged profile: `artifacts/pgo-20261111/merged.profdata` (19,126,320 bytes).

The instrumentation binary required a one-time 5-second in-process profile
flush because the measurement harness terminates the process before normal
LLVM atexit handling.

## Result: PGO-use rejected

| Scene | O3 baseline | PGO-use | Change |
|---|---:|---:|---:|
| HardwareCrack | 39.845 FPS | 30.504 FPS | -23.44% |
| TraceRoute | 60.006 FPS | 59.951 FPS | -0.09% |
| SystemOverride | 60.009 FPS | 60.000 FPS | -0.02% |

All rows are 10-second cap120 same-options smoke windows. The large HC
regression is enough to reject PGO-use for now. The PGO-generate build options
remain available only as profiling infrastructure.

## Profile hotspots

The profile's largest internal block counts include:

- `vm_mm_in`, `vm_mm_ok`, `vm_read32_mm`, `vm_mm_st_ok` and `vm_write64_mm`
- `ppu_lookup`, `ps3_indirect_call_impl` and `ps3_indirect_call`
- `rsx_disk_hash`
- `spu_ls_write128`, `spu_ls_read128`, `spu_x86_float_rz_active`

These are execution counts, not CPU-time percentages.

## Result: PPU lookup TLS cache rejected

A 32-entry per-thread generation-validated cache was added in front of the
open-addressed PPU function registry. Same-binary HardwareCrack cap120
10-second A/B:

| Lookup cache | Mean FPS | p99 | p999 | Max |
|---|---:|---:|---:|---:|
| Off | 36.944 | 34.846 ms | 39.692 ms | 40.441 ms |
| On | 37.518 | 36.401 ms | 38.910 ms | 39.178 ms |

Mean improved by about 1.55%, below the 3% promotion threshold, while p99
regressed. The source candidate was reverted.

Executable identity for the same-binary A/B:
`248a6e448b9c05193b171cb8ced6207b89389e7536c1111f38c461bdde41b032`.

## Result: PPU-only PGO-use rejected

The full PGO-use build regressed HC heavily, so a second experiment applied
`-fprofile-instr-use` only to the lifted PPU executable objects. Runtime and
backend code retained the normal O3 layout.

Both builds use `-march=native`, the same dynamic-kernel v5 manifest and the
same gameplay options.

HardwareCrack cap120 10-second:

| Build | Mean FPS | p99 | Max |
|---|---:|---:|---:|
| native + v5 | 37.912 | 32.112 ms | 45.077 ms |
| native + v5 + PPU PGO | 35.074 | 34.889 ms | 37.864 ms |

Change: about -7.49%. PPU-only PGO remains disabled; the profile layout does
not give a usable throughput result for this workload.
