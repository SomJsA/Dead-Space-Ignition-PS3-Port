# PS3 Route Archive Notice

## Decision

The PlayStation 3 route is archived. The Xbox 360 release is materially easier
to recompile and has become the active product route. No further PS3 feature or
performance work is planned in this repository.

Active Xbox 360 repository:
[SomJsA/Dead-Space-Ignition-Port](https://github.com/SomJsA/Dead-Space-Ignition-Port)

This is a code and research archive, not a release channel.

## What This Snapshot Preserves

- The `port/ds-ignition` integration layer, build configuration, stubs,
  Android entry point, launcher source, and small runtime metadata.
- The PS3 extraction, lifting, verification, profiling, and packaging scripts.
- Research notes and machine-readable evidence for PPU, SPU/SPURS, RSX,
  D3D12, Vulkan, audio, input, localization, and Android bring-up.
- The upstream patch and the exact external dependency revisions listed in
  `DEPENDENCIES.md`.
- Localization source and review outputs that are already part of the tracked
  workspace history.

## What This Snapshot Excludes

- Retail PKG/RAP files, `EBOOT.BIN`, decrypted `EBOOT.ELF`, and extracted game
  resources.
- Generated `recompiled/` and lifted SPU source, except the small registration
  shim needed by the project.
- Build directories, executables, shared libraries, APKs, PDBs, VM disks,
  profiles, crash dumps, and runtime logs.
- Third-party source checkouts and SDK downloads.
- User save data and Android test-save payloads.

## Reproducing the Archive State

The archived source was taken from local branch `codex/ds-ignition-bringup` at
commit `8c56dad`, with the then-current uncommitted source fixes overlaid. The
original Git history is intentionally not included because it contains large
binary build products. This repository starts with one clean snapshot commit.

Use `DEPENDENCIES.md` to restore the external toolchain. A game copy must be
supplied locally; it is never part of this repository.

## Local Cleanup

Archiving does not delete or rewrite the original local branch. Local branch
cleanup is a separate operation and should only happen after confirming that
this snapshot contains every file worth retaining.
