#!/usr/bin/env python3
"""Extract real PTEX TEXT records and build a bounded Chinese font/load probe.

Only the two first dialogue strings are translated. All pointer locations,
chunk sizes, font record counts, texture dimensions and RELO bytes stay fixed.
This is a pipeline probe, not a complete translation patch.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import struct
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from texture2ddecoder import decode_bc3
from extract_stz import load_stz
from repack_stz import build_stz


def chunks(data: bytes) -> dict[bytes, tuple[int, int]]:
    result = {}
    offset = 0
    while offset < len(data):
        tag, size = struct.unpack_from(">4sI", data, offset)
        if size < 16 or offset + size > len(data):
            raise ValueError(f"invalid chunk {tag!r} at {offset:x}")
        result[tag] = offset, size
        offset += size
    return result


def texts(data: bytes) -> list[dict]:
    start, size = chunks(data)[b"TEXT"]
    count = struct.unpack_from(">I", data, start + 24)[0]
    if 28 + count * 8 > size:
        raise ValueError("TEXT table exceeds chunk")
    result = []
    for i in range(count):
        key, relative = struct.unpack_from(">II", data, start + 28 + i * 8)
        offset = start + 16 + relative
        end = data.index(0, offset, start + size)
        result.append(dict(id=f"{key:08X}", offset=offset,
                           byte_length=end-offset, text=data[offset:end].decode("utf-8")))
    return result


def decode_bc2(data: bytes, width: int, height: int) -> Image.Image:
    """The subtitle atlas is DXT3/BC2 (native RSX format word 0x1C729).

    BC2 and BC3 share their colour block, but BC2 stores 16 explicit alpha
    nibbles. Reading those as DXT5 endpoints/indices creates dotted glyphs.
    """
    pixels = np.frombuffer(decode_bc3(data, width, height), dtype=np.uint8).reshape(height,width,4).copy()
    for y in range(height//4):
        for x in range(width//4):
            at=(y*(width//4)+x)*16
            bits=int.from_bytes(data[at:at+8], "little")
            for i in range(16):
                pixels[y*4+i//4,x*4+i%4,3]=((bits>>(4*i))&15)*17
    return Image.fromarray(pixels[:, :, [2,1,0,3]])


def encode_bc2(image: Image.Image) -> bytes:
    """Explicit 4-bit alpha and ordinary BC colour blocks, matching DXT3."""
    rgba = np.asarray(image.convert("RGBA"), dtype=np.int32)
    height, width = rgba.shape[:2]
    if width % 4 or height % 4:
        raise ValueError("BC2 dimensions must be multiples of four")
    result = bytearray()
    for y in range(0, height, 4):
        for x in range(0, width, 4):
            block = rgba[y:y+4, x:x+4].reshape(16, 4)
            alpha = block[:, 3]
            bits = sum(int((a+8)//17) << (4*i) for i, a in enumerate(alpha))
            result.extend(bits.to_bytes(8, "little"))
            rgb = block[:, :3]
            visible = rgb[alpha > 0]
            if not len(visible):
                visible = np.zeros((1, 3), dtype=np.int32)
            high, low = visible.max(axis=0), visible.min(axis=0)
            def pack(c):
                return (int(c[0])*31//255 << 11) | (int(c[1])*63//255 << 5) | int(c[2])*31//255
            c0, c1 = pack(high), pack(low)
            if c0 < c1:
                c0, c1 = c1, c0
            def unpack(c):
                return np.array([((c>>11)&31)*255//31, ((c>>5)&63)*255//63, (c&31)*255//31])
            p0, p1 = unpack(c0), unpack(c1)
            colors = np.array([p0, p1, (2*p0+p1)//3, (p0+2*p1)//3])
            ci = ((rgb[:, None, :]-colors)**2).sum(axis=2).argmin(axis=1)
            bits = sum(int(c) << (2*i) for i, c in enumerate(ci))
            result.extend(struct.pack("<HHI", c0, c1, bits))
    return bytes(result)


def probe(source: Path, out: Path, font: Path) -> None:
    bundle = load_stz(source)
    entries = texts(bundle.ptex)
    out.mkdir(parents=True, exist_ok=True)
    (out/"game_text_en.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    replacement = {"D56F977A": "快点，该死！", "7C32EE7F": "搞定了，没那么难。"}
    data = bytearray(bundle.ptex)
    for entry in entries:
        if entry["id"] not in replacement:
            continue
        raw = replacement[entry["id"]].encode("utf-8")
        if len(raw) > entry["byte_length"]:
            raise ValueError("probe translation exceeds its original string allocation")
        at = entry["offset"]
        data[at:at+entry["byte_length"]] = raw.ljust(entry["byte_length"], b"\0")
    changed = texts(bytes(data))
    if sum(a["text"] != b["text"] for a, b in zip(entries, changed)) != 2:
        raise ValueError("expected exactly two translated records")
    used_before = {ord(c) for e in entries for c in e["text"]}
    used_after = {ord(c) for e in changed for c in e["text"]}
    added = sorted(used_after-used_before)
    fstart, _ = chunks(bundle.ptex)[b"FONT"]
    font_count = struct.unpack_from(">I", bundle.ptex, fstart+24)[0]
    if font_count != 1:
        raise ValueError("probe expects one font")
    count = struct.unpack_from(">H", bundle.ptex, fstart+32)[0]
    glyph_base = fstart + 16 + struct.unpack_from(">I", bundle.ptex, fstart+36)[0]
    glyphs = [list(struct.unpack_from(">I10H", bundle.ptex, glyph_base+i*24)) for i in range(count)]
    # Keep the ASCII array indices as well as metrics unchanged: original
    # kerning data may refer to these indices rather than Unicode values.
    spare = [i for i, g in enumerate(glyphs) if g[1] > 127 and g[1] not in used_before]
    if len(spare) < len(added):
        raise ValueError("not enough unused glyph records")
    original = decode_bc2(bundle.texture, 512, 256)
    tiles = {}
    occupied = np.zeros((256,512),dtype=bool)
    for g in glyphs:
        if (g[1] < 128 or g[1] in used_before) and g[4] and g[5]:
            x0,y0=g[2]//4*4,g[3]//4*4
            x1,y1=(g[2]+g[4]+3)//4*4,(g[3]+g[5]+3)//4*4
            occupied[y0:y1,x0:x1]=True
    face = ImageFont.truetype(str(font), 30)
    ascent, _ = face.getmetrics()
    for code, slot in zip(added, spare):
        ch = chr(code)
        left, top, right, bottom = face.getbbox(ch, stroke_width=1)
        tile = Image.new("RGBA", (right-left, bottom-top))
        ImageDraw.Draw(tile).text((-left,-top),ch,font=face,fill="white",stroke_width=1,stroke_fill="black")
        tiles[code] = tile
        texture_key = glyphs[slot][0]
        # Signed bearing-X; advance; bearing-Y; one drawable glyph quad.
        # Field 9 is 1 on every nonblank original glyph, 0 only on spaces.
        glyphs[slot] = [texture_key,code,0,0,tile.width,tile.height,left&0xffff,
                        round(face.getlength(ch)),(ascent-top)&0xffff,1,0]
    atlas = original.copy()
    for code, tile in sorted(tiles.items(), key=lambda kv: -kv[1].height):
        width=(tile.width+3)//4*4; height=(tile.height+3)//4*4
        spot=next(((x,y) for y in range(0,257-height,4) for x in range(0,513-width,4)
                   if not occupied[y:y+height,x:x+width].any()),None)
        if spot is None:
            raise ValueError("probe glyphs do not fit unused original texture blocks")
        x,y=spot
        occupied[y:y+height,x:x+width]=True
        atlas.paste(tile,(x,y))
        for g in glyphs:
            if g[1] == code:
                g[2],g[3]=x,y
    # Font lookup may binary-search the Unicode key.
    glyphs.sort(key=lambda g:g[1])
    for i,g in enumerate(glyphs):
        struct.pack_into(">I10H",data,glyph_base+i*24,*g)
    atlas.save(out/"font_probe.png")
    encoded = encode_bc2(atlas)
    # Preserve the original compressed blocks for every untouched glyph.
    different=(np.asarray(original)!=np.asarray(atlas)).reshape(64,4,128,4,4).any(axis=(1,3,4))
    texture=bytearray(bundle.texture)
    for y,x in zip(*different.nonzero()):
        at=(int(y)*128+int(x))*16
        texture[at:at+16]=encoded[at:at+16]
    texture=bytes(texture)
    modified = build_stz(source.read_bytes(),bundle,bytes(data),bundle.relo,texture,allow_reflow=True)
    target=out/source.name; target.write_bytes(modified)
    check=load_stz(target)
    assert check.ptex==data and check.relo==bundle.relo and check.texture==texture
    assert len(data)==len(bundle.ptex) and len(texture)==len(bundle.texture)
    report=dict(source=str(source),text_records=len(entries),font_glyphs=count,
                chinese_font=str(font),chinese_font_family=face.getname(),
                chinese_font_sha256=hashlib.sha256(font.read_bytes()).hexdigest(),
                english_font="original game glyphs",
                added_glyphs=[chr(c) for c in added],translations=replacement,
                source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                probe_sha256=hashlib.sha256(modified).hexdigest(),
                verified="reopened STZ matches payloads; game load/render pending")
    (out/"probe.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"Extracted {len(entries)} game TEXT records; patched 2 lines and {len(added)} glyphs -> {target}")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--font",type=Path,default=Path.home()/"AppData/Local/Microsoft/Windows/Fonts/SweiShearSansCJKsc-Regular.ttf")
    a=p.parse_args();probe(a.source,a.output,a.font)
