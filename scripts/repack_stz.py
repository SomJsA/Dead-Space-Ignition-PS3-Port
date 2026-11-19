#!/usr/bin/env python3
"""Rebuild SumoTool .stz containers and verify byte-exact round trips."""

from __future__ import annotations

import argparse
from pathlib import Path
import struct
import sys
import zlib

from extract_stz import HEADER_SIZE, INDEX_FORMAT, StzBundle, load_stz


def align_up(value: int, alignment: int) -> int:
    return (value + alignment - 1) // alignment * alignment


def replacement_bytes(
    original: bytes, replacement_path: Path | None
) -> bytes:
    return replacement_path.read_bytes() if replacement_path else original


def build_stz(
    original: bytes,
    bundle: StzBundle,
    ptex_raw: bytes,
    relo_raw: bytes,
    texture_raw: bytes,
    *,
    level: int = 9,
    allow_reflow: bool = False,
    alignment: int = 16,
) -> bytes:
    header = list(bundle.header)
    ptex_start = header[0]
    relo_start = header[12]
    texture_start = header[15]

    ptex_slot = relo_start - ptex_start
    relo_slot = texture_start - relo_start
    texture_slot = len(original) - texture_start

    ptex_compressed = zlib.compress(ptex_raw, level)
    relo_compressed = zlib.compress(relo_raw, level)
    texture_compressed = zlib.compress(texture_raw, level) if texture_raw else b""

    unchanged = (
        ptex_raw == bundle.ptex
        and relo_raw == bundle.relo
        and texture_raw == bundle.texture
    )
    if unchanged:
        return original

    fits_original_layout = (
        len(ptex_compressed) <= ptex_slot
        and len(relo_compressed) <= relo_slot
        and len(texture_compressed) <= texture_slot
    )
    if not fits_original_layout and not allow_reflow:
        raise ValueError(
            "replacement payloads exceed the original slots; rerun with "
            "--allow-reflow"
        )

    if fits_original_layout:
        out_ptex_start = ptex_start
        out_relo_start = relo_start
        out_texture_start = texture_start
    else:
        out_ptex_start = HEADER_SIZE
        out_relo_start = align_up(out_ptex_start + len(ptex_compressed), alignment)
        out_texture_start = align_up(
            out_relo_start + len(relo_compressed), alignment
        )

    header[0] = out_ptex_start
    header[3] = out_ptex_start
    header[6] = out_ptex_start
    header[9] = out_ptex_start
    header[10] = len(ptex_raw)
    header[11] = len(ptex_compressed)
    header[12] = out_relo_start
    header[13] = len(relo_raw)
    header[14] = len(relo_compressed)
    header[15] = out_texture_start
    header[16] = len(texture_raw)
    header[17] = len(texture_compressed)

    output = bytearray(struct.pack(INDEX_FORMAT, *header))
    output.extend(ptex_compressed)
    output.extend(b"\0" * (out_relo_start - len(output)))
    output.extend(relo_compressed)
    output.extend(b"\0" * (out_texture_start - len(output)))
    output.extend(texture_compressed)

    if fits_original_layout:
        # Keep any original zero-padding or tail bytes so unchanged payloads
        # reproduce the file byte-for-byte.
        original_tail = original[len(output) :]
        output.extend(original_tail)
    return bytes(output)


def repack_one(
    source: Path,
    destination: Path,
    *,
    ptex_path: Path | None,
    relo_path: Path | None,
    texture_path: Path | None,
    allow_reflow: bool,
    level: int,
    alignment: int,
) -> bool:
    original = source.read_bytes()
    bundle = load_stz(source)
    ptex_raw = replacement_bytes(bundle.ptex, ptex_path)
    relo_raw = replacement_bytes(bundle.relo, relo_path)
    texture_raw = replacement_bytes(bundle.texture, texture_path)
    packed = build_stz(
        original,
        bundle,
        ptex_raw,
        relo_raw,
        texture_raw,
        level=level,
        allow_reflow=allow_reflow,
        alignment=alignment,
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(packed)
    return packed == original


def verify_directory(source_dir: Path) -> int:
    paths = sorted(source_dir.glob("*.stz"))
    if not paths:
        raise ValueError(f"no .stz files under {source_dir}")
    failures: list[str] = []
    for path in paths:
        try:
            original = path.read_bytes()
            bundle = load_stz(path)
            rebuilt = build_stz(
                original,
                bundle,
                bundle.ptex,
                bundle.relo,
                bundle.texture,
            )
            if rebuilt != original:
                failures.append(
                    f"{path.name}: rebuilt {len(rebuilt)} bytes, "
                    f"original {len(original)} bytes"
                )
        except Exception as exc:
            failures.append(f"{path.name}: {exc}")
    print(f"verified {len(paths) - len(failures)}/{len(paths)} files byte-exact")
    for failure in failures:
        print(f"FAIL {failure}")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    verify_parser = subparsers.add_parser("verify")
    verify_parser.add_argument("source_dir", type=Path)

    pack_parser = subparsers.add_parser("pack")
    pack_parser.add_argument("source", type=Path)
    pack_parser.add_argument("destination", type=Path)
    pack_parser.add_argument("--payload-dir", type=Path)
    pack_parser.add_argument("--ptex", type=Path)
    pack_parser.add_argument("--relo", type=Path)
    pack_parser.add_argument("--texture", type=Path)
    pack_parser.add_argument("--allow-reflow", action="store_true")
    pack_parser.add_argument("--level", type=int, default=9, choices=range(0, 10))
    pack_parser.add_argument("--alignment", type=int, default=16)

    args = parser.parse_args()
    if args.command == "verify":
        return verify_directory(args.source_dir)

    stem = args.source.stem
    payload_dir = args.payload_dir
    ptex_path = args.ptex
    relo_path = args.relo
    texture_path = args.texture
    if payload_dir:
        ptex_path = ptex_path or payload_dir / f"{stem}.ptex.bin"
        relo_path = relo_path or payload_dir / f"{stem}.relo.bin"
        texture_path = texture_path or payload_dir / f"{stem}.texture.bin"
        ptex_path = ptex_path if ptex_path.is_file() else None
        relo_path = relo_path if relo_path.is_file() else None
        texture_path = texture_path if texture_path.is_file() else None

    exact = repack_one(
        args.source,
        args.destination,
        ptex_path=ptex_path,
        relo_path=relo_path,
        texture_path=texture_path,
        allow_reflow=args.allow_reflow,
        level=args.level,
        alignment=args.alignment,
    )
    print(f"wrote {args.destination}")
    print("input and output are byte-identical" if exact else "output was modified")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
