"""Add original-library baseline HLSL recipes to a new exact-key preload seed.

Only shader recipes are generated. Complete PSOs are copied from observed native
draws; no texture/blend/depth/MRT pipeline state is invented. Runtime matching
still compares the full source/options/compiler key before accepting a shader.
"""
import argparse
import ctypes as C
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import struct


def sized(value):
    return struct.pack("<Q", len(value)) + value


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=Path, required=True)
    p.add_argument("--corpus", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        raise ValueError("Existing seed is preserved; choose a new output directory")
    spec = importlib.util.spec_from_file_location("cache_oracle", Path(__file__).with_name("verify-d3d12-shader-cache.py"))
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    dll = C.WinDLL("d3dcompiler_47.dll")
    compiler_path, signature = helper.compiler_identity(dll)
    corpus = json.loads((a.corpus / "report.json").read_text())
    if corpus["compiler_signature"] != signature.hex() or corpus["summary"]["compiled"] != corpus["summary"]["variants"]:
        raise ValueError("Corpus compiler differs or translation is incomplete")
    seed = json.loads((a.seed / "manifest.json").read_text(encoding="utf-8-sig"))
    if seed["compiler_signature"] != signature.hex():
        raise ValueError("Observed seed compiler differs")
    files, keys, records = {}, {}, []
    for r in seed["records"]:
        b = (a.seed / r["file"]).read_bytes()
        if hashlib.sha256(b).hexdigest() != r["sha256"]:
            raise ValueError("Observed seed hash differs")
        magic, kn, vn, checksum = struct.unpack_from("<8sIIQ", b)
        key, payload = b[24:24+kn], b[24+kn:]
        if r["kind"] not in ("shader", "graphics-pso") or not key.startswith(
                sized(b"rsx-d3d12-cache-v2") + sized(r["kind"].encode("ascii")) + signature):
            raise ValueError("Observed recipe version/kind/compiler differs")
        expected_name = f"{helper.fnv(key):016x}{helper.fnv(key,7809847782465536322):016x}.rsxc"
        if (magic != b"RSXC001\0" or not 0 < kn <= 2*1024**2 or not 0 < vn <= 16*1024**2
                or len(b) != 24+kn+vn or helper.fnv(payload) != checksum or expected_name != r["file"]):
            raise ValueError("Observed seed envelope/key differs")
        files[r["file"]] = b
        keys[key] = payload
        records.append(dict(r, origin="observed-native-draw"))
    compile_shader = dll.D3DCompile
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
        return C.string_at(method(ptr, 3, C.c_void_p)(ptr), method(ptr, 4, C.c_size_t)(ptr))

    candidates = {}
    for r in corpus["records"]:
        source = (a.corpus / (r["hlsl_sha256"] + ".hlsl")).read_bytes()
        if hashlib.sha256(source).hexdigest() != r["hlsl_sha256"]:
            raise ValueError("Corpus HLSL hash differs")
        if r["stage"] == "fp":
            # This is the exact b1 prefix/layout used by the native backend.
            pattern = rb"cbuffer PSConstants : register\(b1\) \{\n    float4 fp_constants\[\d+\];\n    float4 fp_alpha;\n\};\n"
            fixed = b"cbuffer PSConstants : register(b1) {\n    float4 rsx_texscale[4];\n    float4 fp_alpha;\n    float4 fp_constants[128];\n};\n"
            source, count = re.subn(pattern, lambda _: fixed, source)
            if count != 1:
                raise ValueError("Unsupported fragment constant layout")
            name, target = b"guest_fp", b"ps_5_0"
        elif r["stage"] == "vp":
            name, target = b"guest_vp2", b"vs_5_0"
        else:
            raise ValueError("Unknown shader stage")
        key = (sized(b"rsx-d3d12-cache-v2") + sized(b"shader") + signature
               + sized(name) + sized(b"main") + sized(target) + struct.pack("<II", 0, 0) + sized(source))
        candidates[key] = (source, name, target)
    observed_matches = added = 0
    for key, (source, name, target) in candidates.items():
        code, errors = C.c_void_p(), C.c_void_p()
        try:
            hr = compile_shader(source, len(source), name, None, None, b"main", target, 0, 0,
                                C.byref(code), C.byref(errors))
            if hr < 0 or not code:
                raise ValueError("Baseline native compile failed: " + blob_bytes(errors).decode("utf-8", "replace")[:800])
            bytecode = blob_bytes(code)
        finally:
            for ptr in (code, errors):
                if ptr:
                    method(ptr, 2, C.c_ulong)(ptr)
        if key in keys:
            if keys[key] != bytecode:
                raise ValueError("Exact observed recipe produces different bytecode")
            observed_matches += 1
            continue
        filename = f"{helper.fnv(key):016x}{helper.fnv(key,7809847782465536322):016x}.rsxc"
        blob = struct.pack("<8sIIQ", b"RSXC001\0", len(key), len(bytecode), helper.fnv(bytecode)) + key + bytecode
        if filename in files:
            raise ValueError("Cache filename collision")
        files[filename] = blob
        records.append(dict(file=filename, kind="shader", bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest(),
                            origin="original-rtsc-baseline", source_sha256=hashlib.sha256(source).hexdigest()))
        added += 1
    if observed_matches < 150:
        raise ValueError("Too few exact observed matches to validate backend recipe compatibility")
    a.out.mkdir(parents=True, exist_ok=False)
    for filename, blob in files.items():
        (a.out / filename).write_bytes(blob)
    result = dict(kind="Observed native pipelines plus original-library baseline shader preload seed",
        compiler=compiler_path, compiler_signature=signature.hex(), records=records,
        shaders=sum(r["kind"] == "shader" for r in records), psos=sum(r["kind"] == "graphics-pso" for r in records),
        baseline_candidates=len(candidates), exact_observed_matches=observed_matches, added_shaders=added,
        source_seed_manifest_sha256=hashlib.sha256((a.seed / "manifest.json").read_bytes()).hexdigest(),
        corpus_report_sha256=hashlib.sha256((a.corpus / "report.json").read_bytes()).hexdigest(),
        coverage="Original-library baseline: 2D textures, branch bits zero, no vertex textures; actual draw variants may still miss. Full PSOs only from previously observed native draws. Not full-campaign or pixel-equivalence acceptance.")
    (a.out / "manifest.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({k:result[k] for k in ("shaders", "psos", "baseline_candidates", "exact_observed_matches", "added_shaders")}))


if __name__ == "__main__":
    main()
