"""Append Chinese atlas pages while preserving every original English glyph.

New glyphs reference new PTEX frame keys. Original texture bytes, frame keys,
glyph metrics and kerning stay intact, including controller pictograms.
"""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import struct
import unicodedata

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Swei Shear Sans CJK is a cut font: its cmap omits U+00B7 but includes
# the CJK middle-dot shape. Keep native U+00B7 whenever it already exists;
# this alias is only for a newly added glyph in a font that lacked it.
GLYPH_ALIASES = {0x00b7: 0x30fb}

try:
    from .formats import (align, build_fonts, build_images, chunk_map, read_fonts,
                          read_images, replace_chunks, replace_relo, sha, validate_relo)
except ImportError:
    from formats import (align, build_fonts, build_images, chunk_map, read_fonts,
                         read_images, replace_chunks, replace_relo, sha, validate_relo)


def missing_font_characters(path: Path, codes: set[int]) -> set[int]:
    """Check the font's public SFNT cmap (formats 4/12), without another package."""
    data = path.read_bytes()
    if data[:4] not in (b"\x00\x01\x00\x00", b"OTTO"):
        raise ValueError("Expected a single SFNT font, not a font collection")
    count = struct.unpack_from(">H", data, 4)[0]
    cmap = None
    for i in range(count):
        tag, _, offset, length = struct.unpack_from(">4sIII", data, 12 + i * 16)
        if offset + length > len(data):
            raise ValueError("Font table exceeds file")
        if tag == b"cmap":
            cmap = data[offset:offset + length]
    if cmap is None:
        raise ValueError("Font has no cmap")
    found = set()
    for i in range(struct.unpack_from(">H", cmap, 2)[0]):
        platform, encoding, at = struct.unpack_from(">HHI", cmap, 4 + i * 8)
        if platform != 0 and (platform, encoding) not in ((3, 1), (3, 10)):
            continue
        form = struct.unpack_from(">H", cmap, at)[0]
        if form == 12:
            groups = struct.unpack_from(">I", cmap, at + 12)[0]
            for j in range(groups):
                start, end, glyph = struct.unpack_from(">III", cmap, at + 16 + j * 12)
                found.update(c for c in codes - found if start <= c <= end and glyph + c - start)
        elif form == 4:
            segments = struct.unpack_from(">H", cmap, at + 6)[0] // 2
            end_at = at + 14
            start_at = end_at + 2 * segments + 2
            delta_at = start_at + 2 * segments
            range_at = delta_at + 2 * segments
            for j in range(segments):
                start = struct.unpack_from(">H", cmap, start_at + j * 2)[0]
                end = struct.unpack_from(">H", cmap, end_at + j * 2)[0]
                delta = struct.unpack_from(">h", cmap, delta_at + j * 2)[0]
                ro = struct.unpack_from(">H", cmap, range_at + j * 2)[0]
                for code in codes - found:
                    if not start <= code <= end:
                        continue
                    glyph = ((code + delta) & 0xffff) if not ro else struct.unpack_from(
                        ">H", cmap, range_at + j * 2 + ro + (code - start) * 2)[0]
                    if ro and glyph:
                        glyph = (glyph + delta) & 0xffff
                    if glyph:
                        found.add(code)
    return codes - found


