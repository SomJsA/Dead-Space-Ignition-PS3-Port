"""Inventory the whole USRDIR and expose script/image candidates for review.

This does not rewrite scripts or treat OCR as native TEXT. Original resources
remain read-only; extracted pictures are disposable evidence with source hashes.
"""
from __future__ import annotations

import argparse
from collections import Counter
import io
import json
import math
from pathlib import Path
import re
import struct

from PIL import Image

try:
    from .formats import Bundle, chunk_map, read_fonts, read_images, read_texts, sha
except ImportError:
    from formats import Bundle, chunk_map, read_fonts, read_images, read_texts, sha


def cstring(data: bytes, at: int) -> str:
    if not 0 <= at < len(data):
        raise ValueError("Script string pointer outside bundle")
    end = data.index(0, at)
    return data[at:end].decode("ascii")


def script_members(data: bytes) -> list[dict]:
    if data[:8] != b"smospkg2":
        raise ValueError("Unknown SBN package magic")
    stride, count = struct.unpack_from(">II", data, 8)
    if stride != 32 or 40 + count * stride > len(data):
        raise ValueError("Invalid SBN member table")
    result = []
    for i in range(count):
        at = 40 + i * stride
        name_at, code_at = at + 20, at + 28
        name = name_at + struct.unpack_from(">i", data, name_at)[0]
        code = code_at + struct.unpack_from(">i", data, code_at)[0]
        if data[code:code + 8] != b"smosbinB":
            raise ValueError("SBN member does not point to bytecode")
        result.append({"name": cstring(data, name), "code": code})
    # Multiple named exports may alias the same bytecode (displayoptions and
    # endofgame do so in this release). Read that range once; retain all names.
    grouped = {}
    for member in result:
        grouped.setdefault(member["code"], []).append(member["name"])
    result = [{"name": names[0], "aliases": names, "code": code}
              for code, names in sorted(grouped.items())]
    for i, member in enumerate(result):
        member["end"] = result[i + 1]["code"] if i + 1 < len(result) else len(data)
    return result


def script_classification(text: str, member: str, matches: list[str]) -> str:
    if matches:
        return "与原生 TEXT 原文相同；候选用途仍需核对"
    if re.search(r"[\\/_]|\.smos$", text) or not re.search(r"[A-Za-z]{2}", text):
        return "标识符/路径/非自然语言候选"
    if re.match(r"^(Playing |Setting player |Delaying spawning|New current|Time[: ]|Time Taken|Converted Time|\[MC\])", text) or '=' in text or text.startswith(' Set the presence'):
        return "调试日志候选"
    if member == "savedata" and re.fullmatch(r"Act [0-9A-Za-z]+", text):
        return "存档章节标识候选"
    if member in ("main", "game_prototype") and ' ' in text:
        return "开发测试菜单候选"
    if " " in text and re.search(r"[A-Za-z]{2}", text) and not re.search(r"[\\/_]|\.smos$", text):
        return "脚本界面/查找键候选；尚未证明可见"
    return "标识符/路径/非自然语言候选"


