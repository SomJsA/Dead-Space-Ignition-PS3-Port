"""Align native DISPLAY bins with read-only per-thread QPC/CPU observations.

CPU use comes from GetThreadTimes deltas, not instruction-snapshot counts.
DISPLAY timestamps are reader observations with buffering/rounding uncertainty;
these bins locate a diagnostic interval, not exact GPU/CPU frame boundaries.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def interpolate_cpu(rows: list[dict], tick: int) -> float | None:
    times = [row["tick"] for row in rows]
    if not rows or tick < times[0] or tick > times[-1]:
        return None
    index = bisect_right(times, tick) - 1
    if index + 1 == len(rows) or times[index] == tick:
        return float(rows[index]["cpu"])
    a, b = rows[index:index + 2]
    weight = (tick - a["tick"]) / (b["tick"] - a["tick"])
    return a["cpu"] + weight * (b["cpu"] - a["cpu"])


def analyze(measurement: Path, threads: list[Path]) -> dict:
    measure = read_json(measurement)
    origin, frequency = measure["clock_start_ticks"], measure["clock_frequency"]
    if frequency <= 0 or not measure["samples"]:
        raise ValueError("Measurement has no valid common clock or DISPLAY samples")
    loaded = []
    for path in threads:
        report = read_json(path)
        sample = report["sampling"]
        if (sample["timestamp_frequency"] != frequency or
                report["session"]["executable_sha256"] != measure["session"]["executable_sha256"] or
                report["session"]["pid"] != measure["session"]["pid"] or
                report["session"]["stamp"] != measure["session"]["stamp"]):
            raise ValueError("Sampler and measurement identity/clock differ")
        timeline = Path(sample["timeline_file"])
        with timeline.open(encoding="utf-8-sig", newline="") as stream:
            rows = [{"tick": int(row["timestamp_ticks"]),
                     "cpu": int(row["thread_cpu_100ns"]),
                     "rva": int(row["rva"], 16), "module": row["module"]}
                    for row in csv.DictReader(stream)]
        if len(rows) != sample["samples"] or not rows:
            raise ValueError("Timeline sample count differs from sampler report")
        if any(b["tick"] <= a["tick"] for a, b in zip(rows, rows[1:])):
            raise ValueError("Non-monotonic sampler timestamps")
        valid = [row for row in rows if row["cpu"] >= 0]
        if len(valid) < 2 or any(b["cpu"] < a["cpu"] for a, b in zip(valid, valid[1:])):
            raise ValueError("Invalid cumulative thread CPU times")
        loaded.append({"report": str(path.resolve()), "tid": sample["tid"],
                       "mode": sample.get("mode", "instruction-snapshots"),
                       "timeline": str(timeline), "rows": rows, "cpu_rows": valid,
                       "timeline_sha256": hashlib.sha256(timeline.read_bytes()).hexdigest(),
                       "cpu_query_failures": sample["cpu_time_query_failures"]})
    bins, previous = [], 0.0
    for index, display in enumerate(measure["samples"]):
        end = display["elapsed"]
        if end <= previous:
            raise ValueError("Non-monotonic DISPLAY observations")
        start_tick, end_tick = (round(origin + previous * frequency),
                                round(origin + end * frequency))
        observations = []
        for thread in loaded:
            a = interpolate_cpu(thread["cpu_rows"], start_tick)
            b = interpolate_cpu(thread["cpu_rows"], end_tick)
            selected = [row for row in thread["rows"] if start_tick <= row["tick"] < end_tick]
            modules = Counter(row["module"] for row in selected)
            observations.append({"tid": thread["tid"], "samples": len(selected),
                                 "cpu_cores": ((b - a) * 1e-7 / (end - previous)
                                               if a is not None and b is not None else None),
                                 "module_snapshot_counts": dict(modules.most_common())})
        bins.append({"start_elapsed": previous, "end_elapsed": end,
                     "first_interval_partial": index == 0,
                     "native_display_fps": display["presents"],
                     "guest_speed": display["speed"], "threads": observations})
        previous = end
    return {"kind": "common-clock native frame-log and thread CPU diagnostic",
            "measurement": str(measurement.resolve()),
            "measurement_sha256": hashlib.sha256(measurement.read_bytes()).hexdigest(),
            "session_stamp": measure["session"]["stamp"], "pid": measure["session"]["pid"],
            "executable_sha256": measure["session"]["executable_sha256"],
            "clock_frequency": frequency, "clock_start_ticks": origin,
            "threads": [{k: v for k, v in thread.items() if k not in ("rows", "cpu_rows")}
                        for thread in loaded], "bins": bins,
            "limitations": ["CPU deltas are kernel+user GetThreadTimes values in 100 ns units, linearly interpolated at bin edges.",
                            "Windows CPU accounting granularity and frame-log buffering limit short-interval precision.",
                            "DLL/instruction snapshots include waiting and must not be treated as CPU-time percentages.",
                            "Only selected threads are sampled; other process/host activity is outside this observation.",
                            ("CPU-only counters do not suspend threads or read contexts; enumeration/counter queries still add diagnostic overhead."
                             if all(thread["mode"] == "cpu-only-no-suspend" for thread in loaded)
                             else "Instruction sampling suspends selected threads briefly and can perturb performance."),
                            "Hidden native final-frame measurements do not prove foreground gameplay acceptance."]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measurement", type=Path, required=True)
    parser.add_argument("--thread", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = analyze(args.measurement, args.thread)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({"output": str(args.out.resolve()), "bins": len(report["bins"]),
                      "low_bins": [row for row in report["bins"] if row["native_display_fps"] < 20]},
                     ensure_ascii=True))


if __name__ == "__main__":
    main()
