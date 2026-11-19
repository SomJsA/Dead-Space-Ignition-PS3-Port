"""Check frozen inline-address cohorts using the existing native/GPU oracle."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import statistics

spec = importlib.util.spec_from_file_location('address_analysis', Path(__file__).with_name('analyze-spu-address-filter.py'))
address = importlib.util.module_from_spec(spec)
spec.loader.exec_module(address)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def inline_records(text, inline_mode, filter_mode):
    activations = re.findall(r'\[spu-interp-address-inline\] enabled=1 mode=(\w+) hook=(\w+)', text)
    candidates = [int(n) for n in re.findall(r'\[spu-interp-address-inline\] shadow_candidates=(\d+)', text)]
    if inline_mode not in ('0', '1') or filter_mode not in ('1', 'shadow'):
        raise ValueError('Explicit inline off/on and original address filter on/shadow are required')
    if inline_mode == '0':
        if activations or candidates:
            raise ValueError('Inline diagnostics appeared in an explicitly disabled process')
    else:
        expected = 'shadow' if filter_mode == 'shadow' else 'reject'
        if activations != [(expected, 'absent')]:
            raise ValueError('Missing or conflicting actual native inline activation')
        if filter_mode == 'shadow' and max(candidates, default=0) < 1048576:
            raise ValueError('Insufficient inline shadow candidates')
        if filter_mode == '1' and candidates:
            raise ValueError('Shadow logging leaked into the throughput cohort')
    return max(candidates, default=0)


def analyze(path, frozen):
    base = address.analyze(path)
    wrapper = read(path)
    session = read(wrapper['measurement']['path'])['session']
    if session['executable_sha256'] != frozen['executable_sha256'] or session['pdb_sha256'] != frozen['pdb_sha256']:
        raise ValueError('Cohort is not the frozen inline-address executable/PDB')
    if session['build_options'].get('PS3RECOMP_SPU_INTERP_ADDRESS_INLINE', '').lower() not in ('1', 'on', 'true'):
        raise ValueError('Actual launch does not record the compiled experimental feature')
    if base['native_outcome'] not in (
        'Planned native layout, running rotation and paused states verified around measured window',
        'Native clock, active phase, unit counts and paused states verified around measured window',
        'Native course interval measured; stress input and requested samplers completed',
    ):
        raise ValueError('Native gameplay/stress wrapper did not finish successfully')
    inline_mode = session['flags'].get('SPU_INTERP_ADDRESS_INLINE')
    text = Path(session['stderr']).read_text(encoding='utf-8-sig', errors='replace')
    bound = inline_records(text, inline_mode, base['mode'])
    base.update(inline_mode=inline_mode, inline_shadow_candidate_lower_bound=bound)
    return base


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', type=Path, nargs='+')
    parser.add_argument('--frozen', type=Path, default=Path('artifacts/spu-inline-address-frozen-build-20261103.json'))
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit('Existing native analysis evidence is preserved')
    rows = [analyze(p, read(args.frozen)) for p in args.reports]
    groups = {}
    for mode in ('0', '1'):
        group = [r for r in rows if r['inline_mode'] == mode and r['mode'] == '1' and r['max_fps'] == 60]
        if group:
            groups[mode] = dict(profiles=[r['profile'] for r in group], mean_fps=statistics.mean(r['mean_fps'] for r in group),
                                gaps_over_50ms=sum(r['frame_gaps_over_50ms'] for r in group))
    result = dict(kind='Experimental inline SPU missing-address checks; native provisional', trials=rows,
        headroom_groups=groups, inline_shadow_candidate_lower_bound=sum(r['inline_shadow_candidate_lower_bound'] for r in rows),
        limitations=[
            'Shadow counters have no thread IDs; each process contributes its maximum logged per-thread count as a conservative lower bound, including setup.',
            'Shadow observations perform the original full resolver and logging. Their FPS is not throughput acceptance.',
            'The existing native oracle checks original stage/motion/pause evidence and frozen EXE/PDB identity; TR private-profile hashes are checked separately.',
            'One-second DISPLAY buckets and hidden selected-stage tests do not establish full-game foreground stability. Cap60 is isolated headroom testing; normal play remains 1x/cap30.',
        ])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(out=str(args.out), trials=len(rows), inline_shadow_candidate_lower_bound=result['inline_shadow_candidate_lower_bound'], headroom_groups=groups)))
