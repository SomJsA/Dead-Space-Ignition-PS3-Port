"""Read original v7 Hardware Crack boards without changing game resources.

The original EBOOT's factory at 0x82BDC (jump table 0x82D20) supplies the
class names below. Runtime grid observations independently matched all 31
authored parts of hack_1_5. Trailing serialized capacity is not active data.
This is an inspection format, not a replacement for the native beam simulation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct


FACTORY_NAMES = {
    0: "Laser", 1: "Laser", 2: "TwoSidedMirror", 3: "HardwareComponent",
    4: "Receiver", 5: "Receiver", 6: "Receiver", 7: "Projector",
    8: "Laser", 9: "Capacitor", 10: "AutoReflector",
    11: "HardwareDoubleComponent", 12: "Laser", 13: "Receiver",
    14: "Receiver", 15: "Receiver", 16: "TwoSidedMirror",
    17: "Projector", 18: "TwoSidedMirror", 19: "Projector",
}


def read_level(path: Path) -> dict:
    data = path.read_bytes()
    if len(data) < 44:
        raise ValueError(f"{path.name}: truncated header")
    version, width, height, count = struct.unpack_from(">HBBI", data)
    if version != 7:
        raise ValueError(f"{path.name}: unsupported version {version}; preserve it")
    if not (1 <= width <= 20 and 1 <= height <= 20 and 0 < count <= 400):
        raise ValueError(f"{path.name}: invalid dimensions/part count")
    if 44 + count * 52 > len(data):
        raise ValueError(f"{path.name}: truncated active part array")
    parts = []
    grid = [[".."] * width for _ in range(height)]
    for index in range(count):
        offset = 44 + index * 52
        kind, angle, field8 = struct.unpack_from(">IfI", data, offset)
        x, y = data[offset + 12:offset + 14]
        if kind not in FACTORY_NAMES or not math.isfinite(angle):
            raise ValueError(f"{path.name}: unsupported active part {index}")
        if not (x < width and y < height):
            raise ValueError(f"{path.name}: active part {index} outside board")
        parts.append({"index": index, "type": kind,
                      "native_class": FACTORY_NAMES[kind],
                      "authored_radians": angle,
                      "authored_degrees": math.degrees(angle),
                      "field8": field8, "x": x, "y": y})
        grid[y][x] = f"{kind:02d}"
    return {"file": str(path.resolve()), "sha256": hashlib.sha256(data).hexdigest(),
            "version": version, "width": width, "height": height,
            "active_part_count": count,
            "ignored_trailing_bytes": len(data) - (44 + count * 52),
            "header_u32_8_24": list(struct.unpack_from(">5I", data, 8)),
            "header_i16_28_34": list(struct.unpack_from(">4h", data, 28)),
            "parts": parts, "grid_y_rows": [" ".join(row) for row in grid]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    files = (sorted(args.input.glob("*.crack")) if args.input.is_dir()
             else [args.input])
    levels, unsupported = [], []
    for path in files:
        version = struct.unpack_from(">H", path.read_bytes())[0]
        if version != 7:
            unsupported.append({"file": str(path.resolve()), "version": version})
        else:
            levels.append(read_level(path))
    report = {"kind": "read-only original Hardware Crack v7 inventory",
              "native_factory": "0x82BDC", "jump_table": "0x82D20",
              "class_names_verified_elf_sha256":
                  "9b912b568c105e18b51b22199d4e37a61e9859ef7f903e47fee4c28082c4c140",
              "levels": levels, "unsupported_preserved": unsupported,
              "beam_simulation_reimplemented": False,
              "source_files_modified": False}
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(json.dumps({"output": str(args.out.resolve()), "levels": len(levels),
                      "unsupported_preserved": len(unsupported)}))


if __name__ == "__main__":
    main()
