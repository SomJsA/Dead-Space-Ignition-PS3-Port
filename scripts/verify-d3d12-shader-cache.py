"""Read-only native D3DCompile oracle for every shader in a local RSX cache.

Verifies complete keys/envelopes then recompiles the stored exact HLSL/options
with the system D3DCompiler_47.dll. PSO driver blobs are counted separately.
"""
from __future__ import annotations
import argparse
import ctypes as C
import hashlib
import json
from pathlib import Path
import struct


def fnv(data: bytes, seed=14695981039346656037):
    for value in data:
        seed = ((seed ^ value) * 1099511628211) & ((1 << 64) - 1)
    return seed


def compiler_identity(dll):
    kernel = C.WinDLL("kernel32.dll")
    path = C.create_unicode_buffer(32768)
    kernel.GetModuleFileNameW.argtypes = [C.c_void_p, C.c_wchar_p, C.c_uint32]
    if not kernel.GetModuleFileNameW(dll._handle, path, len(path)):
        raise OSError("Compiler DLL path unavailable")
    attributes = C.create_string_buffer(36)
    kernel.GetFileAttributesExW.argtypes = [C.c_wchar_p, C.c_int, C.c_void_p]
    if not kernel.GetFileAttributesExW(path.value, 0, attributes):
        raise OSError("Compiler DLL identity unavailable")
    return path.value, attributes.raw[20:36]


def verify(folder: Path, current_only=False) -> dict:
    dll = C.WinDLL("d3dcompiler_47.dll")
    compiler_path, compiler_signature = compiler_identity(dll)
    compile_shader = dll.D3DCompile
    compile_shader.argtypes = [C.c_void_p, C.c_size_t, C.c_char_p, C.c_void_p, C.c_void_p,
                               C.c_char_p, C.c_char_p, C.c_uint, C.c_uint,
                               C.POINTER(C.c_void_p), C.POINTER(C.c_void_p)]
    compile_shader.restype = C.c_long

    def method(pointer, index, result, *arguments):
        vtable = C.cast(pointer, C.POINTER(C.POINTER(C.c_void_p))).contents
        return C.WINFUNCTYPE(result, C.c_void_p, *arguments)(vtable[index])

    def release(pointer):
        if pointer:
            method(pointer, 2, C.c_ulong)(pointer)

    records, driver_blobs, other_compilers = [], 0, 0
    for path in sorted(folder.glob("*.rsxc")):
        raw = path.read_bytes()
        magic, kn, vn, checksum = struct.unpack_from("<8sIIQ", raw)
        if magic != b"RSXC001\0" or not 0 < kn <= 2 * 1024**2 or not 0 < vn <= 16 * 1024**2 or len(raw) != 24 + kn + vn:
            raise ValueError("Invalid envelope: " + str(path))
        key, cached = raw[24:24+kn], raw[24+kn:]
        if fnv(cached) != checksum or path.stem != f"{fnv(key):016x}{fnv(key, 7809847782465536322):016x}":
            raise ValueError("Cache checksum/name differs: " + str(path))
        offset = 0

        def sized():
            nonlocal offset
            n, = struct.unpack_from("<Q", key, offset)
            offset += 8
            if n > len(key) - offset:
                raise ValueError("Invalid sized key field")
            data = key[offset:offset+n]
            offset += n
            return data

        version, kind = sized(), sized()
        if not (version.startswith(b"rsx-d3d12-cache-v1:") or version == b"rsx-d3d12-cache-v2"):
            raise ValueError("Unknown compiler cache schema")
        if kind == b"graphics-pso":
            driver_blobs += 1
            continue
        if kind != b"shader":
            raise ValueError("Unknown cache kind")
        if current_only and key[offset:offset+16] != compiler_signature:
            other_compilers += 1
            continue
        offset += 16  # compiler last-write FILETIME and file-size high/low
        source_name, entry, target = sized(), sized(), sized()
        flags1, flags2 = struct.unpack_from("<II", key, offset)
        offset += 8
        source = sized()
        if offset != len(key):
            raise ValueError("Shader key has trailing data")
        blob, errors = C.c_void_p(), C.c_void_p()
        hr = compile_shader(source, len(source), source_name, None, None, entry, target,
                            flags1, flags2, C.byref(blob), C.byref(errors))
        try:
            if hr < 0 or not blob:
                raise ValueError("Native shader reference compile failed: " + str(path))
            size = method(blob, 4, C.c_size_t)(blob)
            pointer = method(blob, 3, C.c_void_p)(blob)
            reference = C.string_at(pointer, size)
            if reference != cached:
                raise ValueError("Cached shader differs from native compile: " + str(path))
            records.append({"file": path.name, "target": target.decode("ascii"),
                            "source_sha256": hashlib.sha256(source).hexdigest(),
                            "bytecode_sha256": hashlib.sha256(cached).hexdigest(), "bytes": size})
        finally:
            release(blob)
            release(errors)
    if not records:
        raise ValueError("No native shader records found")
    return {"kind": "read-only exact native D3DCompile cache oracle", "folder": str(folder.resolve()),
            "shader_count": len(records), "driver_blob_count": driver_blobs,
            "compiler_path": compiler_path, "compiler_signature": compiler_signature.hex(),
            "other_compiler_shaders_skipped": other_compilers,
            "bytecode_mismatches": 0, "shaders": records,
            "limitation": "PSO blobs require native CreateGraphicsPipelineState validation and are not recompiled by this oracle."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--current-compiler-only", action="store_true")
    args = parser.parse_args()
    report = verify(args.cache, args.current_compiler_only)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print(json.dumps({k: v for k, v in report.items() if k != "shaders"}))


if __name__ == "__main__":
    main()
