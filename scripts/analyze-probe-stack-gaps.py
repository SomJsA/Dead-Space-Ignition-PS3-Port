"""Correlate native Present gaps with real x64 snapshot-unwound call chains.

Counts include waits and are not CPU-time percentages. Uses native QPC, never
reader log timestamps. Symbolizes only the matching frozen executable/PDB.
"""
from __future__ import annotations
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import subprocess


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def analyze(report_path: Path, symbolizer: Path, frozen_executable: Path | None = None) -> dict:
    report = read_json(report_path)
    measurement_path = Path(report["measurement"]["path"])
    measure = read_json(measurement_path)
    session = measure["session"]
    executable = frozen_executable if frozen_executable is not None else Path(session["executable"])
    pdb = executable.with_suffix(".pdb")
    if sha(executable) != session["executable_sha256"] or sha(pdb) != session["pdb_sha256"]:
        raise ValueError("Frozen executable/PDB identity changed")
    origin, frequency = measure["clock_start_ticks"], measure["clock_frequency"]
    finish = origin + round(measure["seconds"] * frequency)
    threads, addresses = [], set()
    for item in report["samplers"]:
        path = report_path.parent.parent / (item["label"] + ".json")
        data = read_json(path)
        sample = data["sampling"]
        if (sample["mode"] != "snapshot-stack-unwind" or sample["timestamp_frequency"] != frequency
                or sample["pid"] != session["pid"] or data["session"]["stamp"] != session["stamp"]
                or data["session"]["executable_sha256"] != session["executable_sha256"]):
            raise ValueError("Stack sample identity, mode or clock differs")
        base = int(sample["image_base"], 16)
        image = next(m for m in sample["modules"] if int(m["base"], 16) == base)
        rows = list(csv.DictReader(Path(sample["timeline_file"]).open(encoding="utf-8-sig")))
        if len(rows) != sample["samples"]:
            raise ValueError("Timeline sample count differs")
        previous = 0
        for row in rows:
            row["tick"] = int(row["timestamp_ticks"])
            if row["tick"] <= previous:
                raise ValueError("Nonmonotonic timeline")
            previous = row["tick"]
            row["pcs"] = [int(x, 16) for x in row["stack"].strip(";").split(";")]
            for pc in row["pcs"]:
                if base <= pc < base + image["size"]:
                    addresses.add(pc - base)
        threads.append({"report": str(path.resolve()), "sample": sample, "rows": rows})
    command = [str(symbolizer), "--obj=" + str(executable), "--pdb=" + str(pdb),
               "--relative-address", "--output-style=JSON"]
    result = subprocess.run(command, input="\n".join(hex(a) for a in sorted(addresses)) + "\n",
                            capture_output=True, text=True, check=True, timeout=60)
    at, decoder, symbols = 0, json.JSONDecoder(), {}
    while result.stdout[at:].strip():
        at += len(result.stdout[at:]) - len(result.stdout[at:].lstrip())
        records, at = decoder.raw_decode(result.stdout, at)
        for record in records if isinstance(records, list) else [records]:
            symbols[int(record["Address"], 16)] = record.get("Symbol", [])

    def frame(pc, sample):
        module = next((m for m in sample["modules"]
                       if int(m["base"], 16) <= pc < int(m["base"], 16) + m["size"]), None)
        if not module:
            return {"address": hex(pc), "module": "unmapped"}
        rva = pc - int(module["base"], 16)
        value = {"address": hex(pc), "module": Path(module["path"]).name,
                 "rva": hex(rva)}
        if int(module["base"], 16) == int(sample["image_base"], 16):
            value["symbols"] = symbols.get(rva, [])
        return value

    output = []
    for thread in threads:
        sample, rows = thread["sample"], thread["rows"]
        selected = [r for r in rows if origin <= r["tick"] < finish]

        def frames(row):
            return [frame(pc, sample) for pc in row["pcs"]]

        def chain(row):
            return tuple(f["symbols"][-1].get("FunctionName", "unresolved")
                         for f in frames(row) if f.get("symbols"))

        leaf_counts = Counter()
        leaf_line_counts = Counter()
        leaf_address_counts = Counter()
        inclusive_counts = Counter()
        for row in selected:
            leaf_frames = [f for f in frames(row) if f.get("symbols")]
            leaves = [f["symbols"][0] for f in leaf_frames]
            names = [leaf.get("FunctionName", "unresolved") for leaf in leaves]
            if names:
                leaf_counts[names[0]] += 1
                leaf_line_counts[(names[0], leaves[0].get("FileName", ""),
                                  leaves[0].get("Line", 0))] += 1
                leaf_address_counts[leaf_frames[0]["address"]] += 1
            inclusive_counts.update(set(names))

        gaps = []
        for gap in measure["frame_gap_samples"]:
            end = round(gap["native_qpc_seconds"] * frequency)
            start = end - round(gap["gap_ms"] * frequency / 1000)
            nearby = [r for r in rows if start <= r["tick"] <= end]
            gaps.append({"gap": gap, "start_ticks": start, "end_ticks": end,
                         "snapshots": [{"offset_ms": (r["tick"] - start) * 1000 / frequency,
                                        "suspend_ms": int(r["suspend_ticks"]) * 1000 / frequency,
                                        "frames": frames(r)} for r in nearby]})
        output.append({"tid": sample["tid"], "report": thread["report"],
                       "samples_in_window": len(selected), "max_suspend_ms": sample["max_suspend_ms"],
                       "unwound_samples": sample["unwound_samples"],
                       "executable_chain_counts": [{"chain": list(c), "samples": n}
                                                   for c, n in Counter(chain(r) for r in selected).most_common(20)],
                       "leaf_function_counts": [{"function": name, "samples": n}
                                                for name, n in leaf_counts.most_common(30)],
                       "leaf_line_counts": [{"function": name, "file": source,
                                             "line": line, "samples": n}
                                            for (name, source, line), n in leaf_line_counts.most_common(30)],
                       "leaf_address_counts": [{"address": address, "samples": n}
                                               for address, n in leaf_address_counts.most_common(30)],
                       "inclusive_function_counts": [{"function": name, "samples": n}
                                                     for name, n in sorted(inclusive_counts.items(), key=lambda item: (-item[1], item[0]))[:30]],
                       "gaps": gaps})
    return {"kind": "native QPC Present gaps and real captured-stack unwind",
            "measurement": str(measurement_path), "measurement_sha256": sha(measurement_path),
            "executable_sha256": session["executable_sha256"], "pdb_sha256": session["pdb_sha256"],
            "threads": output,
            "limitations": ["Snapshots include waits, not CPU percentages or complete continuous traces.",
                            "Sampled threads are briefly suspended; pause durations are recorded.",
                            "StackWalk64 uses captured stack after resume; unsupported frames can truncate the chain.",
                            "Native Present gaps are API-call intervals, not GPU scanout measurements."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--symbolizer", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--frozen-executable", type=Path)
    args = parser.parse_args()
    data = analyze(args.report, args.symbolizer, args.frozen_executable)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({"output": str(args.out), "threads": len(data["threads"]),
                      "gaps_per_thread": [len(t["gaps"]) for t in data["threads"]]}))


if __name__ == "__main__":
    main()
