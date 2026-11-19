"""Execute actual C observer and exercise independent provenance counterexamples."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location('lineage', Path(__file__).with_name('analyze-frame-lineage.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def run(exe, directory, name, nonce, existing=False, cap=False, unset=False):
    trace = directory / (name + '.jsonl')
    if existing:
        trace.write_bytes(b'preserved sentinel\n')
    env = os.environ.copy()
    for key in ('RSX_FRAME_LINEAGE_PATH', 'RSX_FRAME_LINEAGE_RUN_ID'):
        env.pop(key, None)
    if not unset:
        env.update(RSX_FRAME_LINEAGE_PATH=str(trace), RSX_FRAME_LINEAGE_RUN_ID=nonce)
    with (directory / (name+'.stdout.log')).open('wb') as out, (directory / (name+'.stderr.log')).open('wb') as err:
        p = subprocess.Popen([str(exe), *(['--cap'] if cap else [])], env=env, stdout=out, stderr=err)
        pid = p.pid
        assert p.wait(timeout=60) == 0
    return trace, pid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--executable', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    folder = args.output.resolve()
    folder.mkdir(exist_ok=False)
    nonce = '0123456789abcdef0123456789abcdef'
    disabled, _ = run(args.executable, folder, 'disabled', '', unset=True)
    assert not disabled.exists()
    invalid, _ = run(args.executable, folder, 'invalid-run', 'not-a-valid-nonce')
    assert not invalid.exists()
    existing, _ = run(args.executable, folder, 'existing', nonce, existing=True)
    assert existing.read_bytes() == b'preserved sentinel\n'
    active, pid = run(args.executable, folder, 'active', nonce)
    report = module.analyze(active, nonce, pid)
    assert report['threads'] == 3
    assert report['selected_successful_presents'] == 259
    assert report['selected_successful_batch_ids'] == 257
    assert report['selected_extra_successful_presents_per_batch'] == 1
    assert report['selected_empty_batch_successful_presents'] == 2
    assert report['selected_successful_presents_without_guest_call'] == 1
    assert report['selected_present_results'] == {'0x00000000': 259, '0x887a0005': 1}
    assert report['selected_title_getter_callers'] == {'0x40c10': 1}
    assert report['selected_title_wait_objects'] == {'0x18000': 1}
    assert report['selected_title_clock_contexts'] == [dict(guest_tid=7,lr='0x12ecc',sp='0x18000',vm_size=0,flags=15)]
    assert report['selected_present_intervals'] == dict(same_thread_prior_success_observed=256,
        no_prior_success_observed=3, with_nonempty_batch_entry=255, without_nonempty_batch_entry=1)
    assert report['whole_trace'] == dict(completed_calls=259, completed_batches=259,
        calls_without_batch=2, calls_with_multiple_batches=1, batches_without_present=2,
        unconsumed_take_events=0, guest_calls_without_take=1, open_calls=0, open_batches=0)
    assert not any(report[k] for k in ('goal_complete', 'performance_validated', 'unique_game_frames_proven'))
    (folder/'active-analysis.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    raw = active.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    rejected = []

    def reject(name, data=None, wanted_nonce=nonce, wanted_pid=pid, measurement=None, native_report=None):
        target = folder / (name+'.jsonl')
        target.write_bytes(data if data is not None else raw)
        try:
            module.analyze(target, wanted_nonce, wanted_pid, measurement, native_report)
        except (ValueError, KeyError) as exc:
            rejected.append(dict(name=name, reason=str(exc)))
        else:
            raise AssertionError('Accepted invalid evidence: '+name)

    reject('wrong-run', wanted_nonce='0'*32)
    reject('wrong-pid', wanted_pid=pid+1)
    reject('partial-tail', raw[:-1])
    reject('trace-limit', raw+b'{"trace_limit":true}\n')
    for name, change in (
        ('bad-sequence', lambda r: r[2].update(seq=1)),
        ('bad-call', lambda r: next(e for e in r[1:] if e['kind']==1).update(call=0)),
        ('bad-frequency', lambda r: r[0].update(qpc_frequency=0)),
        ('bad-present', lambda r: next(e for e in r[1:] if e['kind']==5).update(d=2**64-1)),
    ):
        copy = json.loads(json.dumps(rows))
        change(copy)
        reject(name, b''.join(json.dumps(r).encode()+b'\n' for r in copy))
    measurement = folder / 'incomplete-window.json'
    measurement.write_text(json.dumps(dict(session=dict(pid=pid), clock_frequency=report['qpc_frequency'],
        scene_verified=True, clock_start_ticks=rows[1]['qpc'], seconds=10000, cpu_window_seconds=10000, samples=[dict(elapsed=10000)])))
    reject('incomplete-window', measurement=measurement)
    # A separately verified native report must identify this exact measurement.
    start = rows[1]['qpc']
    duration = (max(e['qpc'] for e in rows[1:])-start-1)/report['qpc_frequency']
    valid_measurement = folder / 'verified-window.json'
    m = dict(session=dict(pid=pid, stamp='synthetic-fixture', executable_sha256=report['trace_sha256'], pdb_sha256='fixture-only'),
             clock_frequency=report['qpc_frequency'], clock_start_ticks=start, seconds=duration*.999, cpu_window_seconds=duration,
             samples=[dict(elapsed=duration*.99)], scene_verified=False, count=1, median=0,
             begin=dict(path='synthetic-begin'), end=dict(path='synthetic-end'))
    valid_measurement.write_text(json.dumps(m))
    n = dict(kind='native HC fixed-layout paired pause and motion measurement',
             outcome=module.NATIVE_OUTCOMES['native HC fixed-layout paired pause and motion measurement'],
             session=m['session'], guest_memory_writes=False,
             measurement=dict(path=str(valid_measurement), count=1, median=0, begin='synthetic-begin', end='synthetic-end'))
    valid_native = folder / 'synthetic-native-report.json'
    valid_native.write_text(json.dumps(n))
    module.analyze(active, nonce, pid, valid_measurement, valid_native)
    reject('missing-native', measurement=valid_measurement)
    for name, change in (
        ('native-pid', lambda r: r['session'].update(pid=pid+1)),
        ('native-stamp', lambda r: r['session'].update(stamp='wrong')),
        ('native-exe', lambda r: r['session'].update(executable_sha256='wrong')),
        ('native-pdb', lambda r: r['session'].update(pdb_sha256='wrong')),
        ('native-kind', lambda r: r.update(kind='unknown')),
        ('native-outcome', lambda r: r.update(outcome='failed')),
        ('native-write', lambda r: r.update(guest_memory_writes=True)),
        ('native-measurement', lambda r: r['measurement'].update(path='other-window.json')),
        ('native-count', lambda r: r['measurement'].update(count=2)),
        ('native-median', lambda r: r['measurement'].update(median=1)),
        ('native-begin', lambda r: r['measurement'].update(begin='wrong')),
        ('native-end', lambda r: r['measurement'].update(end='wrong')),
    ):
        copy = json.loads(json.dumps(n))
        change(copy)
        bad_native = folder / (name+'.json')
        bad_native.write_text(json.dumps(copy))
        reject(name, measurement=valid_measurement, native_report=bad_native)
    capped, _ = run(args.executable, folder, 'bounded', nonce, cap=True)
    assert capped.stat().st_size <= 67108864+128
    with capped.open('rb') as stream:
        stream.seek(-128, 2)
        assert stream.read().endswith(b'{"trace_limit":true}\n')
    result = dict(actual_observer_runs=5, fixture_expected_successes=259, rejected_evidence=rejected,
                  bounded_bytes=capped.stat().st_size, executable_sha256=hashlib.sha256(args.executable.read_bytes()).hexdigest(),
                  performance_validated=False, unique_game_frames_proven=False, goal_complete=False)
    (folder/'report.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(dict(actual_observer_runs=5, rejected=len(rejected), bounded_bytes=result['bounded_bytes'])))


if __name__ == '__main__':
    main()