def encode_monochrome_bc2(image: Image.Image) -> bytes:
    """Vectorized DXT3: explicit alpha and a fixed white/black colour palette."""
    rgba = np.asarray(image.convert("RGBA"), dtype=np.uint16)
    h, w = rgba.shape[:2]
    if w % 4 or h % 4:
        raise ValueError("BC2 dimensions must be multiples of four")
    blocks = rgba.reshape(h // 4, 4, w // 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4)
    # Use bounded chunks: a large page must not allocate N*16*8 temporaries.
    encoded = np.zeros(len(blocks), dtype=[("a", "<u8"), ("white", "<u2"),
                                          ("black", "<u2"), ("indices", "<u4")])
    encoded["white"] = 0xffff
    for at in range(0, len(blocks), 8192):
        block = blocks[at:at + 8192]
        alpha = ((block[:, :, 3] + 8) // 17).astype(np.uint64)
        encoded["a"][at:at + len(block)] = (alpha << (np.arange(16, dtype=np.uint64) * 4)).sum(axis=1, dtype=np.uint64)
        grey = block[:, :, :3].mean(axis=2).astype(np.int16)
        palette = np.array([255, 0, 170, 85], dtype=np.int16)
        ci = np.abs(grey[:, :, None] - palette).argmin(axis=2).astype(np.uint32)
        encoded["indices"][at:at + len(block)] = (ci << (np.arange(16, dtype=np.uint32) * 2)).sum(axis=1, dtype=np.uint32)
    return encoded.tobytes()


def bake_atlas(font: Path, size: int, codes: set[int], cache: Path) -> dict:
    font_hash = sha(font.read_bytes())
    charset_hash = sha(b"".join(struct.pack(">I", c) for c in sorted(codes)))
    prefix = cache / f"swei-v2-{size}-{font_hash[:12]}-{charset_hash[:12]}"
    metadata = prefix.with_suffix(".json")
    binary = prefix.with_suffix(".bc2")
    if metadata.exists() and binary.exists():
        result = json.loads(metadata.read_text(encoding="utf-8"))
        result["pixels"] = binary.read_bytes()
        if sha(result["pixels"]) != result["texture_sha256"]:
            raise ValueError("Atlas cache checksum mismatch")
        result["glyphs"] = {int(k): tuple(v) for k, v in result["glyphs"].items()}
        return result
    cache.mkdir(parents=True, exist_ok=True)
    face = ImageFont.truetype(str(font), size)
    ascent, _ = face.getmetrics()
    tiles, glyphs = [], {}
    for code in sorted(codes):
        ch = chr(GLYPH_ALIASES.get(code, code))
        if ch.isspace() or unicodedata.category(ch) == "Cf":
            advance = 0 if unicodedata.category(ch) == "Cf" else round(face.getlength(ch))
            glyphs[code] = (code, 0, 0, 0, 0, 0, advance, 0, 0, 0)
            continue
        left, top, right, bottom = face.getbbox(ch, stroke_width=1)
        if right <= left or bottom <= top:
            raise ValueError(f"No visible glyph for U+{code:04X}")
        tile = Image.new("RGBA", (right - left, bottom - top))
        ImageDraw.Draw(tile).text((-left, -top), ch, font=face, fill="white",
                                  stroke_width=1, stroke_fill="black")
        tiles.append((code, tile, left, ascent - top, round(face.getlength(ch))))
    area = sum(align(t.width + 4, 4) * align(t.height + 4, 4) for _, t, *_ in tiles)
    width = 1024 if area <= 1024 * 1024 else 2048
    tiles.sort(key=lambda t: (-align(t[1].height + 4, 4), t[0]))
    positions = []
    x = y = row_height = 0
    for code, tile, left, bearing_y, advance in tiles:
        tw, th = align(tile.width + 4, 4), align(tile.height + 4, 4)
        if tw > width:
            raise ValueError("Glyph exceeds atlas width")
        if x + tw > width:
            x = 0
            y += row_height
            row_height = 0
        positions.append((x + 2, y + 2, tile))
        glyphs[code] = (code, x + 2, y + 2, tile.width, tile.height,
                        left & 0xffff, advance, bearing_y & 0xffff, 1, 0)
        x += tw
        row_height = max(row_height, th)
    height = max(64, 1 << max(0, (y + row_height - 1)).bit_length())
    if height > 4096:
        raise ValueError("Chinese atlas exceeds RSX texture size limit")
    image = Image.new("RGBA", (width, height))
    for x, y, tile in positions:
        image.paste(tile, (x, y))
    pixels = encode_monochrome_bc2(image)
    result = {"width": width, "height": height, "size": size, "glyphs": glyphs,
              "font_sha256": font_hash, "charset_sha256": charset_hash,
              "shape_aliases": {f"U+{k:04X}": f"U+{v:04X}" for k, v in GLYPH_ALIASES.items() if k in codes},
              "texture_sha256": sha(pixels), "glyph_count": len(glyphs)}
    metadata.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    binary.write_bytes(pixels)
    image.save(prefix.with_suffix(".png"))
    return dict(result, pixels=pixels)


def append_chinese_pages(bundle, font_path: Path, needed: set[int], cache: Path, namespace: str):
    fonts = read_fonts(bundle.ptex)
    if not fonts:
        return bundle.ptex, bundle.relo, bundle.texture, []
    if any(c > 0xffff for c in needed):
        raise ValueError("Native FONT uses BMP code points; supplementary character needs explicit handling")
    needed = {c for c in needed if c > 127 and not 0xe000 <= c <= 0xf8ff and c != 0xffff}
    visible = {c for c in needed if not chr(c).isspace() and unicodedata.category(chr(c)) != "Cf"}
    missing = missing_font_characters(font_path, {GLYPH_ALIASES.get(c, c) for c in visible})
    if missing:
        raise ValueError("Chosen Chinese font lacks " + ", ".join(f"U+{c:04X}" for c in sorted(missing)))
    frames, textures = read_images(bundle.ptex)
    old_frames, old_textures = deepcopy(frames), deepcopy(textures)
    original_fonts = deepcopy(fonts)
    texture_data = bytearray(bundle.texture)
    known_keys = {f["key"] for f in frames}
    pages, report = {}, []
    for f in fonts:
        original_codes = {g[1] for g in f["glyphs"]}
        added = needed - original_codes
        if not added:
            continue
        size = struct.unpack_from(">I", f["descriptor"], 20)[0]
        if not 8 <= size <= 128:
            raise ValueError(f"Unsupported native font height {size}")
        if size not in pages:
            atlas = bake_atlas(font_path, size, needed, cache)
            # PTEX frame entries are hash-sorted for native lookup. Allocate
            # consecutive unused IDs above the original maximum so old frame
            # indices, ordering and keys all stay intact.
            key = max(known_keys, default=0) + 1
            if key >= 0xffffffff:
                raise ValueError("No append-only sorted PTEX frame ID remains")
            known_keys.add(key)
            offset = align(len(texture_data), 256)
            texture_data.extend(bytes(offset - len(texture_data)))
            texture_data.extend(atlas["pixels"])
            frames.append({"key": key, "texture": len(textures), "points": struct.pack(
                ">8f", 0, 0, atlas["width"] - 1, 0, atlas["width"] - 1, atlas["height"] - 1, 0, atlas["height"] - 1)})
            textures.append({"offset": offset, "gcm": struct.pack(
                ">4BI3H2B2I", 0xc7, 1, 2, 0, 0xaae4, atlas["width"], atlas["height"], 1, 0, 0, 0, 0)})
            pages[size] = (key, atlas)
        key, atlas = pages[size]
        f["glyphs"].extend((key, *atlas["glyphs"][code]) for code in sorted(added))
        report.append({"font_key": f"{f['key']:08X}", "size": size,
                       "original_glyphs": len(original_codes), "added_glyphs": len(added),
                       "atlas_frame": f"{key:08X}", "atlas_size": [atlas["width"], atlas["height"]]})
    if not report:
        return bundle.ptex, bundle.relo, bundle.texture, []
    image_chunk, image_relo = build_images(bundle.ptex, frames, textures)
    font_chunk, font_relo = build_fonts(bundle.ptex, fonts)
    ptex = replace_chunks(bundle.ptex, {b"PTEX": image_chunk, b"FONT": font_chunk})
    relo = replace_relo(bundle.relo, {b"PTEX": image_relo, b"FONT": font_relo})
    validate_relo(ptex, relo)
    # Coverage and preservation are content comparisons, not count-only checks.
    rebuilt_fonts = read_fonts(ptex)
    for before, after in zip(original_fonts, rebuilt_fonts):
        by_code = {g[1]: g for g in after["glyphs"]}
        if any(by_code.get(g[1]) != tuple(g) for g in before["glyphs"]):
            raise ValueError("Original English/controller glyph was changed")
        if before["kerning"] != after["kerning"] or not needed <= by_code.keys():
            raise ValueError("Kerning changed or Chinese coverage incomplete")
    after_frames, after_textures = read_images(ptex)
    if after_frames[:len(old_frames)] != old_frames or after_textures[:len(old_textures)] != old_textures:
        raise ValueError("Original image frames or texture descriptors changed")
    if texture_data[:len(bundle.texture)] != bundle.texture:
        raise ValueError("Original texture page bytes changed")
    return ptex, relo, bytes(texture_data), report
