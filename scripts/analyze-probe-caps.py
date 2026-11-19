"""Validate cap60/cap120 pressure measurements of the frozen V5 user build."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import statistics
import struct

spec = importlib.util.spec_from_file_location('address_analysis', Path(__file__).with_name('analyze-spu-address-filter.py'))
address = importlib.util.module_from_spec(spec)
spec.loader.exec_module(address)
V5_SHA = '506961642dbb6e84de850d6d13a3f1a789a6d0cbba9a430d2d46b0c747d6b00c'
STAGES = {
    'hc': ('Hardware Crack / laser rotation', 'hack_1_5.crack', '648cb1e86029d96731f7cea461b4d05d5575cd205f3aaf51ba17e78be1df43b0'),
    'so': ('System Override / deployment pressure', 'hack_1_2.tur', '272fce0e2bb227d4f500edbb89bffbf563cc65c80ba5103ac65d0b9a134709ec'),
    'tr': ('Trace Route / steering and items', 'hack_1_4.hack', '86da5962107e892957bbebd69424d36b2373c1ca15d7cd74b03798eee5d3388f'),
}
SUCCESS = {
    'Planned native layout, running rotation and paused states verified around measured window',
    'Native clock, active phase, unit counts and paused states verified around measured window',
    'Native course interval measured; stress input and requested samplers completed',
}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def so_clock_ratio(wrapper):
    before = wrapper.get('profiling_resumed_b', wrapper.get('playing_b'))
    after = wrapper.get('playing_after')
    if not before or not after or 'world_time124' not in before:
        return None
    if before['clock_frequency'] != after['clock_frequency'] or before['world'] != after['world']:
        raise ValueError('Native SO clock identities differ')
    frequency = before['clock_frequency']
    wall_low = (after['world_clock_sample_started_ticks']-before['world_clock_sample_finished_ticks'])/frequency
    wall_high = (after['world_clock_sample_finished_ticks']-before['world_clock_sample_started_ticks'])/frequency
    native = after['world_time124']-before['world_time124']
    if wall_low <= 0 or wall_high < wall_low or native <= 0:
        raise ValueError('Invalid native SO clock interval')
    return dict(native_seconds=native, wall_seconds_low=wall_low, wall_seconds_high=wall_high,
                native_per_wall_low=native/wall_high, native_per_wall_high=native/wall_low,
                scope='Includes setup/observations around the measurement; non-atomic read timestamps bound each clock sample.')


def analyze(path):
    base = address.analyze(path)
    wrapper = read(path)
    scene = read(wrapper['measurement']['path'])
    session = scene['session']
    match = re.fullmatch(r'(hc|so|tr)-stress-(60|120)-[a-z]{1,3}-[0-9]{8}', session['profile'])
    if not match or session['max_fps'] != int(match[2]):
        raise ValueError('Explicit isolated high-cap profile required')
    label, stage, expected_profile = STAGES[match[1]]
    if base['executable_sha256'] != V5_SHA or session.get('observed_gameplay_asset') != stage:
        raise ValueError('Expected the V5 user binary and actual selected gameplay stage')
    # Earlier V5 captures predate this opt-in flag; their exact V5 binary has
    # no inline experiment. New cap cohorts explicitly record zero.
    if session['flags'].get('SPU_INTERP_ADDRESS_INLINE') not in (None, '0') or base['mode'] != '1':
        raise ValueError('Experimental inline mode or inconsistent baseline settings')
    if base['native_outcome'] not in SUCCESS:
        raise ValueError('Native stage/motion/pause/stress evidence did not complete')
    text = Path(session['stderr']).read_text(encoding='utf-8-sig', errors='replace')
    if re.findall(r'\[pacing\] display cap=(\d+) guest fps', text) != [str(session['max_fps'])]:
        raise ValueError('Actual native pacer did not confirm the requested cap')
    if session.get('renderer_environment_present', {}).get('D3D12_VSYNC') != '0':
        raise ValueError('Expected explicitly disabled vsync in the isolated cap comparison')
    profile = Path('artifacts/profiles')/session['profile']/'dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA/PROFILE.DAT'
    if address.sha(profile) != expected_profile:
        raise ValueError('Private performance save advanced or changed')
    stress = wrapper.get('stress_input', {})
    native_samples = stress.get('native_samples', [])
    mobile_peak = max((s['counts'][3] for s in native_samples if 'counts' in s), default=None)
    total_peak = max((s['total'] for s in native_samples if 'total' in s), default=None)
    dimensions = []
    for capture in (scene['begin'], scene['end']):
        with Path(capture['source']).open('rb') as stream:
            header = stream.read(54)
        if header[:2] != b'BM' or len(header) < 26:
            raise ValueError('Expected the original native backbuffer BMP')
        width, height = struct.unpack_from('<ii', header, 18)
        dimensions.append([width, abs(height)])
    if dimensions[0] != dimensions[1]:
        raise ValueError('Backbuffer resolution changed during the comparison')
    base.update(game=label, max_bucket_fps=max(s['presents'] for s in scene['samples']),
        backbuffer_dimensions=dimensions[0],
        display_sample_count=len(scene['samples']), mean_command_batches_per_second=statistics.mean(s['batches'] for s in scene['samples']),
        native_so_clock_ratio=so_clock_ratio(wrapper) if match[1] == 'so' else None,
        stress_inputs=len(stress.get('inputs', [])), max_native_mobile_category3=mobile_peak,
        max_native_total_entities=total_peak,
        private_profile_unchanged=True, profile_sha256=expected_profile)
    return base


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', type=Path, nargs='+')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit('Existing cap comparison evidence is preserved')
    rows = [analyze(path) for path in args.reports]
    result = dict(kind='User-requested three-game cap60/cap120 V5 comparison; selected stages only', trials=rows,
        executable_sha256=V5_SHA, guest_speed=1, normal_play_cap_unchanged=30,
        limitations=[
            'FPS statistics are one-second native DISPLAY buckets, not instantaneous minima or 1% lows.',
            'Command batches are not unique displayed gameplay frames; native motion/pause proof separately establishes the selected stage is running.',
            'SO native-clock ratios use separate non-atomic memory observations around the measurement. Other cases verify the 1x configuration and native motion/pause, not a measured universal simulation rate.',
            'GPU cumulative timings include boot/setup and are not a scoped per-frame cost.',
            'One hidden-window run per game/cap is an observation of these stress cases, not proof of full-game foreground stability or unlocked frame-rate support.',
        ])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(out=str(args.out), trials=len(rows), rows=[dict(game=r['game'], cap=r['max_fps'],
        mean=r['mean_fps'], min_bucket=r['min_bucket_fps'], gaps_over_50ms=r['frame_gaps_over_50ms']) for r in rows])))
