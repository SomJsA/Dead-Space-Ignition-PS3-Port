#!/usr/bin/env python3
"""Inventory text-bearing fields in SumoTool .stz resources."""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path
import struct
import sys

from analyze_ptex_scene import parse_keyframes, parse_scene_objects
from extract_stz import load_stz


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--suffix",
        default="_en",
        help="only scan names ending with this suffix before .stz (default: _en)",
    )
    args = parser.parse_args()

    paths = sorted(
        path
        for path in args.source_dir.glob(f"*{args.suffix}.stz")
        if path.is_file()
    )
    if not paths:
        parser.error(f"no *{args.suffix}.stz files under {args.source_dir}")

    rows: list[dict[str, object]] = []
    for path in paths:
        try:
            bundle = load_stz(path)
            has_keyframes = b"KFRM" in bundle.ptex
            if has_keyframes:
                _, _, keyframes = parse_keyframes(bundle.ptex)
                objects = parse_scene_objects(bundle.ptex, len(keyframes))
                kinds = Counter(obj.kind for obj in objects)
                object_count: int | str = len(objects)
                text_count: int | str = kinds.get("TEXT", 0)
                texture_count: int | str = kinds.get("TXTR", 0)
                group_count: int | str = kinds.get("GROP", 0)
            else:
                objects = []
                kinds = Counter()
                object_count = ""
                text_count = bundle.ptex.count(b"TEXT")
                texture_count = ""
                group_count = ""
            texture_pages = (
                struct.unpack_from(">I", bundle.ptex, 0x14)[0]
                if has_keyframes and len(bundle.ptex) >= 0x18
                else 0
            )
            rows.append(
                {
                    "file": path.name,
                    "object_count": object_count,
                    "text_count": text_count,
                    "texture_count": texture_count,
                    "group_count": group_count,
                    "texture_pages": texture_pages,
                    "ptex_bytes": len(bundle.ptex),
                    "relo_bytes": len(bundle.relo),
                    "texture_raw_bytes": len(bundle.texture),
                    "note": "" if has_keyframes else "static SCNE/TEXT resource",
                    "error": "",
                }
            )
        except Exception as exc:
            rows.append({"file": path.name, "note": "", "error": str(exc)})

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "file",
        "object_count",
        "text_count",
        "texture_count",
        "group_count",
        "texture_pages",
        "ptex_bytes",
        "relo_bytes",
        "texture_raw_bytes",
        "note",
        "error",
    ]
    with args.output.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)

    text_files = sum(int(row.get("text_count") or 0) > 0 for row in rows)
    errors = sum(bool(row.get("error")) for row in rows)
    print(f"scanned {len(rows)} .stz files")
    print(f"text-bearing files: {text_files}")
    print(f"errors: {errors}")
    print(f"wrote {args.output}")
    return 1 if errors else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
