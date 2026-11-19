"""Reproducibly lift native image-202 entries missing from the original registry.

Keep the existing generated module intact. The supplementary source retains
its normal internal callees but registers only the manifest's observed entries.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys


def generate(elf: Path, manifest: Path, sdk_tools: Path, output: Path) -> dict:
    spec = json.loads(manifest.read_text(encoding="utf-8"))
    data = elf.read_bytes()
    if data[:6] != b"\x7fELF\x01\x02" or struct.unpack_from(">H", data, 18)[0] != 23:
        raise ValueError("Expected a big-endian ELF32 SPU module")
    phoff = struct.unpack_from(">I", data, 28)[0]
    entry_size, count = struct.unpack_from(">HH", data, 42)
    payload = None
    for i in range(count):
        kind, offset, address, _, size, _, _, _ = struct.unpack_from(">8I", data, phoff + i * entry_size)
        if kind == 1 and address == spec["local_store_base"] and size == spec["payload_bytes"]:
            payload = data[offset:offset + size]
    if payload is None or hashlib.sha256(payload).hexdigest() != spec["payload_sha256"]:
        raise ValueError("Geometry payload differs from the verified native module")
    entries = sorted(int(value, 0) for value in spec["entries"])
    base = spec["local_store_base"]
    if len(set(entries)) != len(entries) or any(pc & 3 or not base <= pc < base + len(payload) for pc in entries):
        raise ValueError("Invalid or duplicate supplementary entry")
    source = output / "spu_recomp.c"
    if source.exists() and "dsign_geometry_extra_" not in source.read_text(encoding="utf-8"):
        raise FileExistsError("Refusing to overwrite a different generated module")
    output.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, str(sdk_tools / "spu_lifter.py"), "--auto-functions", str(elf),
               "--extra-funcs", ",".join(hex(pc) for pc in entries), "--return-entries", "--merge-chunks",
               "--symbol-prefix", "dsign_geometry_extra_", "--output", str(output),
               "--report", str(output / "lifter-report.json")]
    result = subprocess.run(command, capture_output=True, text=True)
    (output / "generation.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode:
        raise RuntimeError("Supplementary lift failed; inspect generation.log")
    generated = source.read_text(encoding="utf-8")
    start = generated.index("static const spu_func_entry spu_function_table[] = {")
    end = generated.index("\n};", start)
    table = generated[start:end]
    registered = set()
    pattern = re.compile(r"(?m)^    \{ 0x([0-9A-F]{8})u, [^\n]+\n")

    def retain(match):
        pc = int(match.group(1), 16)
        if pc in entries:
            registered.add(pc)
            return match.group()
        return ""

    filtered = pattern.sub(retain, table)
    if registered != set(entries):
        raise ValueError("Lifter did not emit every requested supplementary entry")
    generated = generated[:start] + filtered + generated[end:]
    source.write_text(generated, encoding="utf-8", newline="\n")
    report = {"image": spec["image"], "payload_sha256": spec["payload_sha256"],
              "registered_entries": [hex(pc) for pc in entries], "only_observed_entries_registered": True,
              "original_generated_module_modified": False, "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "command": command}
    (output / "generation-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--sdk-tools", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = generate(args.elf, args.manifest, args.sdk_tools, args.out)
    print(json.dumps({"image": report["image"], "entries": report["registered_entries"]}))
