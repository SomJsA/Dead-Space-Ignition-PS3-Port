#!/usr/bin/env python3
"""Summarize the object and keyframe tables inside a SumoTool PTEX blob."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import struct
import sys


MAGIC = b"D3\x22\x11"


@dataclass(frozen=True)
class SceneObject:
    kind: str
    property_offset: int
    flags: int
    hash: int


@dataclass(frozen=True)
class Keyframe:
    hash: int
    data_offset: int
    count: int
    flags: int
    start: float
    end: float


def find_unique(data: bytes, needle: bytes) -> int:
    positions: list[int] = []
    start = 0
    while True:
        pos = data.find(needle, start)
        if pos < 0:
            break
        positions.append(pos)
        start = pos + 1
    if len(positions) != 1:
        raise ValueError(f"expected one {needle!r}, found {len(positions)}")
    return positions[0]


def parse_scene_objects(data: bytes, count: int) -> list[SceneObject]:
    objs_offset = find_unique(data, b"OBJS")
    records_offset = objs_offset + 16
    objects: list[SceneObject] = []
    for index in range(count + 1):
        offset = records_offset + index * 16
        kind_raw, property_offset, flags, object_hash = struct.unpack_from(
            ">4sIII", data, offset
        )
        try:
            kind = kind_raw.decode("ascii")
        except UnicodeDecodeError:
            kind = ""
        objects.append(SceneObject(kind, property_offset, flags, object_hash))
    return objects


def parse_keyframes(data: bytes) -> tuple[int, int, list[Keyframe]]:
    kfrm_offset = find_unique(data, b"KFRM")
    chunk_size, payload_size = struct.unpack_from(">II", data, kfrm_offset + 4)
    count = struct.unpack_from(">I", data, kfrm_offset + 16)[0]
    records_offset = kfrm_offset + 20
    keyframes: list[Keyframe] = []
    for index in range(count):
        offset = records_offset + index * 20
        object_hash, data_offset, packed, start, end = struct.unpack_from(
            ">IIIff", data, offset
        )
        keyframes.append(
            Keyframe(
                object_hash,
                data_offset,
                packed >> 16,
                packed & 0xFFFF,
                start,
                end,
            )
        )
    expected_size = count + (records_offset - kfrm_offset)
    if chunk_size < expected_size:
        raise ValueError(
            f"KFRM table needs at least {expected_size} bytes, chunk has {chunk_size}"
        )
    return kfrm_offset, payload_size, keyframes


def inspect(data: bytes) -> None:
    kfrm_offset, payload_size, keyframes = parse_keyframes(data)
    objects = parse_scene_objects(data, len(keyframes))
    by_hash = {obj.hash: obj for obj in objects}

    print(f"PTEX size: {len(data)}")
    print(f"KFRM: offset=0x{kfrm_offset:X} payload={payload_size}")
    print(f"keyframe records: {len(keyframes)}")
    print("object types:", dict(Counter(obj.kind or "<????>" for obj in objects)))

    print("\nfirst 25 keyframes:")
    for index, keyframe in enumerate(keyframes[:25]):
        obj = by_hash.get(keyframe.hash)
        kind = obj.kind if obj else "?"
        print(
            f"{index:4} hash={keyframe.hash:08X} type={kind:<4} "
            f"data=0x{keyframe.data_offset:06X} count={keyframe.count:>2} "
            f"flags={keyframe.flags:04X} range={keyframe.start:.4f}..{keyframe.end:.4f}"
        )

    offsets = [keyframe.data_offset for keyframe in keyframes]
    print(
        f"\ndata offsets: min=0x{min(offsets):X} max=0x{max(offsets):X} "
        f"payload=0x{payload_size:X}"
    )
    print(f"packed high counts: {dict(Counter(k.count for k in keyframes))}")
    print(f"packed low flags:  {dict(Counter(k.flags for k in keyframes))}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("ptex", type=Path)
    args = parser.parse_args()
    inspect(args.ptex.read_bytes())
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
