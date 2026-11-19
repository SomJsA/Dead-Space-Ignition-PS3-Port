"""Exercise the backend's actual snapshot helper on every original FP program."""
import argparse
import ctypes as C
import hashlib
import json
from pathlib import Path
import struct


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--extracted", type=Path, required=True)
    p.add_argument("--oracle", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    manifest = json.loads((a.extracted / "manifest.json").read_text())
    dll = C.CDLL(str(a.oracle.resolve()))
    for name, types in (("rtsc_fp_snapshot", [C.c_void_p, C.c_uint, C.c_uint, C.c_void_p]),
                        ("rtsc_fp_size", [C.c_void_p, C.c_uint]),
                        ("rtsc_fp_hash", [C.c_void_p, C.c_uint]),
                        ("rtsc_fp_constants", [C.c_void_p, C.c_uint, C.c_void_p])):
        fn = getattr(dll, name)
        fn.argtypes = types
        fn.restype = C.c_uint
    records = {}
    for source in manifest["sources"]:
        for r in source["records"]:
            if r["stage"] == "fp":
                records[r["decoder_sha256"]] = r
    results, terminal_constants = [], []
    for digest, r in records.items():
        raw = (a.extracted / r["decoder_file"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == digest
        expected = r["ucode_bytes"]
        old_size = dll.rtsc_fp_size(raw, min(4096, len(raw)))
        buffer = C.create_string_buffer(8208)
        C.memset(buffer, 0xa5, len(buffer))
        size = dll.rtsc_fp_snapshot(raw, len(raw), 8192, buffer)
        assert size == expected == len(raw)
        assert buffer.raw[:size] == raw
        assert buffer.raw[size:] == b"\xa5" * (len(buffer)-size)
        code_hash = dll.rtsc_fp_hash(raw, len(raw))
        assert dll.rtsc_fp_hash(buffer, 8192) == code_hash
        constants, saved_constants = C.create_string_buffer(2048), C.create_string_buffer(2048)
        count = dll.rtsc_fp_constants(raw, len(raw), constants)
        assert dll.rtsc_fp_constants(buffer, size, saved_constants) == count
        assert constants.raw == saved_constants.raw
        if len(raw) <= 4096:
            assert old_size == size
            assert dll.rtsc_fp_hash(raw, 4096) == code_hash  # END prevents reading past raw.
        else:
            assert old_size == 0
        C.memset(buffer, 0xa5, len(buffer))
        assert dll.rtsc_fp_snapshot(raw, len(raw)-16, 8192, buffer) == 0
        assert buffer.raw == b"\xa5" * len(buffer)
        C.memset(buffer, 0xa5, len(buffer))
        limited = dll.rtsc_fp_snapshot(raw, len(raw), 4096, buffer)
        assert limited == (size if size <= 4096 else 0)
        if not limited:
            assert buffer.raw == b"\xa5" * len(buffer)
        # Find actual terminal-instruction constants for the guard-page test.
        cursor = 0
        while cursor + 16 <= len(raw):
            words = tuple(((w << 16) & 0xffffffff) | (w >> 16) for w in struct.unpack_from(">4I", raw, cursor))
            start = cursor
            cursor += 16
            has_constant = not words[2] & 0x80000000 and any(w & 3 == 2 for w in words[1:])
            if has_constant:
                cursor += 16
            if words[0] & 1:
                if has_constant:
                    terminal_constants.append((r["decoder_file"], start))
                break
        results.append(dict(decoder_sha256=digest, bytes=size, old_4096_size=old_size,
                            constants=count, code_hash=code_hash))
    assert results and len([r for r in results if r["bytes"] > 4096]) == 13
    assert terminal_constants
    result = dict(kind="Actual backend snapshot helper, original-game corpus", programs=len(results),
        previously_incomplete=13, byte_exact_copies=len(results), hash_and_constant_matches=len(results),
        truncated_inputs_rejected=len(results), actual_terminal_constant_programs=terminal_constants,
        oracle_sha256=hashlib.sha256(a.oracle.read_bytes()).hexdigest(), records=results)
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("records", "actual_terminal_constant_programs")}))


if __name__ == "__main__":
    main()
