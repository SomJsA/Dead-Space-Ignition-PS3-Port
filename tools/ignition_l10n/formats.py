"""Validated STZ and PTEX readers/rebuilders, independent of local extraction scripts.

Pointers listed by a RELO block are relative to the corresponding chunk's
16-byte payload base. Unrelated chunks and compressed texture pages stay intact.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import struct
import zlib


def align(value: int, boundary: int = 64) -> int:
    return (value + boundary - 1) // boundary * boundary


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Bundle:
    original: bytes
    header: tuple[int, ...]
    ptex: bytes
    relo: bytes
    texture: bytes

    @classmethod
    def read(cls, path: Path) -> Bundle:
        return cls.decode(path.read_bytes())

    @classmethod
    def read_raw(cls, path: Path) -> Bundle:
        data, relo, texture = path.read_bytes(), path.with_suffix('.rel').read_bytes(), path.with_suffix('.gpu').read_bytes()
        chunks(data)
        chunks(relo)
        return cls(data, (), data, relo, texture)

    @classmethod
    def decode(cls, data: bytes) -> Bundle:
        if len(data) < 72:
            raise ValueError("STZ header is truncated")
        h = struct.unpack_from(">18I", data)
        if h[0] != 72 or any(h[i] != h[0] for i in (3, 6, 9)):
            raise ValueError("Unsupported STZ index layout")
        streams = []
        for offset, raw, stored in ((h[9], h[10], h[11]), h[12:15], h[15:18]):
            if offset < 72 or offset + stored > len(data):
                raise ValueError("STZ stream exceeds file")
            if not raw and not stored:
                streams.append(b"")
                continue
            d = zlib.decompressobj()
            result = d.decompress(data[offset:offset + stored])
            result += d.flush()
            if not d.eof or d.unused_data or len(result) != raw:
                raise ValueError("Invalid STZ compressed stream")
            streams.append(result)
        chunks(streams[0])
        chunks(streams[1])
        return cls(data, h, *streams)

    def encode(self, ptex: bytes, relo: bytes, texture: bytes) -> bytes:
        if not self.header:
            raise ValueError('Raw DAT resources must write their DAT/REL/GPU streams separately')
        if (ptex, relo, texture) == (self.ptex, self.relo, self.texture):
            return self.original
        chunks(ptex)
        chunks(relo)
        data = [zlib.compress(ptex, 9), zlib.compress(relo, 9),
                zlib.compress(texture, 9) if texture else b""]
        h = list(self.header)
        h[0] = h[3] = h[6] = h[9] = 72
        h[10:12] = [len(ptex), len(data[0])]
        h[12:15] = [align(72 + len(data[0]), 16), len(relo), len(data[1])]
        h[15:18] = [align(h[12] + len(data[1]), 16), len(texture), len(data[2])]
        out = bytearray(struct.pack(">18I", *h))
        for offset, compressed in zip((h[0], h[12], h[15]), data):
            out.extend(b"\0" * (offset - len(out)))
            out.extend(compressed)
        result = bytes(out)
        reopened = self.decode(result)
        if (reopened.ptex, reopened.relo, reopened.texture) != (ptex, relo, texture):
            raise ValueError("STZ reopen comparison failed")
        return result


@dataclass(frozen=True)
class Chunk:
    tag: bytes
    offset: int
    data: bytes

    @property
    def used(self) -> int:
        return struct.unpack_from(">I", self.data, 8)[0]


def chunks(data: bytes) -> list[Chunk]:
    result = []
    offset = 0
    while offset < len(data):
        if offset + 16 > len(data):
            raise ValueError("Truncated chunk header")
        tag, size, used, magic = struct.unpack_from(">4sIII", data, offset)
        if size < 16 or offset + size > len(data) or used > size - 16 or magic != 0x44332211:
            raise ValueError(f"Invalid {tag!r} chunk at {offset:#x}")
        result.append(Chunk(tag, offset, data[offset:offset + size]))
        offset += size
    return result


def chunk_map(data: bytes) -> dict[bytes, Chunk]:
    cs = chunks(data)
    result = {c.tag: c for c in cs}
    if len(result) != len(cs):
        raise ValueError("Duplicate PTEX chunk tag")
    return result


def make_chunk(tag: bytes, payload: bytes) -> bytes:
    used = len(payload)
    size = align(16 + used)
    return struct.pack(">4sIII", tag, size, used, 0x44332211) + payload + bytes(size - 16 - used)


def replace_chunks(data: bytes, replacements: dict[bytes, bytes]) -> bytes:
    original = chunks(data)
    if replacements.keys() - {c.tag for c in original}:
        raise ValueError("Cannot replace an absent chunk")
    return b"".join(replacements.get(c.tag, c.data) for c in original)


def relo_block(tag: bytes, offsets: list[int]) -> bytes:
    return make_chunk(b"RELO", tag + b"".join(struct.pack(">II", 0x10000, off)
                                               for off in offsets) + bytes(8))


def replace_relo(data: bytes, replacements: dict[bytes, bytes]) -> bytes:
    result = []
    found = set()
    for c in chunks(data):
        if c.tag != b"RELO" or c.used < 12:
            raise ValueError("Invalid RELO block")
        target = c.data[16:20]
        if target in found:
            raise ValueError("Duplicate RELO target")
        found.add(target)
        result.append(replacements.get(target, c.data))
    if replacements.keys() - found:
        raise ValueError("Missing RELO target")
    return b"".join(result)


def validate_relo(ptex: bytes, relo: bytes) -> int:
    targets = chunk_map(ptex)
    count = 0
    for c in chunks(relo):
        target = targets[c.data[16:20]]
        if c.tag != b"RELO" or (c.used - 4) % 8:
            raise ValueError("Invalid RELO record layout")
        terminated = False
        for at in range(20, 16 + c.used, 8):
            kind, offset = struct.unpack_from(">II", c.data, at)
            if not kind:
                if offset:
                    raise ValueError("Malformed RELO terminator")
                terminated = True
                break
            if kind != 0x10000 or offset + 4 > target.used:
                raise ValueError(f"Unsupported RELO {kind:#x} field {offset:#x}")
            ptr = struct.unpack_from(">I", target.data, 16 + offset)[0]
            # Empty arrays may point exactly one byte past the payload. Typed
            # readers above additionally validate nonempty table extents.
            if ptr > target.used:
                raise ValueError(f"{target.tag!r} pointer outside payload: {ptr:#x}")
            count += 1
        if not terminated:
            raise ValueError("RELO block has no terminator")
    return count


def read_texts(ptex: bytes) -> list[dict]:
    c = chunk_map(ptex).get(b"TEXT")
    if not c:
        return []
    n = struct.unpack_from(">I", c.data, 24)[0]
    if 12 + n * 8 > c.used:
        raise ValueError("TEXT table exceeds payload")
    result = []
    for i in range(n):
        key, relative = struct.unpack_from(">II", c.data, 28 + i * 8)
        at = 16 + relative
        if at < 28 + n * 8 or at >= 16 + c.used:
            raise ValueError("TEXT string pointer outside string area")
        end = c.data.index(0, at, 16 + c.used)
        result.append({"key": f"{key:08X}", "source": c.data[at:end].decode("utf-8")})
    if len({r["key"] for r in result}) != n:
        raise ValueError("Duplicate TEXT key")
    return result


def build_text(ptex: bytes, replacements: dict[str, str]) -> bytes:
    c = chunk_map(ptex)[b"TEXT"]
    records = read_texts(ptex)
    if replacements.keys() - {r["key"] for r in records}:
        raise ValueError("Unknown TEXT replacement key")
    if all(replacements.get(r["key"], r["source"]) == r["source"] for r in records):
        return c.data
    data = bytearray(c.data[16:28]) + bytearray(len(records) * 8)
    data.extend(bytes(align(len(data), 16) - len(data)))
    strings = {}
    for i, r in enumerate(records):
        text = replacements.get(r["key"], r["source"])
        if "\0" in text:
            raise ValueError("NUL is not allowed in a TEXT string")
        raw = text.encode("utf-8") + b"\0"
        if raw not in strings:
            strings[raw] = len(data)
            data.extend(raw)
        struct.pack_into(">II", data, 12 + i * 8, int(r["key"], 16), strings[raw])
    return make_chunk(b"TEXT", bytes(data))


def read_fonts(ptex: bytes) -> list[dict]:
    c = chunk_map(ptex).get(b"FONT")
    if not c:
        return []
    count = struct.unpack_from(">I", c.data, 24)[0]
    result = []
    for i in range(count):
        at = 28 + i * 32
        if at + 32 > 16 + c.used:
            raise ValueError("FONT descriptor outside payload")
        key, ng, nk, gr, kr = struct.unpack_from(">IHHII", c.data, at)
        if gr + ng * 24 > c.used or kr + nk * 8 > c.used:
            raise ValueError("FONT table outside payload")
        glyphs = [struct.unpack_from(">I10H", c.data, 16 + gr + j * 24) for j in range(ng)]
        result.append({"key": key, "descriptor": c.data[at:at + 32],
                       "glyphs": glyphs, "kerning": c.data[16 + kr:16 + kr + nk * 8]})
    return result


def build_fonts(ptex: bytes, fonts: list[dict]) -> tuple[bytes, bytes]:
    c = chunk_map(ptex)[b"FONT"]
    data = bytearray(c.data[16:28]) + bytearray(len(fonts) * 32)
    struct.pack_into(">I", data, 8, len(fonts))
    pointer_fields = []
    for i, font in enumerate(fonts):
        at = 12 + i * 32
        glyphs = sorted(font["glyphs"], key=lambda g: g[1])
        if len(glyphs) > 65535 or len({g[1] for g in glyphs}) != len(glyphs):
            raise ValueError("Invalid FONT glyph count or duplicate character")
        data[at:at + 32] = font["descriptor"]
        data.extend(bytes(align(len(data), 16) - len(data)))
        gr = len(data)
        for glyph in glyphs:
            data.extend(struct.pack(">I10H", *glyph))
        data.extend(bytes(align(len(data), 16) - len(data)))
        kr = len(data)
        data.extend(font["kerning"])
        struct.pack_into(">HHII", data, at + 4, len(glyphs), len(font["kerning"]) // 8, gr, kr)
        pointer_fields.extend([at + 8, at + 12])
    return make_chunk(b"FONT", bytes(data)), relo_block(b"FONT", pointer_fields)


def read_images(ptex: bytes) -> tuple[list[dict], list[dict]]:
    c = chunk_map(ptex)[b"PTEX"]
    nf, nt, group = struct.unpack_from(">III", c.data, 16)
    if 28 + nf * 40 > 16 + c.used or group + nt * 8 > c.used:
        raise ValueError("PTEX frame/texture table outside payload")
    groups = {}
    textures = []
    for i in range(nt):
        at = 16 + group + i * 8
        meta, blob_offset = struct.unpack_from(">II", c.data, at)
        if meta + 24 > c.used:
            raise ValueError("PTEX GCM texture outside payload")
        groups[at - 16] = i
        textures.append({"offset": blob_offset, "gcm": c.data[16 + meta:16 + meta + 24]})
    frames = []
    for i in range(nf):
        at = 28 + i * 40
        key = struct.unpack_from(">I", c.data, at)[0]
        group_ptr = struct.unpack_from(">I", c.data, at + 36)[0]
        frames.append({"key": key, "points": c.data[at + 4:at + 36], "texture": groups[group_ptr]})
    if len({r["key"] for r in frames}) != nf:
        raise ValueError("Duplicate PTEX frame key")
    return frames, textures


def build_images(ptex: bytes, frames: list[dict], textures: list[dict]) -> tuple[bytes, bytes]:
    nf, nt = len(frames), len(textures)
    keys = [f["key"] for f in frames]
    if keys != sorted(keys) or len(set(keys)) != nf:
        raise ValueError("Native PTEX frame keys must remain sorted and unique")
    group = 12 + nf * 40
    data = bytearray(struct.pack(">III", nf, nt, group))
    for frame in frames:
        if frame["texture"] >= nt or len(frame["points"]) != 32:
            raise ValueError("Invalid PTEX frame")
        data.extend(struct.pack(">I", frame["key"]) + frame["points"] +
                    struct.pack(">I", group + frame["texture"] * 8))
    meta = group + nt * 8
    for i, tex in enumerate(textures):
        data.extend(struct.pack(">II", meta + i * 24, tex["offset"]))
    for tex in textures:
        if len(tex["gcm"]) != 24:
            raise ValueError("Invalid GCM texture descriptor")
        data.extend(tex["gcm"])
    fields = [8] + [group + i * 8 for i in range(nt)] + [12 + i * 40 + 36 for i in range(nf)]
    return make_chunk(b"PTEX", bytes(data)), relo_block(b"PTEX", fields)
