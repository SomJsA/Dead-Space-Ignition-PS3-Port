#!/usr/bin/env python3
"""Decode the raw BC3 texture payload extracted from a SumoTool .stz."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from texture2ddecoder import decode_bc3


def decode_page(data: bytes, width: int, height: int) -> Image.Image:
    pixels = np.frombuffer(decode_bc3(data, width, height), dtype=np.uint8)
    pixels = pixels.reshape((height, width, 4))
    # texture2ddecoder returns BGRA for BC1/BC3.
    return Image.fromarray(pixels[:, :, [2, 1, 0, 3]], "RGBA")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("texture", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--width", type=int, required=True)
    parser.add_argument("--height", type=int, required=True)
    parser.add_argument("--pages", type=int, default=1)
    args = parser.parse_args()

    data = args.texture.read_bytes()
    page_size = args.width * args.height
    expected_size = page_size * args.pages
    if len(data) != expected_size:
        parser.error(
            f"{args.texture}: {len(data)} bytes does not match "
            f"{args.pages} page(s) of {args.width}x{args.height} BC3 "
            f"({expected_size} bytes)"
        )

    args.output.mkdir(parents=True, exist_ok=True)
    stem = args.texture.stem.removesuffix(".texture")
    for page_index in range(args.pages):
        start = page_index * page_size
        image = decode_page(data[start : start + page_size], args.width, args.height)
        suffix = f".page{page_index:02d}" if args.pages > 1 else ""
        output_path = args.output / f"{stem}{suffix}.png"
        image.save(output_path)
        print(f"wrote {image.width}x{image.height} {output_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
