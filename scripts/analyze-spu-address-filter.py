"""Verify frozen native address-filter cohorts and retain honest timing scope."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import statistics

_spec = importlib.util.spec_from_file_location('gpu_analysis', Path(__file__).with_name('analyze-probe-gpu-timing.py'))
_gpu = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_gpu)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def analyze(path):
    wrapper = read(path)
    scene = read(wrapper['measurement']['path'])
    session = scene['session']
    if session['stamp'] != wrapper['session']['stamp'] or session['kind'] != 'hidden-native-probe' or session['visible']:
        raise ValueError('Wrapper/scene mismatch or not an isolated hidden probe')
    if sha(session['executable']) != session['executable_sha256'] or sha(Path(session['executable']).with_suffix('.pdb')) != session['pdb_sha256']:
        raise ValueError('Frozen executable/PDB identity differs')
    if wrapper['guest_memory_writes'] or any(s['speed'] != 1 for s in scene['samples']):
        raise ValueError('Guest writes or non-1x gameplay')
    mode = session['flags'].get('SPU_LOOKUP_ADDRESS_FILTER')
    if mode not in ('0', '1', 'shadow'):
        raise ValueError('Address-filter mode was not recorded explicitly')
    for flag in ('SPU_INTERP_STATS', 'SPU_INTERP_STATS_IMAGE', 'SPU_INTERP_CAPTURE', 'PS3_SAMPLE'):
        if session['flags'].get(flag) is not None:
            raise ValueError('Separate interpreter diagnostic leaked into a gameplay trial')
    raw = Path(session['stderr']).read_bytes()
    text = raw.decode('utf-8', 'replace')
    counters = [(int(a), int(b)) for a, b in re.findall(r'\[spu-address-filter\] checked=(\d+) mismatches=(\d+)', text)]
    if '[spu-address-filter] mismatch lsa=' in text or any(b for _, b in counters):
        raise ValueError('Native full-resolver disagreement')
    checked_lower_bound = max((a for a, _ in counters), default=0)
    if mode == 'shadow' and checked_lower_bound < 1048576:
        raise ValueError('Insufficient native shadow comparisons')
    unchanged = None
    if 'profile_before_sha256' in wrapper:
        unchanged = wrapper['profile_before_sha256'] == wrapper['profile_after_sha256']
        if not unchanged:
            raise ValueError('Private performance profile changed')
    cpu = scene.get('cpu_threads', [])
    cores = sum(t['cpu_ms'] for t in cpu) / scene['cpu_window_seconds'] / 1000 if cpu else None
    gpu = _gpu.analyze(path) if session['flags'].get('D3D12_GPU_TIMESTAMPS') == '1' else None
    return dict(profile=session['profile'], mode=mode, max_fps=session['max_fps'],
                stamp=session['stamp'], executable_sha256=session['executable_sha256'], pdb_sha256=session['pdb_sha256'],
                report=str(path), report_sha256=sha(path), stderr_sha256=hashlib.sha256(raw).hexdigest(),
                measurement=wrapper['measurement']['path'], measurement_sha256=sha(wrapper['measurement']['path']),
                native_outcome=wrapper['outcome'], private_profile_unchanged=unchanged,
                mean_fps=statistics.mean(s['presents'] for s in scene['samples']), min_bucket_fps=scene['min'],
                seconds=scene['seconds'], frame_gaps_over_50ms=len(scene['frame_gap_samples']),
                frame_gaps=gpu['gaps'] if gpu else scene['frame_gap_samples'],
                cpu_average_cores=cores, top_cpu_threads=cpu[:4],
                checked_lookup_lower_bound=checked_lower_bound, shadow_mismatches=0 if mode == 'shadow' else None,
                gpu_cumulative=gpu['cumulative_gpu_final'] if gpu else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('reports', type=Path, nargs='+')
    args = parser.parse_args()
    rows = [analyze(p) for p in args.reports]
    if len({r['executable_sha256'] for r in rows}) != 1:
        raise ValueError('Use the same frozen executable for the cohort')
    groups = {}
    for mode in ('0', '1'):
        trials = [r for r in rows if r['mode'] == mode and r['max_fps'] == 60]
        if trials:
            groups[mode] = dict(profiles=[r['profile'] for r in trials],
                mean_fps=statistics.mean(r['mean_fps'] for r in trials),
                cpu_average_cores=statistics.mean(r['cpu_average_cores'] for r in trials) if all(r['cpu_average_cores'] is not None for r in trials) else None,
                gaps_over_50ms=sum(r['frame_gaps_over_50ms'] for r in trials))
    result = dict(kind='Guarded address-presence rejection native cohort; provisional', trials=rows,
        checked_lookup_lower_bound=sum(r['checked_lookup_lower_bound'] for r in rows if r['mode'] == 'shadow'),
        headroom_groups=groups, limitations=[
            'Shadow counters are per thread without thread IDs; the maximum logged count is a conservative per-process lower bound, including boot/setup.',
            'Shadow-mode FPS includes full-resolver comparison and logging overhead; it is correctness evidence only.',
            'FPS is based on one-second DISPLAY buckets. CPU timelines are wall-window CPU queries and do not suspend game threads.',
            'Hidden-window selected-stage observations do not establish foreground pixels, host-controller behavior or full-game stable frame pacing.',
            'TR wrappers do not store before/after profile hashes; source checkpoint integrity is checked separately.'])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(out=str(args.out), trials=len(rows), checked_lookup_lower_bound=result['checked_lookup_lower_bound'], headroom_groups=groups)))


if __name__ == '__main__':
    main()
