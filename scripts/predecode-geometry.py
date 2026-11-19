"""Losslessly store Ignition ZIF/ZIG chunks without runtime deflate work.

Experimental PC asset variant. The stream format uses 64 KiB output chunks,
32-bit stored lengths (bit 31 = raw deflate), and 512 KiB aligned groups.
Original game files are read-only; every output is strictly decoded again.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zlib

GROUP = 512 * 1024
CHUNK = 64 * 1024


def decode(data: bytes) -> dict:
    if len(data) < 4:
        raise ValueError("Truncated geometry stream")
    expected = struct.unpack_from(">I", data)[0]
    if expected > 128 * 1024 * 1024:
        raise ValueError("Geometry stream exceeds this title's size limit")
    at, total, compressed = 4, 0, 0
    chunks, groups = [], []
    while total < expected:
        start = at
        if at + 4 > len(data):
            raise ValueError("Missing group header")
        count = struct.unpack_from(">I", data, at)[0]
        at += 4
        boundary = ((start // GROUP) + 1) * GROUP
        if not 0 < count <= 4096 or at + 4 * count > min(len(data), boundary):
            raise ValueError("Invalid group chunk table")
        sizes = struct.unpack_from(">" + str(count) + "I", data, at)
        at += 4 * count
        for word in sizes:
            size = word & 0x7fffffff
            if not size or at + size > min(len(data), boundary):
                raise ValueError("Chunk exceeds its group")
            packed = data[at:at + size]
            at += size
            if word & 0x80000000:
                inflater = zlib.decompressobj(-15)
                chunk = inflater.decompress(packed, CHUNK + 1)
                if not inflater.eof or inflater.unused_data or inflater.unconsumed_tail:
                    raise ValueError("Invalid raw deflate boundary")
                compressed += 1
            else:
                chunk = packed
            if not 0 < len(chunk) <= CHUNK or total + len(chunk) > expected:
                raise ValueError("Invalid output chunk length")
            chunks.append(chunk)
            total += len(chunk)
        groups.append({"offset": start, "chunks": count, "bytes": at - start})
        if total < expected:
            if boundary > len(data) or any(data[at:boundary]):
                raise ValueError("Invalid group alignment padding")
            at = boundary
    if total != expected or at != len(data):
        raise ValueError("Uncompressed size or final EOF mismatch")
    return {"chunks": chunks, "groups": groups, "compressed_chunks": compressed,
            "uncompressed_bytes": expected}


def pack_records(records: list[tuple[int, bytes]], uncompressed_bytes: int) -> bytes:
    """Pack existing chunk records, respecting the native input group limit."""
    out = bytearray(struct.pack(">I", uncompressed_bytes))
    at = 0
    while at < len(records):
        free = GROUP - len(out) % GROUP
        count, used = 0, 4
        while at + count < len(records):
            word, payload = records[at + count]
            if (word & 0x7fffffff) != len(payload) or not payload:
                raise ValueError("Record length mismatch")
            if used + 4 + len(payload) > free:
                break
            used += 4 + len(payload)
            count += 1
        if not count:
            raise ValueError("Single chunk cannot fit its native group")
        group = records[at:at + count]
        out.extend(struct.pack(">I", count))
        out.extend(struct.pack(">" + str(count) + "I", *(word for word, _ in group)))
        for _, payload in group:
            out.extend(payload)
        at += count
        if at < len(records):
            out.extend(bytes((-len(out)) % GROUP))
    return bytes(out)


def encode_raw(chunks: list[bytes]) -> bytes:
    if any(not 0 < len(chunk) <= CHUNK for chunk in chunks):
        raise ValueError("Invalid raw chunk")
    return pack_records([(len(chunk), chunk) for chunk in chunks], sum(map(len, chunks)))


def digest_chunks(chunks: list[bytes]) -> str:
    digest = hashlib.sha256()
    for chunk in chunks:
        digest.update(chunk)
    return digest.hexdigest()


def build(source: Path, output: Path) -> dict:
    source, output = source.resolve(), output.resolve()
    if output == source or source in output.parents:
        raise ValueError("Output must be outside the original resource tree")
    if output.exists() and any(output.iterdir()):
        raise FileExistsError("Use a new empty geometry build directory")
    files = [source / folder / (folder + 'set' + ext)
             for folder in ('hardwarecrack', 'softwarehack', 'systemoverride') for ext in ('.zif', '.zig')]
    if not all(path.is_file() for path in files):
        raise FileNotFoundError("All six geometry resources are required")
    output.mkdir(parents=True, exist_ok=True)
    report = {"kind": "lossless raw-chunk geometry experiment", "source_root": str(source),
              "original_resources_modified": False, "native_loader_verified": False, "resources": []}
    for path in files:
        original = path.read_bytes()
        decoded = decode(original)
        packed = encode_raw(decoded['chunks'])
        reopened = decode(packed)
        if reopened['chunks'] != decoded['chunks'] or reopened['compressed_chunks']:
            raise ValueError("Raw geometry did not preserve every output byte")
        destination = output / path.name
        destination.write_bytes(packed)
        row = {"file": path.name, "target_path": 'resource/' + path.relative_to(source).as_posix(),
               "source_sha256": hashlib.sha256(original).hexdigest(), "sha256": hashlib.sha256(packed).hexdigest(),
               "decoded_sha256": digest_chunks(decoded['chunks']), "original_bytes": len(original),
               "bytes": len(packed), "uncompressed_bytes": decoded['uncompressed_bytes'],
               "chunks": len(decoded['chunks']), "original_groups": len(decoded['groups']),
               "raw_groups": len(reopened['groups']), "all_decoded_bytes_equal": True}
        report['resources'].append(row)
        print(json.dumps({key: row[key] for key in ('file', 'chunks', 'original_bytes', 'bytes')}), flush=True)
    (output / 'geometry-build-report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_resource_root', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    build(args.source_resource_root, args.out)
