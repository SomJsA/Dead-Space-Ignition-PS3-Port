"""Freeze only verified current-compiler cache records into a new local seed."""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import struct
from importlib.util import spec_from_file_location, module_from_spec


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    coverage = "Observed native minigame/UI recipes only; not complete-game coverage."
    source_manifest = a.source / "manifest.json"
    source_manifest_sha256 = None
    if source_manifest.exists():
        metadata = source_manifest.read_bytes()
        declared = json.loads(metadata.decode("utf-8-sig"))
        coverage = declared.get("coverage", coverage)
        source_manifest_sha256 = hashlib.sha256(metadata).hexdigest()
    spec = spec_from_file_location("cache_oracle", Path(__file__).with_name("verify-d3d12-shader-cache.py"))
    oracle = module_from_spec(spec)
    spec.loader.exec_module(oracle)
    compiler, signature = oracle.compiler_identity(ctypes.WinDLL("d3dcompiler_47.dll"))
    chosen = []
    for path in sorted(a.source.glob("*.rsxc")):
        raw = path.read_bytes()
        magic, kn, vn, checksum = struct.unpack_from("<8sIIQ", raw)
        if magic != b"RSXC001\0" or not 0 < kn <= 2*1024**2 or not 0 < vn <= 16*1024**2 or len(raw) != 24+kn+vn:
            raise ValueError("Invalid cache envelope: " + str(path))
        key, payload = raw[24:24+kn], raw[24+kn:]
        if oracle.fnv(payload) != checksum or path.stem != f"{oracle.fnv(key):016x}{oracle.fnv(key,7809847782465536322):016x}":
            raise ValueError("Cache integrity differs: " + str(path))
        offset = 0
        def sized():
            nonlocal offset
            n, = struct.unpack_from("<Q", key, offset)
            offset += 8
            if n > len(key)-offset:
                raise ValueError("Invalid key field")
            v = key[offset:offset+n]
            offset += n
            return v
        version, kind = sized(), sized()
        if version != b"rsx-d3d12-cache-v2" or key[offset:offset+16] != signature:
            continue
        if kind not in (b"shader", b"graphics-pso"):
            raise ValueError("Unknown current cache kind")
        chosen.append((path, raw, kind.decode()))
    if not chosen or not any(kind == "shader" for _, _, kind in chosen) or not any(kind == "graphics-pso" for _, _, kind in chosen):
        raise ValueError("Source lacks current-compiler shader and pipeline recipes")
    a.out.mkdir(parents=True, exist_ok=False)
    records = []
    for path, raw, kind in chosen:
        (a.out/path.name).write_bytes(raw)
        records.append({"file":path.name,"kind":kind,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()})
    result = {"kind":"verified local shader preload seed", "compiler":compiler,
              "compiler_signature":signature.hex(),"records":records,
              "shaders":sum(x[2]=="shader" for x in chosen),"psos":sum(x[2]=="graphics-pso" for x in chosen),
              "coverage":coverage}
    if source_manifest_sha256:
        result["source_manifest_sha256"] = source_manifest_sha256
    (a.out/"manifest.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in result.items() if k!="records"}))


if __name__ == "__main__":
    main()
