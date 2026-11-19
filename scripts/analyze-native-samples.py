"""Symbolize steady-state PS3_SAMPLE_RVAS blocks with the matching PE/PDB.

These are snapshots of all threads, including waiting threads, not CPU-time
percentages. Zero RVAs are outside the executable; do not discard that total.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess


def analyze(samples: Path, executable: Path, symbolizer: Path, last_blocks: int, scope: str = 'all') -> dict:
    blocks = []
    raw_samples = samples.read_bytes()
    for part in re.split(r"(?m)^# ", raw_samples.decode("utf-8"))[1:]:
        lines = part.splitlines()
        if not lines or not re.fullmatch(r"\d+ ms", lines[0]):
            raise ValueError("Invalid sample block header")
        values = [int(line, 16) for line in lines[1:] if line.strip()]
        blocks.append((int(lines[0].split()[0]), values))
    # A following report header proves that the previous report finished.
    # Ignore the live tail so partial fprintf writes cannot become fake RVAs.
    chosen = blocks[:-1][-last_blocks:]
    if not chosen or not all(values for _, values in chosen):
        raise ValueError("No complete nonempty sample blocks")
    counts = Counter(value for _, values in chosen for value in values)
    total, external = sum(counts.values()), counts.pop(0, 0)
    # stdin avoids Windows' command-line length limit for a large address set.
    pdb = executable.with_suffix('.pdb')
    command = [str(symbolizer), "--obj=" + str(executable.resolve()),
               "--relative-address", "--output-style=JSON"]
    if pdb.exists():
        command.append("--pdb=" + str(pdb.resolve()))
    result = subprocess.run(command,
                            input="\n".join(hex(value) for value in counts) + "\n",
                            capture_output=True, text=True, check=True, timeout=60)
    decoder, at, records = json.JSONDecoder(), 0, []
    while result.stdout[at:].strip():
        at += len(result.stdout[at:]) - len(result.stdout[at:].lstrip())
        item, at = decoder.raw_decode(result.stdout, at)
        records.extend(item if isinstance(item, list) else [item])
    by_function, by_line = Counter(), Counter()
    for record in records:
        address = int(record["Address"], 16)
        frames = record.get("Symbol", [])
        outer = frames[-1] if frames else {}
        inner = frames[0] if frames else {}
        name = outer.get("FunctionName") or "unresolved"
        source = inner.get("FileName", "")
        line = inner.get("Line", 0)
        by_function[name] += counts[address]
        by_line[(inner.get("FunctionName") or name, source, line)] += counts[address]
    if sum(by_function.values()) != total - external:
        raise ValueError("Symbolizer did not return every executable address")
    return {"kind": scope + "-thread stack snapshots, includes waiting; not CPU-time percentages",
            "executable": str(executable.resolve()), "source": str(samples.resolve()),
            "executable_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
            "pdb_sha256": hashlib.sha256(pdb.read_bytes()).hexdigest() if pdb.exists() else None,
            "sample_file_sha256": hashlib.sha256(raw_samples).hexdigest(), "live_tail_ignored": True,
            "block_end_ticks_ms": [tick for tick, _ in chosen], "blocks": len(chosen),
            "all_samples": total, "outside_executable": external,
            "executable_samples": total - external,
            "functions": [{"function": name, "samples": count} for name, count in by_function.most_common()],
            "lines": [{"function": name, "file": source, "line": line, "samples": count}
                      for (name, source, line), count in by_line.most_common()]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("samples", type=Path)
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--symbolizer", type=Path, required=True)
    parser.add_argument("--last-blocks", type=int, default=2)
    parser.add_argument("--scope", choices=('all', 'main', 'drain', 'single'), default='all')
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.last_blocks < 1:
        parser.error("--last-blocks must be positive")
    report = analyze(args.samples, args.exe, args.symbolizer, args.last_blocks, args.scope)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({**{k: report[k] for k in ("blocks", "all_samples", "outside_executable", "executable_samples")},
                      "top_functions": report["functions"][:12]}, ensure_ascii=False))
