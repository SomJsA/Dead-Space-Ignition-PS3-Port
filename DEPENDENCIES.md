# External Dependencies

The archive does not vendor downloaded tools, SDKs, or third-party source
checkouts. Restore them beside this repository using the revisions below.

## Primary Toolchain

| Dependency | Revision | Purpose |
|---|---|---|
| [ps3recomp](https://github.com/sp00nznet/ps3recomp) | `v0.18.0`, commit `4e8f3ca` | PPU/SPU lifting and runtime |
| LLVM / `clang-cl` | `23.1.4` | Windows host build |
| [PyKG](https://github.com/AphelionWasTaken/PyKG) | `v0.0.6` | PS3 PKG inspection and extraction |
| [PS3DK](https://github.com/FirebirdTA01/PS3DK) | `v0.27.0` host tools | Optional PS3-side development |
| RPCS3 | Local portable build | Headless installation and decryption |

Expected local paths:

```text
third_party/SDL2/       SDL2 source checkout
tools/ps3recomp/        ps3recomp source checkout
tools/ps3recomp-sdk/    ps3recomp Windows SDK
tools/pkg-tools/PyKG/   PyKG checkout
tools/ps3dk/            Optional PS3DK tools
```

Ignored directories are intentionally absent from Git. See `tools/README.md`
for the original checksums and setup notes.

## Android Build Inputs

- Android SDK and NDK as configured by the local Gradle installation.
- SDL2 source in `third_party/SDL2`.
- `ps3recomp` and its Windows SDK.
- The ignored lifted PPU/SPU outputs generated from a legally owned local game.
- Local shader compiler outputs and generated Android build products.

The Android application source is preserved, but `local.properties`, Gradle
caches, native object trees, APKs, and generated lifted code are excluded.

## Traceability

The original workspace records exact binaries, hashes, compiler flags, and
experiment results under `docs/performance/`. Those documents are the authority
for archive-state claims. This repository does not promote experimental
settings to release status.
