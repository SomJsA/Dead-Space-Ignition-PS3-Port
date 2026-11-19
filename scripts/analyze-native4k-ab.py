"""Analyze complete native Present intervals from matched 1 ms gap telemetry.

1% low = 1000 / mean(slowest ceil(N/100) frame intervals in ms).
The moving one-second minimum counts completed Presents, not scan-out frames.
"""
from __future__ import annotations
import argparse
import bisect
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def fields(line):
    return {k: float(v) for k, v in re.findall(r"\b([a-z_]+)=([0-9.]+)", line)}


def log_lines(path):
    with Path(path).open(encoding='utf-8', errors='replace') as stream:
        yield from stream


def describe(values):
    s = sorted(values)
    if not s:
        return {"count": 0}
    def percentile(p):
        x = (len(s)-1)*p
        low = math.floor(x)
        return s[low] + (s[min(low+1, len(s)-1)]-s[low])*(x-low)
    return dict(count=len(s), mean=statistics.mean(s), p50=percentile(.5),
                p90=percentile(.9), p95=percentile(.95), p99=percentile(.99),
                p999=percentile(.999), maximum=s[-1])


def summarize_host_load(scene, begin, end, present_count):
    metadata=scene.get('host_load')
    if not metadata:
        return dict(status='not-recorded',limitations='Before/after system CPU snapshots cannot establish comparable in-window background load.')
    frequency=scene['clock_frequency']
    samples=metadata['samples']
    intervals=[]
    totals=dict(system=0.0,idle=0.0,process=0.0,cycles=0.0,seconds=0.0)
    invalid=0
    for first,last in zip(samples,samples[1:]):
        a,b=first['qpc_ticks']/frequency,last['qpc_ticks']/frequency
        seconds=min(b,end)-max(a,begin)
        if seconds<=0:
            continue
        if b<=a or not all(s.get('system_valid') and s.get('process_valid') and s.get('cycles_valid') for s in (first,last)):
            invalid+=1
            continue
        system=(last['system_kernel_100ns']+last['system_user_100ns']-first['system_kernel_100ns']-first['system_user_100ns'])
        idle=last['system_idle_100ns']-first['system_idle_100ns']
        process=(last['process_kernel_100ns']+last['process_user_100ns']-first['process_kernel_100ns']-first['process_user_100ns'])
        cycles=last['process_cycles']-first['process_cycles']
        if system<=0 or min(idle,process,cycles)<0:
            invalid+=1
            continue
        fraction=seconds/(b-a)
        for key,value in [('system',system),('idle',idle),('process',process),('cycles',cycles)]:
            totals[key]+=value*fraction
        totals['seconds']+=seconds
        intervals.append(dict(qpc_begin=max(a,begin),qpc_end=min(b,end),seconds=seconds,
            system_cpu_percent=100*(system-idle)/system,
            game_cpu_percent=100*process/system,
            estimated_background_cpu_percent=100*(system-idle-process)/system,
            game_average_cpu_cores=process/1e7/(b-a)))
    if not intervals:
        return dict(status='unavailable',invalid_intervals=invalid)
    total=totals['system']
    background=describe([r['estimated_background_cpu_percent'] for r in intervals])
    background['mean']=100*(total-totals['idle']-totals['process'])/total
    background['standard_deviation']=statistics.pstdev([r['estimated_background_cpu_percent'] for r in intervals])
    groups=metadata['processor_groups']
    return dict(status='recorded' if not invalid and groups==1 else 'partial-or-group-limited',
        logical_processors=metadata['logical_processors'],processor_groups=groups,
        covered_seconds=totals['seconds'],invalid_intervals=invalid,
        system_cpu_percent=describe([r['system_cpu_percent'] for r in intervals]),
        game_cpu_percent=describe([r['game_cpu_percent'] for r in intervals]),
        estimated_background_cpu_percent=background,
        game_cpu_seconds=totals['process']/1e7,
        game_cpu_ms_per_present=totals['process']/1e4/present_count,
        game_raw_cycles_per_present=totals['cycles']/present_count,
        sampling_query_wall_ms=describe([s['query_wall_ms'] for s in samples]),
        intervals=intervals,limitations=metadata['limitations'])


