#!/usr/bin/env python3
"""Evaluate a native gameplay measurement against the 120 Hz target levels."""

from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import math
from pathlib import Path
import re
import statistics


FRAME_BUDGET_MS = 1000.0 / 120.0


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def provenance(session: dict) -> dict:
    evidence = {"native_resolution": None, "executable_matches": False, "pdb_matches": False}
    try:
        log = Path(session["stderr"])
        with log.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                match = re.search(r"\[NATIVE-RES\].*output=(\d+)x(\d+) scale=(\d+).*geometry_rasterization=(\d+)", line)
                if match:
                    evidence["native_resolution"] = {
                        "width": int(match[1]), "height": int(match[2]), "scale": int(match[3]),
                        "geometry_rasterization": int(match[4]), "log": str(log), "line": line.strip(),
                    }
                    break
    except (KeyError, OSError, TypeError):
        pass
    try:
        executable = Path(session["executable"])
        expected = session["executable_sha256"]
        evidence["executable_matches"] = bool(expected and file_sha256(executable) == expected)
        pdb = Path(session["pdb"]) if session.get("pdb") else executable.with_suffix(".pdb")
        expected_pdb = session.get("pdb_sha256")
        evidence["pdb_matches"] = bool(expected_pdb and file_sha256(pdb) == expected_pdb)
    except (KeyError, OSError, TypeError):
        pass
    return evidence


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("no samples")
    position = (len(ordered) - 1) * fraction
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def rolling_minimum(timestamps: list[float], window_seconds: float = 1.0) -> int:
    if not timestamps:
        return 0
    last = timestamps[-1]
    starts = [start for start in timestamps if start + window_seconds <= last]
    if not starts:
        return len(timestamps)
    return min(
        bisect.bisect_left(timestamps, start + window_seconds)
        - bisect.bisect_left(timestamps, start)
        for start in starts
    )


def evaluate(scene: dict, min_seconds: float) -> dict:
    session = scene.get("session", {})
    samples = scene.get("frame_gap_samples") or []
    intervals = [float(row["gap_ms"]) for row in samples if row.get("gap_ms") is not None]
    speeds = [row.get("speed") for row in samples]
    timestamps = [float(row["native_qpc_seconds"]) for row in samples
                  if row.get("native_qpc_seconds") is not None]

    if not intervals:
        raise ValueError("measurement has no frame-gap samples")
    if len(timestamps) != len(intervals):
        raise ValueError("frame-gap samples lack native timestamps")
    if any(not math.isfinite(value) or value <= 0 for value in intervals):
        raise ValueError("frame intervals must be finite and positive")
    if any(not math.isfinite(value) for value in timestamps) or any(b <= a for a, b in zip(timestamps, timestamps[1:])):
        raise ValueError("native timestamps must be finite and strictly increasing")

    duration = sum(intervals) / 1000.0
    mean_fps = len(intervals) / duration if duration else 0.0
    p99 = percentile(intervals, 0.99)
    p999 = percentile(intervals, 0.999)
    maximum = max(intervals)
    worst_one_second = rolling_minimum(timestamps)
    missed_frame_boundaries = sum(value >= 2 * FRAME_BUDGET_MS for value in intervals)
    expected_presents = duration * 120.0
    missing_presents = max(0, math.ceil(expected_presents - len(intervals) - 1e-6))
    native_duration = timestamps[-1] - timestamps[0] + intervals[0] / 1000.0
    duration_consistent = abs(native_duration - duration) <= max(0.05, duration * 0.005)
    evidence = provenance(session)
    native = evidence["native_resolution"] or {}
    native_4k = all(native.get(k) == v for k, v in {
        "width": 3840, "height": 2160, "scale": 3, "geometry_rasterization": 1,
    }.items())
    gameplay = bool(re.fullmatch(r"hack_\d+_\d+\.(?:hack|crack|tur)", session.get("observed_gameplay_asset") or ""))
    speed_1x = all(type(speed) in (int, float) and speed == 1 for speed in speeds)

    common = [
        int(scene.get("seconds", 0)) >= min_seconds and duration >= min_seconds - 0.05,
        int(session.get("max_fps", 0)) == 120,
        speed_1x,
        duration_consistent,
        native_4k,
        evidence["executable_matches"] and evidence["pdb_matches"],
        gameplay,
    ]
    ready = all(common) and all([
        mean_fps >= 119.5,
        p99 <= 8.34,
        worst_one_second >= 117,
        missed_frame_boundaries == 0,
    ])
    strict = ready and all([
        p999 <= 8.34,
        maximum <= 8.34,
        missing_presents == 0,
    ])

    return {
        "level": "strict" if strict else "ready" if ready else "fail",
        "measurement_scope": "native 4K Present cadence; does not prove unique simulated or rendered game frames",
        "unique_game_frames_proven": False,
        "goal_complete": False,
        "provenance": evidence,
        "target": {
            "frame_budget_ms": FRAME_BUDGET_MS,
            "min_seconds": min_seconds,
            "mean_fps": 119.5,
            "p99_ms": 8.34,
            "worst_one_second_fps": 117,
        },
        "measurement": {
            "game": scene.get("game"),
            "seconds": scene.get("seconds"),
            "max_fps": session.get("max_fps"),
            "speed_1x": speed_1x,
            "samples": len(intervals),
            "effective_duration_seconds": duration,
            "native_timestamp_duration_seconds": native_duration,
            "mean_effective_fps": mean_fps,
            "p99_ms": p99,
            "p999_ms": p999,
            "maximum_ms": maximum,
            "worst_one_second_presents": worst_one_second,
            "intervals_at_or_above_two_refreshes": missed_frame_boundaries,
            "missing_present_equivalents": missing_presents,
        },
        "checks": {
            "duration": common[0],
            "cap_120": common[1],
            "guest_1x": common[2],
            "duration_consistent": common[3],
            "native_4k_verified": common[4],
            "binary_and_pdb_identity": common[5],
            "gameplay_asset": common[6],
            "mean_119_5": mean_fps >= 119.5,
            "p99_8_34ms": p99 <= 8.34,
            "worst_second_117": worst_one_second >= 117,
            "no_two_refresh_intervals": missed_frame_boundaries == 0,
            "strict_p999_and_zero_missed_presents": p999 <= 8.34
            and maximum <= 8.34
            and missing_presents == 0,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurement", type=Path)
    parser.add_argument("--min-seconds", type=float, default=60.0)
    parser.add_argument("--require", choices=("ready", "strict"), default="ready")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    scene = json.loads(args.measurement.read_text(encoding="utf-8-sig"))
    result = evaluate(scene, args.min_seconds)
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")

    rank = {"fail": 0, "ready": 1, "strict": 2}
    raise SystemExit(0 if rank[result["level"]] >= rank[args.require] else 1)


if __name__ == "__main__":
    main()
