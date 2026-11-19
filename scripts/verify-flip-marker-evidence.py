"""Replay exact FIFO identities and verify frozen code, raw reads and wall spans."""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import statistics
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT/'artifacts'
BASE = ART/'performance-research'


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError('Existing marker proof is preserved')
    hashes, hosts = {}, {}

    def verify(path, expected=None):
        actual = sha(path)
        if expected is not None and actual != expected:
            raise ValueError('Hash differs: '+str(path))
        hashes[str(path.resolve().relative_to(ROOT))] = actual

    def tree(folder):
        for path in folder.rglob('*'):
            if path.is_file():
                verify(path)

    executions = [('flip-marker-r15-build-20261113-01', 'build', 0),
                  ('flip-marker-gcm-oracle-20261113-01', 'observer-off', 0),
                  ('flip-marker-gcm-oracle-20261113-01', 'observer-on', 0),
                  ('flip-marker-analyzer-20261113-01', 'verify', 1),
                  ('flip-marker-analyzer-20261113-01', 'verify-reasons', 0),
                  ('flip-marker-analyzer-20261113-01', 'verify-widths', 0),
                  ('flip-marker-off-equivalence-20261113-01', 'compare', 0),
                  ('flip-marker-game-20261113-01', 'guards', 0),
                  ('flip-marker-game-20261113-01', 'hc', 0),
                  ('flip-marker-latency-20261113-01', 'analyze', 0),
                  ('flip-marker-latency-20261113-01', 'overlap', 0)]
    for bundle, label, status in executions:
        folder = BASE/bundle/'runs'/label
        result = load(folder/'result.json')
        assert result['exit_code'] == status and not result['interrupted']
        assert not result['selected_source_changed_during_command'] and not result['tracked_source_changed_during_command']
        for name, entry in result['logs'].items():
            verify(folder/name, entry['sha256'])
        for name in ('command.json', 'result.json'):
            verify(folder/name)
        tree(folder/'source-before')
        tree(folder/'source-after')
        hosts[bundle+'/'+label] = result['host']['idle_screen']
    frozen = ART/'vertex-compute-game-avx2-20261113-r15'
    manifest = load(frozen/'manifest.json')
    expected = '7c4bbe7324835af86515f07caaeb229a357b9577d62532e2b95ffccc81c5e13e'
    assert manifest['executable_sha256'] == expected and manifest['research_flip_marker_identity']
    verify(frozen/'manifest.json')
    verify(frozen/'DSIgnitionProbe.exe', expected)
    verify(frozen/'DSIgnitionProbe.pdb', manifest['pdb_sha256'])
    for relative, digest in manifest['selected_source_sha256'].items():
        verify(frozen/'source'/relative, digest)
        verify(ROOT/relative, digest)
    baseline = load(ART/'vertex-compute-game-avx2-20261113-r10/manifest.json')
    assert manifest['generated_geometry_rz_sha256'] == baseline['generated_geometry_rz_sha256']
    for relative, digest in manifest['generated_geometry_rz_sha256'].items():
        verify(frozen/'generated_geometry_leaf_rz'/relative, digest)
    isa = load(frozen/'cpu-isa-audit.json')
    assert isa['executable_sha256'] == expected and isa['avx512_candidate_count'] == 0
    verify(frozen/'cpu-isa-audit.json')
    verify(frozen/'observer-compile-commands.json', manifest['title_clock_compile_commands_sha256'])
    commands = load(frozen/'observer-compile-commands.json')
    assert commands['instrumented_units'] == len(commands['commands']) == 5
    native = ART/'flip-marker-native-build-20261113-01'
    tree(native)
    archive = load(native/'report.json')
    assert archive['executable_sha256'] == expected and archive['instrumented_units'] == 5
    for obj in archive['objects']:
        verify(native/(obj['source']+'.obj'), obj['object_sha256'])
        assert obj['compile_command'] == commands['commands'][obj['source']]
    stage = ROOT/'port/ds-ignition'/('probe-freeze-'+manifest['name'])
    identity = load(stage/'frozen-build.json')
    verify(stage/'frozen-build.json')
    for relative, digest in identity['stage_files'].items():
        verify(stage/relative, digest)
    for name in ('flip-marker-gcm-oracle-20261113-01', 'flip-marker-gcm-oracle-20261113-02',
                 'flip-marker-analyzer-20261113-01', 'flip-marker-analyzer-20261113-02', 'flip-marker-analyzer-20261113-03',
                 'flip-marker-build-guards-20261113-01', 'flip-marker-off-equivalence-20261113-01',
                 'flip-marker-latency-20261113-01', 'flip-marker-latency-20261113-02'):
        tree(ART/name)
    for n, enabled in (('01', False), ('02', True)):
        result = load(ART/('flip-marker-gcm-oracle-20261113-'+n)/'report.json')
        assert result['checks'] == 22 and result['marker_lineage'] == enabled
        verify(ART/('flip-marker-gcm-oracle-20261113-'+n)/'gcm-flip-stream.exe', result['executable_sha256'])
    counterexamples = load(ART/'flip-marker-analyzer-20261113-03/report.json')
    assert len(counterexamples['negative_cases']) == 20 and counterexamples['scoped_tail_preserved']
    equivalence = load(ART/'flip-marker-off-equivalence-20261113-01/report.json')
    assert equivalence['records'][0]['token_sha256'] == equivalence['records'][1]['token_sha256']
    assert all(r['tokens'] == 477313 for r in equivalence['records'])
    for record in equivalence['records']:
        verify(ART/'flip-marker-off-equivalence-20261113-01'/(record['name']+'.pp.c'), record['preprocessed_sha256'])
    guards = load(ART/'flip-marker-build-guards-20261113-01/report.json')
    assert guards['no_game_launched'] and len(guards['rejected']) == 2
    cohort = ART/'flip-marker-hc-20261113-01'
    tree(cohort)
    request, session, accepted = load(cohort/'request.json'), load(cohort/'session/session.json'), load(cohort/'session/report.json')
    assert request['flip_marker_identity'] and request['frame_lineage'] and request['max_fps'] == 120 and request['spu_float_rz'] == '1'
    assert accepted['gameplay_acceptance'] and accepted['dimensions'] == [3840, 2160] and accepted['speed_control'] == '1'
    assert session['executable_sha256'] == expected and session['pdb_sha256'] == manifest['pdb_sha256']
    native_report = load(cohort/'session/measurement/report.json')
    assert not native_report['guest_memory_writes'] and native_report['profile_before_sha256'] == native_report['profile_after_sha256']
    measurement = cohort/'session/measurement-inputs'/Path(native_report['measurement']['path']).name
    run = BASE/'flip-marker-game-20261113-01/runs/hc'
    command = load(run/'command.json')
    files = command['source_before']['selected_files']
    basic_path = ROOT/files['scripts\\analyze-frame-lineage.py']['file']
    basic = module('frozen_lineage', basic_path)
    replay = basic.analyze(cohort/'frame-lineage.jsonl', request['frame_lineage_run_id'], session['pid'], measurement, cohort/'session/measurement/report.json')
    assert replay == load(cohort/'frame-lineage-analysis.json')
    marker_path = ROOT/files['scripts\\analyze-flip-marker-lineage.py']['file']
    frozen_marker = module('frozen_markers', marker_path)
    markers = frozen_marker.analyze(cohort/'frame-lineage.jsonl', True, replay['measurement_window'])
    assert markers == load(cohort/'flip-marker-analysis.json')
    current_marker = module('current_markers', ROOT/'scripts/analyze-flip-marker-lineage.py')
    assert current_marker.analyze(cohort/'frame-lineage.jsonl', True, replay['measurement_window']) == markers
    assert markers['strict_scope_tokens'] == 487 and not markers['unmatched_reads'] and not markers['overwritten_unconsumed_tokens']
    assert markers['written'] == markers['fifo_requests'] == 7978 and markers['matched_reads'] == 7977
    assert len(markers['unconsumed_tokens']) == 1
    assert markers['completion_observations'] == dict(tick_request_marker_observed_before=487, done_request_marker_observed_before=487)
    with (cohort/'frame-lineage.jsonl').open('rb') as f:
        header = json.loads(f.readline())
        events = [json.loads(line) for line in f]
    for phase in ('before', 'after'):
        folder = cohort/'title-clock-observations'/phase
        selection = load(folder/'selection.json')
        with (cohort/'frame-lineage.jsonl').open('rb') as f:
            assert hashlib.sha256(f.read(selection['source_prefix_bytes'])).hexdigest() == selection['source_prefix_sha256']
        for e in selection['recent_events']:
            assert events[e['seq']-1] == e
        for path in folder.glob('*.bin.json'):
            record = load(path)
            verify(path.with_suffix(''), record['sha256'])
            assert record['pid'] == session['pid'] and record['session_stamp'] == session['stamp']
            assert not record['guest_writes'] and not record['input_generated']
    latency = load(ART/'flip-marker-latency-20261113-02/report.json')
    assert latency['complete_interval_records'] == len(latency['records']) == 487 and not latency['incomplete']
    assert latency['adjacent_getter_pairs'] == 0 and latency['max_intermediate_getter_observations'] == 1
    assert latency['all_observed_qpc_ordered'] and latency['tick_sources'] == [0]
    batch_begins, spans, present_spans = {}, [], []
    for event in events:
        if event['kind'] == 3:
            batch_begins[event['batch']] = event
        elif event['kind'] == 4 and event['batch'] in batch_begins:
            begin = batch_begins[event['batch']]
            spans.append((event['tid'], begin['qpc'], event['qpc'], begin['b']))
        elif event['kind'] == 5:
            present_spans.append((event['tid'], event['d'], event['qpc'], 1))

    def swept_overlap(intervals, tid, lower, upper, nonempty=False):
        endpoints = []
        for thread, start, end, draws in intervals:
            if thread != tid or start > end or (nonempty and not draws):
                continue
            a, b = max(start, lower), min(end, upper)
            if a < b:
                endpoints.extend(((a, 1), (b, -1)))
        active, last, elapsed = 0, lower, 0
        for time, change in sorted(endpoints):
            if active:
                elapsed += time-last
            last = time
            active += change
        assert active == 0
        return elapsed*1000/header['qpc_frequency']

    for row in latency['records']:
        selected = {name: events[row[name]-1] for name in ('getter_before', 'request', 'read', 'tick', 'done', 'getter_after')}
        assert [selected[n]['kind'] for n in selected] == [12, 6, 16, 9, 10, 12]
        assert selected['request']['d'] == row['token']
        assert selected['read']['a'] == events[row['token']-1]['a'] and selected['read']['b'] == events[row['token']-1]['b']
        assert selected['request']['c'] == selected['tick']['a'] == selected['done']['b'] == selected['done']['c'] == row['request_seq']
        for field, a, b in (('getter_to_request', 'getter_before', 'request'), ('request_to_read', 'request', 'read'),
                            ('read_to_tick', 'read', 'tick'), ('tick_to_done', 'tick', 'done'),
                            ('done_to_next_getter', 'done', 'getter_after'), ('getter_interval', 'getter_before', 'getter_after')):
            expected_ms = (selected[b]['qpc']-selected[a]['qpc'])*1000/header['qpc_frequency']
            assert math.isclose(row[field+'_ms'], expected_ms, abs_tol=1e-9)
        assert math.isclose(sum(row[n+'_ms'] for n in ('getter_to_request', 'request_to_read', 'read_to_tick', 'tick_to_done', 'done_to_next_getter')), row['getter_interval_ms'], abs_tol=1e-9)
        for category in ('batch_overlap', 'nonempty_batch_overlap', 'present_overlap'):
            assert 0 <= row['request_to_read_'+category+'_ms'] <= row['request_to_read_ms']+1e-9
        for category, intervals, nonempty in (('batch_overlap', spans, False),
                                             ('nonempty_batch_overlap', spans, True),
                                             ('present_overlap', present_spans, False)):
            expected_ms = swept_overlap(intervals, selected['read']['tid'], selected['request']['qpc'], selected['read']['qpc'], nonempty)
            assert math.isclose(expected_ms, row['request_to_read_'+category+'_ms'], abs_tol=1e-9)
        middle = [e for e in events[row['getter_before']:row['getter_after']-1] if e['kind'] == 12 and
                  e['tid'] == selected['getter_before']['tid'] and e['a'] & 0xffffffff == 0x12ecc and e['b'] == 0x40d0c]
        assert len(middle) == row['getter_observations_strictly_between'] == 1
    for name, result in latency['distributions'].items():
        values = [row[name+'_ms'] for row in latency['records']]
        assert math.isclose(statistics.median(values), result['p50_ms'], abs_tol=1e-9)
        quantiles = statistics.quantiles(values, n=100, method='inclusive')
        assert math.isclose(quantiles[89], result['p90_ms'], abs_tol=1e-9)
        assert math.isclose(quantiles[98], result['p99_ms'], abs_tol=1e-9)
    for entry in load(ART/'merged-performance-preserved-identities-20261112.json'):
        verify(ROOT/entry['path'], entry['sha256'])
    for name, digest in (
        ('merged-performance-avx2-20261112', 'e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f'),
        ('vertex-compute-game-avx2-20261113-r10', '05b88d4ea66a4a63ae618f1815a1919316ec60fcc80ae90400227df5e5e7a6f7'),
        ('vertex-compute-game-avx2-20261113-r14', '5a9c824ef11a6be85cc236d5859d3869692e7724ee804c9dca72dcdc43765a33')):
        verify(ART/name/'DSIgnitionProbe.exe', digest)
    for path in ('scripts/verify-flip-marker-evidence.py', 'scripts/analyze-flip-marker-lineage.py',
                 'scripts/analyze-flip-wait-latency.py', 'scripts/test-flip-marker-lineage.py',
                 'docs/performance/120hz-research/FLIP_MARKER_IDENTITY.md', 'HANDOFF.md', 'ACTIVE_WORK.md'):
        verify(ROOT/path)
    assert subprocess.run(['git', 'diff', '--cached', '--quiet'], cwd=ROOT).returncode == 0
    assert subprocess.run(['git', 'diff', '--cached', '--quiet'], cwd=ROOT/'tools/ps3recomp').returncode == 0
    result = dict(state='r15_exact_fifo_marker_identity_verified_performance_pending', executable_sha256=expected,
                  verified_hashes=len(hashes), sha256=hashes, executions=len(executions), host_idle_screens=hosts,
                  actual_4k_1x_requests=487, exact_measured_markers=487, shutdown_tail_unconsumed=1,
                  gcm_oracle_checks_per_mode=22, negative_analyzer_cases=20, off_token_count=477313,
                  adjacent_getter_pairs=0, geometry_generated_files_changed=False,
                  performance_validated=False, unique_game_frames_proven=False, goal_complete=False)
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2)
    print(json.dumps({k: result[k] for k in ('state', 'verified_hashes', 'actual_4k_1x_requests', 'goal_complete')}))


if __name__ == '__main__':
    main()