def analyze(result):
    scene = read(ROOT/result["measurement"])
    wrapper = read(ROOT/result["wrapper"])
    session = scene["session"]
    expected = {"D3D12_IGNITION_SCALE": "3", "SPU_FLOAT_RZ": "1",
                "SPU_MFC_LOOKUP_CACHE": "1", "DSIGN_GEOMETRY_EXTRA": "1",
                "D3D12_FRAME_GAP_MS": "1", "D3D12_GPU_TIMESTAMPS": "1"}
    assert all(session["flags"].get(k) == v for k, v in expected.items()), "Incorrect flags"
    assert session["max_fps"] == 60 and scene["seconds"] == 20
    assert all(s["speed"] == 1 for s in scene["samples"])
    assert hashlib.sha256(Path(session["executable"]).read_bytes()).hexdigest() == session["executable_sha256"]
    assert "verified" in wrapper["outcome"].lower() or "Native course interval measured" in wrapper["outcome"]
    assert wrapper["stress_input"], "No real gameplay input record"
    start = scene["clock_start_ticks"]/scene["clock_frequency"]
    assert scene['cpu_window_seconds'] >= scene['seconds'], 'Short recording'
    end = start+scene["seconds"]
    frames, gpu, presents, syncs, present_stamps, boundary_long = [], [], [], [], [], []
    gpu_by_batch = {}
    resolution = None
    last_gpu_summary = None
    for line in log_lines(session["stderr"]):
        if line.startswith("[NATIVE-RES]"):
            resolution = line.strip()
        elif line.startswith("[FRAME_GAP]"):
            f = fields(line)
            if f.get('gpu_valid') == 1 and 'gpu_batch' in f and 'gpu_ms' in f:
                gpu_by_batch[int(f['gpu_batch'])] = f['gpu_ms']
            if start <= f["qpc_seconds"] <= end:
                present_stamps.append(f["qpc_seconds"])
            interval_start = f['qpc_seconds']-f['gap_ms']/1000
            if (f['gap_ms'] >= 50 and f['qpc_seconds'] > start and interval_start < end
                    and not (interval_start >= start and f['qpc_seconds'] <= end)):
                boundary_long.append(f)
            if f["qpc_seconds"]-f["gap_ms"]/1000 >= start and f["qpc_seconds"] <= end:
                assert f["speed"] == 1
                frames.append(f)
        elif line.startswith("[GPU_BATCH]"):
            f = fields(line)
            gpu_by_batch[int(f['batch'])] = f['gpu_ms']
            if start <= f["submit_qpc"] <= end:
                gpu.append(f["gpu_ms"])
        elif line.startswith("[PRESENT_DIAG]"):
            f = fields(line)
            f['hresult_hex'] = re.search(r'\bhr=([0-9A-Fa-f]+)', line).group(1)
            if start <= f.get("qpc_end", -1) <= end:
                presents.append(f)
        elif line.startswith("[GPU_SYNC]"):
            f = fields(line)
            if start <= f["qpc_seconds"] <= end:
                syncs.append(f)
        elif line.startswith("[GPU_TIMING] collected="):
            last_gpu_summary = fields(line)
    # Window/mode fields were added after the original checker; accept the
    # stable renderer identity without depending on those optional suffixes.
    assert resolution and re.search(
        r"\bguest=1280x720\s+output=3840x2160\s+scale=3\b.*\bgeometry_rasterization=1\b",
        resolution,
    )
    assert last_gpu_summary and last_gpu_summary["invalid"] == 0 and last_gpu_summary["skipped"] == 0
    assert frames, "No per-frame samples"
    stamps = [f["qpc_seconds"] for f in frames]
    intervals = [f["gap_ms"] for f in frames]
    # Every interval is logged with cap60 and 1 ms threshold. Detect lost records.
    for previous, current in zip(frames, frames[1:]):
        assert abs((current["qpc_seconds"]-previous["qpc_seconds"])*1000-current["gap_ms"]) < .005, "Missing frame record"
    assert end-stamps[-1] < .25 and stamps[0]-start < .25, "Incomplete window coverage"
    count = max(1, math.ceil(len(intervals)*.01))
    starts = [start] + [s for s in present_stamps if s <= end-1]
    worst = min(bisect.bisect_right(present_stamps, s+1)-bisect.bisect_right(present_stamps, s) for s in starts)
    sources = []
    for key in ("begin", "end"):
        with Image.open(scene[key]["source"]) as im:
            assert im.size == (3840, 2160), "Backbuffer resolution differs"
        sources.append(scene[key]["path"])
    long = [f for f in frames if f["gap_ms"] >= 50]
    # Gap telemetry may expose a short preceding GPU batch which was not
    # individually logged by GPU_BATCH. Keep it separate from submitted-batch
    # samples and do not attribute it to the current Present's batch.
    preceding_gpu = {int(f['gpu_batch']): f['gpu_ms'] for f in frames
        if f.get('gpu_valid') == 1 and 'gpu_batch' in f and 'gpu_ms' in f}
    complete_frame_gpu = []
    missing_frame_gpu = 0
    for previous, current in zip(frames, frames[1:]):
        if 'batch' not in previous or 'batch' not in current:
            continue
        first, last = int(previous['batch'])+1, int(current['batch'])
        if last < first or last-first > 128:
            missing_frame_gpu += 1
            continue
        if all(batch in gpu_by_batch for batch in range(first,last+1)):
            complete_frame_gpu.append(sum(gpu_by_batch[batch] for batch in range(first,last+1)))
        else:
            missing_frame_gpu += 1
    metadata = {k: v for k, v in result.items() if k != "long_frames_50ms"}
    return dict(**metadata, executable_sha256=session["executable_sha256"],
        resolution=resolution, actual_window_seconds=end-start,
        collected_window_seconds=scene['cpu_window_seconds'],
        interval_coverage_seconds=sum(intervals)/1000,
        mean_fps=len(present_stamps)/(end-start),
        present_count_in_window=len(present_stamps),
        complete_interval_mean_fps=1000/statistics.mean(intervals),
        one_percent_low_fps=1000/statistics.mean(sorted(intervals, reverse=True)[:count]),
        p99_equivalent_fps=1000/describe(intervals)["p99"],
        worst_rolling_one_second_fps=worst,
        frame_ms=describe(intervals), long_frames_50ms=len(long),
        boundary_crossing_long_frames_50ms=len(boundary_long),
        boundary_crossing_long_frame_details=boundary_long,
        window_head_without_completed_present_ms=(present_stamps[0]-start)*1000,
        window_tail_without_completed_present_ms=(end-present_stamps[-1])*1000,
        long_frame_details=long,
        frame_distribution_counts={label: sum(low <= v < high for v in intervals)
            for label, low, high in [("under_16.67ms", 0, 16.67), ("16.67_to_20ms",16.67,20),
                ("20_to_25ms",20,25),("25_to_33.33ms",25,33.33),("33.33_to_50ms",33.33,50),
                ("50_to_100ms",50,100),("100ms_plus",100,math.inf)]},
        per_frame_present_api_ms=describe([f["present_ms"] for f in frames]),
        sampled_present_api_ms=describe([f['duration_ms'] for f in presents]),
        sampled_dxgi_statistics_query_ms=describe([f['query_ms'] for f in presents]),
        sampled_present_hresult_counts={hr:sum(f['hresult_hex'] == hr for f in presents)
            for hr in sorted({f['hresult_hex'] for f in presents})},
        per_frame_prior_fence_ms=describe([f["prior_fence_ms"] for f in frames]),
        per_frame_gpu_sync_wall_ms=describe([f.get('sync_ms',0) for f in frames]),
        per_frame_gpu_wait_wall_ms=describe([f.get('wait_ms',0) for f in frames]),
        per_frame_gpu_signal_wall_ms=describe([f.get('signal_ms',0) for f in frames]),
        per_frame_gpu_event_wall_ms=describe([f.get('event_ms',0) for f in frames]),
        gpu_batch_ms=describe(gpu), gpu_final_cumulative=last_gpu_summary,
        observed_preceding_gpu_batch_ms=describe(list(preceding_gpu.values())),
        complete_observed_gpu_sum_per_present_ms=describe(complete_frame_gpu),
        presents_without_complete_gpu_batch_coverage=missing_frame_gpu,
        cpu_sync_calls_at_least_10ms=syncs,
        gameplay_verification=wrapper["outcome"], captures=sources,
        host_load=summarize_host_load(scene,start,end,len(present_stamps)),
        game_process_average_cpu_cores=sum(t["average_cores"] for t in scene["cpu_threads"]),
        top_cpu_threads=scene["cpu_threads"][:4])


