"""Check real library reconstruction and reject corrupted/unsupported records."""
import argparse
import importlib.util
import json
from pathlib import Path
import struct


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library_directory", type=Path)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("rtsc", Path(__file__).with_name("extract-rtsc-shaders.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    vp = (args.library_directory / "shader_vs_49.rtsc").read_bytes()
    fp = (args.library_directory / "shader_ps_87.rtsc").read_bytes()
    cases = 0

    def reject(name, data):
        nonlocal cases
        try:
            module.parse_library(data)
        except ValueError:
            cases += 1
        else:
            raise AssertionError("Unexpected acceptance: " + name)

    reject("empty", b"")
    reject("truncated_tail", vp[:-16])
    reject("appended_aligned_garbage", vp + bytes(16))
    reject("unaligned", fp[:-1])
    first = module.parse_library(vp)[0][0]
    cg = first["cg_offset"]
    for name, at, value in (("unknown_profile", cg, 0),
                            ("ucode_out_of_bounds", cg+28, 0xfffffff0),
                            ("unknown_parameters", cg+12, 1),
                            ("inconsistent_instruction_count", cg+32, 999)):
        data = bytearray(vp)
        struct.pack_into(">I", data, at, value)
        reject(name, data)
    data = bytearray(vp)
    data[cg+first["cg_bytes"]-1] &= 0xfe
    reject("missing_vp_end", data)
    libraries = 0
    for path in args.library_directory.glob("*.rtsc"):
        data = path.read_bytes()
        parsed = module.parse_library(data)
        rebuilt = b"".join(bytes.fromhex(r["outer_header_hex"]) + binary for r, binary, _ in parsed)
        if rebuilt != data:
            raise AssertionError("Reconstruction differs: " + str(path))
        libraries += 1
    if libraries != 3:
        raise AssertionError("Expected all three original libraries")
    print(json.dumps(dict(negative_cases_passed=cases, exact_libraries=libraries)))


if __name__ == "__main__":
    main()
