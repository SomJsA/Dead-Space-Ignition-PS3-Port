"""Record native prepared-vertex comparisons without treating microbenchmarks as FPS proof."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import statistics

_spec = importlib.util.spec_from_file_location("probe_gpu_timing", Path(__file__).with_name("analyze-probe-gpu-timing.py"))
_gpu_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_gpu_module)
analyze_gpu = _gpu_module.analyze


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def summarize(path):
    wrapper = read_json(path)
    measurement = Path(wrapper["measurement"]["path"])
    scene = read_json(measurement)
    session = scene["session"]
    if session["stamp"] != wrapper["session"]["stamp"]:
        raise ValueError(f"Different wrapper/measurement sessions: {path}")
    if sha(session["executable"]) != session["executable_sha256"]:
        raise ValueError(f"Executable identity changed: {path}")
    if sha(Path(session["executable"]).with_suffix(".pdb")) != session["pdb_sha256"]:
        raise ValueError(f"PDB identity changed: {path}")
    if any(s["speed"] != 1 for s in scene["samples"]):
        raise ValueError(f"Gameplay speed is not 1x: {path}")
    profile_unchanged = (wrapper["profile_before_sha256"] == wrapper["profile_after_sha256"]) if "profile_before_sha256" in wrapper else None
    if profile_unchanged is False:
        raise ValueError(f"Private performance profile changed: {path}")
    if wrapper["guest_memory_writes"] != 0 or session["visible"]:
        raise ValueError(f"Not a read-only hidden probe: {path}")
    raw = Path(session["stderr"]).read_text(encoding="utf-8", errors="replace")
    counts = re.findall(r"\[VTX-PLAN\] draws=(\d+) vertices=(\d+) checked=(\d+) mismatches=(\d+) fallback_draws=(\d+)", raw)
    checking = session["flags"].get("D3D12_VERTEX_PLAN_CHECK") == "1"
    enabled = session["flags"].get("D3D12_VERTEX_PLAN") == "1"
    final = dict(zip(("draws", "vertices", "checked", "mismatches", "fallback_draws"), map(int, counts[-1]))) if counts else None
    if enabled and not final:
        raise ValueError(f"Missing native prepared-path counters: {path}")
    if final and (final["mismatches"] or "[VTX-PLAN-DIFF]" in raw):
        raise ValueError(f"Vertex differences found: {path}")
    if checking and (not final["checked"] or final["checked"] != final["vertices"]):
        raise ValueError(f"Incomplete vertex oracle: {path}")
    fps = statistics.mean(s["presents"] for s in scene["samples"])
    cpu_ms = sum(t["cpu_ms"] for t in scene["cpu_threads"])
    cores = cpu_ms / scene["cpu_window_seconds"] / 1000
    render_ids = {int(tid) for tid, window_tid in re.findall(r"\[FRAME_GAP\][^\n]* tid=(\d+) window_tid=(\d+)", raw) if tid == window_tid}
    render = next((t for t in scene["cpu_threads"] if len(render_ids) == 1 and t["tid"] in render_ids), None)
    render_cores = render["cpu_ms"] / scene["cpu_window_seconds"] / 1000 if render else None
    gpu = analyze_gpu(Path(path))
    return dict(profile=session["profile"], wrapper=str(path), wrapper_sha256=sha(path),
                measurement=str(measurement), measurement_sha256=sha(measurement),
                stamp=session["stamp"], executable_sha256=session["executable_sha256"],
                pdb_sha256=session["pdb_sha256"], prepared=enabled, checking=checking,
                max_fps=session["max_fps"], mean_fps=fps, min_bucket_fps=scene["min"],
                buckets=scene["count"], seconds=scene["seconds"],
                frame_gaps_over_50ms=len(scene["frame_gap_samples"]),
                gaps=gpu["gaps"], cumulative_gpu=gpu["cumulative_gpu_final"],
                cpu_average_cores=cores, cpu_core_ms_per_present_estimate=cores * 1000 / fps,
                render_thread_id=render["tid"] if render else None,
                render_average_cores=render_cores,
                render_cpu_ms_per_present_estimate=render_cores * 1000 / fps if render else None,
                top_cpu_threads=scene["cpu_threads"][:4],
                native_outcome=wrapper["outcome"],
                cumulative_vertex_counts=final, private_profile_unchanged=profile_unchanged,
                gpu_log_sha256=gpu["stderr_sha256"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("reports", nargs="+", type=Path)
    args = parser.parse_args()
    reports = [summarize(p) for p in args.reports]
    identities = {r["executable_sha256"] for r in reports}
    if len(identities) != 1:
        raise ValueError("A cohort must use one frozen executable")
    headroom = [r for r in reports if r["max_fps"] == 60 and not r["checking"]]
    grouped = {}
    for enabled in (False, True):
        rows = [r for r in headroom if r["prepared"] == enabled]
        if rows:
            grouped["on" if enabled else "off"] = dict(
                profiles=[r["profile"] for r in rows],
                mean_fps=statistics.mean(r["mean_fps"] for r in rows),
                cpu_average_cores=statistics.mean(r["cpu_average_cores"] for r in rows),
                cpu_core_ms_per_present_estimate=statistics.mean(r["cpu_core_ms_per_present_estimate"] for r in rows),
                render_cpu_ms_per_present_estimate=statistics.mean(r["render_cpu_ms_per_present_estimate"] for r in rows) if all(r["render_cpu_ms_per_present_estimate"] is not None for r in rows) else None,
                gaps_over_50ms=sum(r["frame_gaps_over_50ms"] for r in rows))
    result = dict(kind="Prepared scalar vertex fetch native cohort; experimental, not promoted",
        date="2026-11-03", sdk_commit="f09dcb6", trials=reports, headroom_groups=grouped,
        checked_vertices=sum((r["cumulative_vertex_counts"] or {}).get("checked", 0) for r in reports),
        limitations=[
            "Counts are cumulative through each process, including boot/setup, not only the measurement window.",
            "FPS values are one-second DISPLAY buckets, not per-frame percentiles.",
            "The CPU-per-present value divides separate wall-window CPU and DISPLAY-bucket measurements and is an estimate.",
            "Render-thread identity is accepted only from a unique native FRAME_GAP tid equal to window_tid, otherwise it is unknown.",
            "Only hidden native windows and selected stages were exercised. No foreground pixel or whole-game acceptance is claimed.",
            "The TR wrapper does not record before/after profile hashes; private_profile_unchanged remains unknown for that game.",
            "The four cap60 trials are insufficient to establish a stable FPS gain. The prepared path remains default off."])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(args.out), "trials": len(reports), "checked_vertices": result["checked_vertices"], "headroom_groups": grouped}))


if __name__ == "__main__":
    main()