def compare_pair(first, second):
    by_label={r['label']:r for r in (first,second)}
    assert set(by_label)=={'reference','candidate'}
    reference,candidate=by_label['reference'],by_label['candidate']
    a,b=reference.get('host_load',{}),candidate.get('host_load',{})
    load=dict(status='not-recorded-or-incomplete')
    if all(h.get('status')=='recorded' and h.get('covered_seconds',0)>=19.8 for h in (a,b)):
        ar,br=a['estimated_background_cpu_percent'],b['estimated_background_cpu_percent']
        mean_delta=br['mean']-ar['mean']
        p90_delta=br['p90']-ar['p90']
        mismatch=abs(mean_delta)>2 or abs(p90_delta)>5
        load=dict(status='large-aggregate-cpu-mismatch' if mismatch else 'no-large-aggregate-cpu-mismatch-detected',
            background_mean_difference_percentage_points=mean_delta,
            background_p90_difference_percentage_points=p90_delta,
            rule='Flag |background mean difference| >2 percentage points OR |background p90 difference| >5; keep every trial regardless',
            limitation='Similar aggregate counters do not prove equal core contention, boost, cache/memory pressure or GPU interference; this flag does not establish causation.')
    return dict(reference=reference['profile'],candidate=candidate['profile'],
        order=[first['label'],second['label']],
        mean_fps_change_percent=(candidate['mean_fps']/reference['mean_fps']-1)*100,
        one_percent_low_change_percent=(candidate['one_percent_low_fps']/reference['one_percent_low_fps']-1)*100,
        long_frame_change=candidate['long_frames_50ms']-reference['long_frames_50ms'],
        host_load_check=load)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    games = {}
    for path in args.reports:
        cohort = read(path)
        assert cohort["complete"]
        rows = [analyze(r) for r in cohort["results"]]
        assert [r["label"] for r in rows] in (["reference", "candidate", "reference", "candidate"],
            ["candidate", "reference", "candidate", "reference"])
        game=games.setdefault(cohort['case'],dict(rounds=[],adjacent_pairs=[],cohorts=[]))
        game['rounds'].extend(rows)
        game['adjacent_pairs'].extend(compare_pair(rows[i],rows[i+1]) for i in (0,2))
        game['cohorts'].append(str(path))
    output=dict(kind="Provisional native 4K, 1x, cap60 real gameplay A/B", games=games,
        mean_fps_definition='Completed Present timestamps inside exactly 20.000 QPC seconds divided by 20; reader polling overshoot excluded',
        one_percent_low_definition="1000 / arithmetic mean of slowest ceil(N*0.01) complete Present intervals in ms",
        long_frame_definition="Present interval >=50ms, fully inside the measured window",
        limitations=["Hidden native gameplay and successful Present intervals do not establish visible scan-out performance or final acceptance.",
                     "Identical 1ms frame-gap, GPU timestamps and Present diagnostics run on both binaries; telemetry overhead is included.",
                     "GPU batches describe command execution intervals, including preemption; Present API and fence time are separate.",
                     "Short GPU batches do not exclude queue contention or driver/wakeup waits; cumulative per-frame synchronization wall time is reported separately.",
                     "GPU_BATCH logs cover only individually reported submissions. Distinct preceding batches observed in FRAME_GAP are summarized separately and can include otherwise unlogged timing outliers.",
                     "Per-Present GPU sums use every batch ID since the previous Present and require a timestamp for each. Missing coverage is explicit; sums of GPU execution durations exclude queue idle/wakeup and are not a CPU/GPU wall-time decomposition.",
                     "Two adjacent pairs per game are provisional under the current machine load. No cross-game mean is reported."])
    args.out.write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    for game, evidence in games.items():
        for r in evidence["rounds"]:
            print(f'{game} {r["label"]}: {r["mean_fps"]:.3f} FPS; 1%={r["one_percent_low_fps"]:.3f}; worst1s={r["worst_rolling_one_second_fps"]}; p99={r["frame_ms"]["p99"]:.3f}ms; long50={r["long_frames_50ms"]}; GPU={r["gpu_batch_ms"].get("mean",0):.3f}ms')


if __name__ == "__main__":
    main()