def decode_texture(bundle: Bundle, desc: dict) -> Image.Image:
    fmt = desc["gcm"][0] & 0x9f
    width, height = struct.unpack_from(">HH", desc["gcm"], 8)
    if not width or not height or width > 4096 or height > 4096:
        raise ValueError("Unsupported texture dimensions")
    offset = desc["offset"]
    if fmt in (0x86, 0x87, 0x88):
        block_size = 8 if fmt == 0x86 else 16
        size = ((width + 3) // 4) * ((height + 3) // 4) * block_size
        raw = bundle.texture[offset:offset + size]
        if len(raw) != size:
            raise ValueError("Compressed page exceeds texture stream")
        fourcc = {0x86: b"DXT1", 0x87: b"DXT3", 0x88: b"DXT5"}[fmt]
        header = [124, 0x81007, height, width, size, 0, 0] + [0] * 11
        header += [32, 4, int.from_bytes(fourcc, "little"), 0, 0, 0, 0, 0]
        header += [0x1000, 0, 0, 0, 0]
        with Image.open(io.BytesIO(b"DDS " + struct.pack("<31I", *header) + raw)) as source:
            return source.convert("RGBA")
    if fmt == 0x85:
        if not desc["gcm"][0] & 0x20:
            raise ValueError("Swizzled uncompressed texture requires a separate decoder")
        pitch = struct.unpack_from(">I", desc["gcm"], 16)[0] or width * 4
        raw = bundle.texture[offset:offset + pitch * height]
        if len(raw) != pitch * height:
            raise ValueError("Linear page exceeds texture stream")
        return Image.frombytes("RGBA", (width, height), raw, "raw", "ARGB", pitch)
    raise ValueError(f"Unsupported GCM texture format {fmt:02X}")


def audit(catalog_path: Path, out: Path) -> dict:
    if out.exists():
        raise FileExistsError("Existing audit evidence is preserved; choose a new directory")
    catalog = json.loads(catalog_path.read_text(encoding="utf-8-sig"))
    root = Path(catalog["source_root"]).parents[1]
    exact = {}
    for row in catalog["records"]:
        exact.setdefault(row["source"], []).append(row["id"])
    out.mkdir(parents=True)
    pictures = out / "images"
    pictures.mkdir()
    files, literals, images, text_resources = [], [], [], []
    known_text_paths = {r["target_path"] for r in catalog["resources"]}
    seen_pictures = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        # Largest movie is ~100 MB: hash one file at a time, never print bytes.
        data = path.read_bytes()
        digest = sha(data)
        files.append({"file": rel, "bytes": len(data), "sha256": digest,
                      "kind": path.suffix.lower().lstrip(".")})
        if path.suffix.lower() == ".sbn":
            for member in script_members(data):
                for match in re.finditer(rb"[\x20-\x7e]{2,}\x00", data[member["code"]:member["end"]]):
                    text = match[0][:-1].decode("ascii")
                    offset = member["code"] + match.start()
                    matches = exact.get(text, [])
                    classification = script_classification(text, member["name"], matches)
                    literals.append({"id": f"sbn:{path.stem}:{offset:08X}", "file": rel,
                                     "member": member["name"], "member_aliases": member["aliases"],
                                     "offset": offset, "source": text,
                                     "source_sha256": sha(text.encode("ascii")), "resource_sha256": digest,
                                     "native_text_matches": matches, "classification": classification,
                                     "machine": "", "human": "", "notes": "",
                                     "import_supported": False})
        if path.suffix.lower() != ".stz" and not (path.suffix.lower() == ".dat" and path.with_suffix(".rel").exists()):
            continue
        bundle = Bundle.read(path) if path.suffix.lower() == ".stz" else Bundle.read_raw(path)
        texts = read_texts(bundle.ptex)
        text_resources.append({"file": rel, "text_count": len(texts),
                               "in_native_catalog": rel in known_text_paths})
        if texts and rel not in known_text_paths:
            raise ValueError(f"TEXT resource missing from catalog: {rel}")
        # Other localized pictures are inventoried and hashed, never translated.
        if path.suffix.lower() == ".stz" and not path.stem.endswith("_en"):
            continue
        if b"PTEX" not in chunk_map(bundle.ptex):
            continue
        frames, textures = read_images(bundle.ptex)
        glyph_frames = {g[0] for font in read_fonts(bundle.ptex) for g in font["glyphs"]}
        decoded = {}
        for frame in frames:
            if frame["key"] in glyph_frames:
                continue
            index = frame["texture"]
            if index not in decoded:
                decoded[index] = decode_texture(bundle, textures[index])
            page = decoded[index]
            points = struct.unpack(">8f", frame["points"])
            box = (math.floor(min(points[0::2])), math.floor(min(points[1::2])),
                   math.ceil(max(points[0::2])) + 1, math.ceil(max(points[1::2])) + 1)
            if not (0 <= box[0] < box[2] <= page.width and 0 <= box[1] < box[3] <= page.height):
                raise ValueError(f"Frame outside texture: {rel}:{frame['key']:08X} {box}")
            crop = page.crop(box)
            pixel_hash = sha(struct.pack(">II", *crop.size) + crop.tobytes())
            filename = seen_pictures.get(pixel_hash)
            if not filename:
                filename = f"{path.stem}-{frame['key']:08X}.jpg"
                # Keep full crop resolution for local OCR; only small previews go to chat.
                composite = Image.new("RGBA", crop.size, (20, 27, 35, 255))
                composite.alpha_composite(crop)
                composite.convert("RGB").save(pictures / filename, quality=94)
                seen_pictures[pixel_hash] = filename
            images.append({"id": f"image:{path.stem}:{frame['key']:08X}", "file": rel,
                           "resource_sha256": digest, "frame_key": f"{frame['key']:08X}",
                           "texture_index": index, "crop_box": box, "width": crop.width,
                           "height": crop.height, "pixels_sha256": pixel_hash,
                           "picture": "images/" + filename, "ocr": "", "human": "",
                           "status": "待图片文字核对", "import_supported": False})
    result = {"format": 1, "scope": "Read-only USRDIR inventory; native TEXT coverage; SBN literals; English/shared non-font image frames. OCR is supplementary and is not proof of completeness.",
              "source_root": str(root), "catalog": str(catalog_path.resolve()),
              "files": files, "text_resources": text_resources, "script_literals": literals,
              "image_frames": images, "counts": {"files": len(files), "extensions": dict(Counter(f["kind"] for f in files)),
              "text_resources": len(text_resources), "script_literals": len(literals),
              "image_frames": len(images), "unique_image_crops": len(seen_pictures)},
              "remaining": ["Review OCR and tutorial/comic movie baked words", "Prove script candidates visible before implementing bytecode rebuilding"]}
    (out / "audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "ocr-inputs.json").write_text(json.dumps([str((pictures / f).resolve()) for f in seen_pictures.values()], ensure_ascii=False), encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.catalog, args.out)
    print(json.dumps(result["counts"], ensure_ascii=False))
