"""Extract this title's stripped Cg programs without inventing pipeline state.

Cg header layout: RPCS3 Emu/RSX/Program/CgBinaryProgram.h and .cpp.
The 80/96/112-byte outer record headers are game-specific and kept opaque.
Every byte must belong to one validated record; unsupported layouts fail closed.
Output .vp words are little endian for our decompiler; .fp bytes stay unchanged.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import struct


def sha(data):
    return hashlib.sha256(data).hexdigest()


def parse_library(data: bytes):
    if not data or len(data) > 64 * 1024**2 or len(data) % 16:
        raise ValueError("Empty, oversized or unaligned library")
    records = []
    cursor = 0
    while cursor < len(data):
        candidates = []
        for header_size in (80, 96, 112):
            offset = cursor + header_size
            if offset + 56 > len(data):
                continue
            words = struct.unpack_from(">8I", data, offset)
            profile, revision, total, parameters, parameter_array, program, size, ucode = words
            if (profile not in (7003, 7004) or revision not in (6, 0x80000001)
                    or parameters != 0 or parameter_array not in (0, 56)
                    or program != 32 or size == 0 or size % 16
                    or ucode < 64 or ucode % 16 or total != ucode + size
                    or total > len(data) - offset):
                continue
            stage = "vp" if profile == 7003 else "fp"
            domain = data[offset+32:offset+56]
            instruction_count, = struct.unpack_from(">I", domain)
            if instruction_count != size // 16:
                continue
            raw = data[offset+ucode:offset+total]
            logical_instructions = 0
            end = 0
            while end + 16 <= len(raw):
                words4 = struct.unpack_from(">4I", raw, end)
                logical_instructions += 1
                end += 16
                if stage == "vp":
                    terminated = words4[3] & 1
                else:
                    words4 = tuple(((w << 16) & 0xffffffff) | (w >> 16) for w in words4)
                    if any(w & 3 == 2 for w in words4[1:]):
                        end += 16
                    terminated = words4[0] & 1
                if terminated:
                    break
            else:
                continue
            if end != len(raw):
                continue
            if stage == "vp":
                n, slot, registers, inputs, outputs, clips = struct.unpack(">6I", domain)
                metadata = dict(instruction_slot=slot, registers=registers,
                                attribute_input_mask=inputs, attribute_output_mask=outputs,
                                user_clip_mask=clips)
                decoder = b"".join(raw[i:i+4][::-1] for i in range(0, len(raw), 4))
            else:
                n, inputs, partial, coords, coords2d, centroid, registers, half, depth, kill = struct.unpack(">IIIHHHBBBB", domain[:22])
                if half not in (0, 1) or depth not in (0, 1) or kill not in (0, 1):
                    continue
                metadata = dict(registers=registers, attribute_input_mask=inputs,
                                partial_texture_types=partial, texcoords=coords,
                                texcoords_2d=coords2d, texcoords_centroid=centroid,
                                output_from_h0=half, depth_replace=depth, pixel_kill=kill,
                                derived_shader_control=(0 if half else 0x40) | (0xe if depth else 0))
                decoder = raw
            record = dict(record_offset=cursor, cg_offset=offset, cg_bytes=total,
                          outer_header_hex=data[cursor:offset].hex(), stage=stage,
                          profile=profile, revision=revision, ucode_offset=ucode,
                          ucode_bytes=size, instruction_slots=instruction_count,
                          logical_instructions=logical_instructions, metadata=metadata,
                          raw_sha256=sha(raw), decoder_sha256=sha(decoder),
                          cg_sha256=sha(data[offset:offset+total]))
            candidates.append((record, data[offset:offset+total], decoder))
        if len(candidates) != 1:
            raise ValueError(f"Unsupported or ambiguous record at 0x{cursor:x}")
        record, cg, decoder = candidates[0]
        records.append((record, cg, decoder))
        cursor = record["cg_offset"] + record["cg_bytes"]
    return records


def extract(paths, destination):
    sources = []
    blobs = {}
    for path in paths:
        data = path.read_bytes()
        parsed = parse_library(data)
        if len({r[0]["stage"] for r in parsed}) != 1:
            raise ValueError("Mixed-stage library: " + str(path))
        # Independently reconstruct the entire library, including opaque state.
        rebuilt = b"".join(bytes.fromhex(r["outer_header_hex"]) + cg for r, cg, _ in parsed)
        if rebuilt != data:
            raise ValueError("Library reconstruction differs")
        records = []
        for record, cg, decoder in parsed:
            record["cg_file"] = "cg/" + record["cg_sha256"] + ".cg"
            record["decoder_file"] = "raw/" + record["decoder_sha256"] + "." + record["stage"]
            for filename, value in ((record["cg_file"], cg), (record["decoder_file"], decoder)):
                if filename in blobs and blobs[filename] != value:
                    raise ValueError("Content-address collision")
                blobs[filename] = value
            records.append(record)
        sources.append(dict(path=str(path.resolve()), bytes=len(data), sha256=sha(data),
                            exact_reconstruction=True, records=records))
    destination.mkdir(parents=True, exist_ok=False)
    for name, content in blobs.items():
        target = destination / name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(content)
    summary = dict(records=sum(len(s["records"]) for s in sources),
                   vertex_records=sum(r["stage"] == "vp" for s in sources for r in s["records"]),
                   fragment_records=sum(r["stage"] == "fp" for s in sources for r in s["records"]),
                   unique_vertex_programs=sum(n.endswith(".vp") for n in blobs),
                   unique_fragment_programs=sum(n.endswith(".fp") for n in blobs),
                   unique_cg_programs=sum(n.endswith(".cg") for n in blobs))
    result = dict(kind="Lossless title-specific RTSC/Cg extraction", summary=summary, sources=sources,
                  reference="https://github.com/RPCS3/rpcs3/blob/master/rpcs3/Emu/RSX/Program/CgBinaryProgram.h",
                  limitation="Raw programs and Cg metadata only. Opaque outer state is preserved, not decoded. No complete draw/texture/pipeline state; not installed as production preload recipes.")
    (destination / "manifest.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(extract(args.sources, args.out)))


if __name__ == "__main__":
    main()
