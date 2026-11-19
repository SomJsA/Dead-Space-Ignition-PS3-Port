#!/usr/bin/env python3
"""Extract the project's PS3 game ZIP while preserving its GB18030 names."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import sys
import zipfile


def decoded_name(info: zipfile.ZipInfo) -> str:
    """Undo Python's CP437 fallback for archives created with GBK names."""
    name = info.filename
    if info.flag_bits & 0x800:
        return name
    try:
        return name.encode("cp437").decode("gb18030")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name


def safe_destination(root: Path, name: str) -> Path:
    parts = [part for part in name.replace("\\", "/").split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise ValueError(f"unsafe archive path: {name!r}")
    destination = root.joinpath(*parts).resolve()
    if os.path.commonpath((root.resolve(), destination)) != str(root.resolve()):
        raise ValueError(f"archive path escapes destination: {name!r}")
    return destination


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    archive = args.archive.resolve()
    destination = args.destination.resolve()
    if not archive.is_file():
        parser.error(f"archive not found: {archive}")

    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        entries = bundle.infolist()
        for info in entries:
            target = safe_destination(destination, decoded_name(info))
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if target.exists() and not args.force:
                raise FileExistsError(f"target exists (use --force): {target}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(info) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output, length=1024 * 1024)
            print(f"{info.file_size:>12}  {target.relative_to(destination)}")

    print(f"extracted {len(entries)} entries to {destination}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
