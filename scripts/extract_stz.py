#!/usr/bin/env python3
"""Inspect and extract Eurocom/SumoTool .stz resource bundles.

An .stz file starts with a 72-byte, big-endian index and contains three
payloads:

* PTEX scene metadata
* RELO relocation/tables
* one raw, PS3-ready texture blob

The first two payloads are independent zlib streams. The texture payload is
stored without an additional container header.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import struct
import sys
import zlib


HEADER_SIZE = 72
INDEX_FORMAT = ">18I"


@dataclass(frozen=True)
class Payload:
    name: str
    offset: int
    raw_size: int
    stored_size: int


@dataclass(frozen=True)
class StzBundle:
    path: Path
    header: tuple[int, ...]
    ptex: bytes
    relo: bytes
    texture: bytes

    @property
    def payloads(self) -> tuple[Payload, Payload, Payload]:
        header = self.header
        return (
            Payload("ptex", header[0], header[10], header[11]),
            Payload("relo", header[12], header[13], header[14]),
            Payload("texture", header[15], header[16], header[17]),
        )


def decompress_payload(data: bytes, offset: int, expected_size: int) -> bytes:
    decoder = zlib.decompressobj()
    result = decoder.decompress(data[offset:])
    if not decoder.eof:
        raise ValueError(f"truncated zlib stream at 0x{offset:X}")
    if len(result) != expected_size:
        raise ValueError(
            f"zlib stream at 0x{offset:X} produced {len(result)} bytes, "
            f"expected {expected_size}"
        )
    return result


def load_stz(path: Path) -> StzBundle:
    data = path.read_bytes()
    if len(data) < HEADER_SIZE:
        raise ValueError(f"{path}: shorter than {HEADER_SIZE}-byte header")

    header = struct.unpack_from(INDEX_FORMAT, data)
    if header[0] != HEADER_SIZE:
        raise ValueError(f"{path}: unsupported header offset {header[0]}")

    ptex = decompress_payload(data, header[0], header[10])
    relo = decompress_payload(data, header[12], header[13])

    texture_offset = header[15]
    texture_size = header[16]
    texture_stored_size = header[17]
    if texture_size == 0:
        texture = b""
    else:
        texture_end = texture_offset + texture_stored_size
        if texture_end > len(data):
            raise ValueError(
                f"{path}: texture stream ends at 0x{texture_end:X}, "
                f"past file size 0x{len(data):X}"
            )
        texture_stream = data[texture_offset:texture_end]
        if len(texture_stream) != texture_stored_size:
            raise ValueError(
                f"{path}: texture stream has {len(texture_stream)} stored bytes, "
                f"expected {texture_stored_size}"
            )
        texture = decompress_payload(texture_stream, 0, texture_size)

    return StzBundle(path, header, ptex, relo, texture)


def iter_magic(data: bytes, magic: bytes) -> list[int]:
    offsets: list[int] = []
    start = 0
    while True:
        offset = data.find(magic, start)
        if offset < 0:
            return offsets
        offsets.append(offset)
        start = offset + 1


def inspect_bundle(bundle: StzBundle) -> None:
    print(bundle.path.name)
    print(f"  header: {' '.join(f'{value:08X}' for value in bundle.header)}")
    for payload in bundle.payloads:
        print(
            f"  {payload.name:<7} offset=0x{payload.offset:08X} "
            f"raw={payload.raw_size:>10} stored={payload.stored_size:>10}"
        )

    for label, data in (("PTEX", bundle.ptex), ("RELO", bundle.relo)):
        if not data:
            continue
        print(f"  {label} first bytes: {data[:16].hex(' ')}")
        for magic in (
            b"PTEX",
            b"KFRM",
            b"RELO",
            b"OBJS",
            b"SCNE",
            b"TEXT",
            b"GROP",
            b"GORD",
            b"SCIS",
        ):
            offsets = iter_magic(data, magic)
            if offsets:
                preview = ", ".join(f"0x{offset:X}" for offset in offsets[:12])
                suffix = " ..." if len(offsets) > 12 else ""
                print(f"    {magic.decode('ascii'):4} x{len(offsets):<4} {preview}{suffix}")


def write_payloads(bundle: StzBundle, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = bundle.path.stem
    (output_dir / f"{stem}.ptex.bin").write_bytes(bundle.ptex)
    (output_dir / f"{stem}.relo.bin").write_bytes(bundle.relo)
    if bundle.texture:
        (output_dir / f"{stem}.texture.bin").write_bytes(bundle.texture)
    print(f"wrote {stem} payloads to {output_dir}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument(
        "--extract",
        type=Path,
        metavar="DIR",
        help="write decompressed PTEX/RELO and raw texture payloads",
    )
    args = parser.parse_args()

    for path in args.paths:
        bundle = load_stz(path)
        inspect_bundle(bundle)
        if args.extract:
            write_payloads(bundle, args.extract)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
