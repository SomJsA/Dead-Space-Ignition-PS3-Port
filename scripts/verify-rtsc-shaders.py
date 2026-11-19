"""Compile extracted game programs with the actual HLSL decompilers and D3DCompile.

This is an offline translation check with default texture/branch state, not a
rendering oracle or a complete-pipeline cache importer. It creates no window.
"""
import argparse
import ctypes as C
import hashlib
import importlib.util
import json
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extracted", type=Path, required=True)
    parser.add_argument("--oracle", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads((args.extracted / "manifest.json").read_text(encoding="utf-8"))
    # Validate source reconstruction and blob identities before using native code.
    records = {}
    for source in manifest["sources"]:
        reconstructed = bytearray()
        for r in source["records"]:
            cg = (args.extracted / r["cg_file"]).read_bytes()
            raw = (args.extracted / r["decoder_file"]).read_bytes()
            if digest(cg) != r["cg_sha256"] or digest(raw) != r["decoder_sha256"]:
                raise ValueError("Extracted blob hash differs")
            reconstructed.extend(bytes.fromhex(r["outer_header_hex"]))
            reconstructed.extend(cg)
            meta = r["metadata"]
            key = (r["stage"], r["decoder_sha256"], meta.get("derived_shader_control", 0), meta.get("instruction_slot", 0))
            records[key] = r
        if digest(reconstructed) != source["sha256"] or len(reconstructed) != source["bytes"]:
            raise ValueError("Reconstruction hash differs")
    args.out.mkdir(parents=True, exist_ok=False)
    oracle = C.CDLL(str(args.oracle.resolve()))
    decode = oracle.rtsc_decompile
    decode.argtypes = [C.c_uint, C.c_void_p, C.c_uint, C.c_uint, C.c_uint, C.c_void_p, C.c_uint]
    decode.restype = C.c_int
    spec = importlib.util.spec_from_file_location("cache_oracle", Path(__file__).with_name("verify-d3d12-shader-cache.py"))
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    compiler = C.WinDLL("d3dcompiler_47.dll")
    compiler_path, signature = helper.compiler_identity(compiler)
    compile_shader = compiler.D3DCompile
    compile_shader.argtypes = [C.c_void_p, C.c_size_t, C.c_char_p, C.c_void_p, C.c_void_p,
                               C.c_char_p, C.c_char_p, C.c_uint, C.c_uint,
                               C.POINTER(C.c_void_p), C.POINTER(C.c_void_p)]
    compile_shader.restype = C.c_long

    def method(ptr, index, result, *arguments):
        table = C.cast(ptr, C.POINTER(C.POINTER(C.c_void_p))).contents
        return C.WINFUNCTYPE(result, C.c_void_p, *arguments)(table[index])

    def blob_bytes(ptr):
        if not ptr:
            return b""
        start = method(ptr, 3, C.c_void_p)(ptr)
        length = method(ptr, 4, C.c_size_t)(ptr)
        return C.string_at(start, length)

    results = []
    output = C.create_string_buffer(2 * 1024**2)
    for key, r in sorted(records.items()):
        stage, raw_sha, control, slot = key
        raw = (args.extracted / r["decoder_file"]).read_bytes()
        output[0] = b"\0"
        decoded = decode(stage == "fp", raw, len(raw), control, slot, output, len(output))
        entry = dict(stage=stage, decoder_sha256=raw_sha, control=control,
                     instruction_slot=slot, decoded_instructions=decoded,
                     expected_instructions=r["logical_instructions"])
        if decoded < 0:
            entry["compiled"] = False
            results.append(entry)
            continue
        hlsl = output.value
        identity = digest(hlsl)
        (args.out / (identity + ".hlsl")).write_bytes(hlsl)
        code, errors = C.c_void_p(), C.c_void_p()
        try:
            target = b"ps_5_0" if stage == "fp" else b"vs_5_0"
            hr = compile_shader(hlsl, len(hlsl), b"rtsc-offline", None, None, b"main", target,
                                0, 0, C.byref(code), C.byref(errors))
            entry.update(hlsl_sha256=identity, compiled=hr >= 0,
                         todo_lines=[line.strip().decode("utf-8", "replace") for line in hlsl.splitlines() if b"TODO:" in line])
            if hr >= 0:
                bytecode = blob_bytes(code)
                bytecode_sha = digest(bytecode)
                (args.out / (bytecode_sha + ".dxbc")).write_bytes(bytecode)
                entry["bytecode_sha256"] = bytecode_sha
            else:
                entry["compiler_error"] = blob_bytes(errors).decode("utf-8", "replace")[:1600]
        finally:
            for ptr in (code, errors):
                if ptr:
                    method(ptr, 2, C.c_ulong)(ptr)
        results.append(entry)
    summary = dict(variants=len(results), vertex_variants=sum(r["stage"] == "vp" for r in results),
                   fragment_variants=sum(r["stage"] == "fp" for r in results),
                   compiled=sum(r["compiled"] for r in results),
                   decode_failures=sum(r["decoded_instructions"] < 0 for r in results),
                   instruction_count_mismatches=sum(r["decoded_instructions"] != r["expected_instructions"] for r in results),
                   variants_with_todo=sum(bool(r.get("todo_lines")) for r in results))
    report = dict(kind="Native offline RTSC decompile and D3DCompile coverage", summary=summary,
                  manifest_sha256=digest((args.extracted / "manifest.json").read_bytes()),
                  oracle_sha256=digest(args.oracle.read_bytes()), compiler=compiler_path,
                  compiler_signature=signature.hex(), records=results,
                  assumptions="Default 2D textures, no vertex textures, branch bits zero. Cg output/depth control and VP instruction slot retained. Backend draw-specific transforms, shadow/alpha/MRT/texture variants and PSOs are not reconstructed; compile success does not prove rendering equivalence.")
    (args.out / "report.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(summary))
    if summary["decode_failures"] or summary["instruction_count_mismatches"] or summary["compiled"] != summary["variants"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
