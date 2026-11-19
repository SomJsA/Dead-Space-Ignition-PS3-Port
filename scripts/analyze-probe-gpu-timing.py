"""Correlate a frozen probe's CPU API waits and GPU batches on native QPC.

GPU timestamps describe elapsed time between GPU commands, including possible
preemption. They do not measure presentation/scan-out or all GPU utilization.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re


def fields(line):
    return dict(re.findall(r"([a-z_]+)=([^\s]+)", line))


def analyze(measurement):
    scene = json.loads(measurement.read_text(encoding="utf-8-sig"))
    if "clock_start_ticks" not in scene:
        expected_stamp = scene["session"]["stamp"]
        scene = json.loads(Path(scene["measurement"]["path"]).read_text(encoding="utf-8-sig"))
        if scene["session"]["stamp"] != expected_stamp:
            raise ValueError("Wrapper and measurement session identities differ")
    session = scene["session"]
    if session["kind"] != "hidden-native-probe" or session["flags"].get("D3D12_GPU_TIMESTAMPS") != "1":
        raise ValueError("GPU timestamp sampling was not explicitly enabled")
    actual = hashlib.sha256(Path(session["executable"]).read_bytes()).hexdigest()
    if actual != session["executable_sha256"]:
        raise ValueError("Frozen executable identity differs")
    stderr = Path(session["stderr"])
    raw = stderr.read_bytes()
    lines = raw.decode("utf-8", "replace").splitlines()
    if not any(line.startswith("[GPU_TIMING] enabled frequency=") for line in lines):
        raise ValueError("Runtime did not confirm timestamp initialization")
    begin = scene["clock_start_ticks"] / scene["clock_frequency"]
    end = begin + scene["cpu_window_seconds"]
    batches, syncs, summaries, native_gaps = {}, [], [], {}
    for line in lines:
        if line.startswith("[GPU_BATCH] "):
            f = fields(line)
            batches[int(f["batch"])] = dict(batch=int(f["batch"]), gpu_ms=float(f["gpu_ms"]),
                submit_qpc=float(f["submit_qpc"]), collect_qpc=float(f["collect_qpc"]))
        elif line.startswith("[GPU_SYNC] "):
            f = fields(line)
            stamp = float(f["qpc_seconds"])
            duration = float(f["duration_ms"])
            if stamp >= begin and stamp-duration/1000 <= end:
                syncs.append(dict(kind=f["kind"], context_batch=int(f["context_batch"]),
                    qpc_seconds=stamp, duration_ms=duration, signal_ms=float(f["signal_ms"]),
                    event_ms=float(f["event_ms"]), wait_ms=float(f["wait_ms"]), complete=int(f["complete"])))
        elif line.startswith("[GPU_TIMING] collected="):
            f = fields(line)
            summaries.append(dict(collected=int(f["collected"]), mean_ms=float(f["mean_ms"]),
                max_ms=float(f["max_ms"]), invalid=int(f["invalid"]), skipped=int(f["skipped"])))
        elif line.startswith("[FRAME_GAP] "):
            f = fields(line)
            native_gaps[float(f["qpc_seconds"])] = f
    gaps = []
    for gap in scene.get("frame_gap_samples", []):
        item = dict(gap)
        stamp = gap["native_qpc_seconds"]
        # Older readers can miss a final field before CRLF. Recover only
        # explicitly logged fields from the exact same native QPC record.
        logged = native_gaps.get(stamp, {})
        for key in ("sync_ms", "signal_ms", "event_ms", "wait_ms", "batch", "gpu_valid", "gpu_batch", "gpu_ms", "gpu_pending"):
            if item.get(key) is None and key in logged:
                item[key] = float(logged[key])
        start = stamp - gap["gap_ms"]/1000
        item["whole_interval_inside_measurement"] = start >= begin and stamp <= end
        batch = item.get("batch")
        if batch is not None:
            batch = int(batch)
        if item.get("gpu_valid") == 1 and item.get("gpu_batch") == batch:
            item["matching_gpu_batch_ms"] = item["gpu_ms"]
        else:
            item["matching_gpu_batch_ms"] = batches.get(batch, {}).get("gpu_ms")
        item["long_sync_calls"] = [s for s in syncs if s["qpc_seconds"] >= start and s["qpc_seconds"]-s["duration_ms"]/1000 <= stamp]
        gaps.append(item)
    if not summaries or summaries[-1]["invalid"] or summaries[-1]["skipped"]:
        raise ValueError("Missing GPU summaries or invalid/skipped queries; inspect raw log")
    return dict(kind="Frozen native probe GPU batch and CPU synchronization correlation",
        pid=session["pid"], stamp=session["stamp"], executable_sha256=actual,
        measurement=str(measurement.resolve()), stderr_sha256=hashlib.sha256(raw).hexdigest(),
        qpc_start=begin, qpc_end=end, clock_frequency=scene["clock_frequency"],
        seconds=scene["seconds"], samples=scene["count"],
        presents_mean=sum(s["presents"] for s in scene["samples"])/len(scene["samples"]),
        presents_min=scene["min"], presents_median=scene["median"],
        gaps=gaps, long_sync_calls=syncs, cumulative_gpu_final=summaries[-1],
        limitations=["GPU summary is cumulative for this process, including boot and test setup.",
                     "Only CPU synchronization calls at least 10ms and GPU batches at least 10ms or associated with a long frame are individually logged.",
                     "A current batch's small GPU interval does not by itself exclude a different batch or another process from causing a queue wait.",
                     "Hidden-window Present completion is not foreground gameplay or scan-out proof; samplers and diagnostics can affect timing."])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--measurement", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    result = analyze(a.measurement)
    with a.out.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
        file.write("\n")
    print(json.dumps({k: result[k] for k in ("presents_mean", "presents_min", "cumulative_gpu_final")} | {"gaps":len(result["gaps"]),"long_sync_calls":len(result["long_sync_calls"])}))


if __name__ == "__main__":
    main()
