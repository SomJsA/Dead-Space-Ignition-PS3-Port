"""Recheck frozen builds, real trace windows, object bytes and failed experiments."""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT/'artifacts'
BASE = ART/'performance-research'


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError('Existing proof is preserved')
    hashes, hosts = {}, {}

    def verify(path, expected=None):
        path = path.resolve()
        actual = digest(path)
        if expected is not None and actual != expected:
            raise ValueError('Hash mismatch: '+str(path))
        hashes[str(path.relative_to(ROOT))] = actual

    def tree(folder):
        for path in folder.rglob('*'):
            if path.is_file():
                verify(path)

    def execution(bundle, label, expected=0):
        folder = BASE/bundle/'runs'/label
        result = load(folder/'result.json')
        assert result['exit_code'] == expected and not result['interrupted']
        assert not result['selected_source_changed_during_command']
        assert not result['tracked_source_changed_during_command']
        for name, entry in result['logs'].items():
            verify(folder/name, entry['sha256'])
        verify(folder/'result.json')
        verify(folder/'command.json')
        tree(folder/'source-before')
        tree(folder/'source-after')
        hosts[bundle+'/'+label] = result['host']['idle_screen']

    executions = [
        ('title-clock-observer-correctness-20261113-01', 'native', 1),
        ('title-clock-observer-correctness-20261113-01', 'native-include', 1),
        ('title-clock-observer-oracle-20261113-01', 'native', 0),
        ('title-clock-fullmap-oracle-20261113-01', 'native', 0),
        ('title-clock-r12-build-20261113-01', 'build', 0),
        ('title-clock-r12-integration-20261113-01', 'archive', 1),
        ('title-clock-r12-integration-20261113-01', 'guards', 0),
        ('title-clock-r13-build-20261113-01', 'build', 0),
        ('title-clock-r13-integration-20261113-01', 'archive', 0),
        ('title-clock-r13-integration-20261113-01', 'guards', 0),
        ('title-clock-r14-build-20261113-01', 'build', 0),
        ('title-live-lineage-fixture-20261113-01', 'fixture', 0),
        ('title-live-lineage-fullmap-fixture-20261113-01', 'fixture', 0),
        ('title-clock-game-20261113-01', 'hc', 0),
        ('title-clock-game-20261113-02', 'hc', 0),
        ('title-live-clock-analysis-20261113-01', 'r13', 0),
        ('title-live-clock-analysis-20261113-02', 'r14', 0),
        ('title-live-delta-20261113-01', 'pdb-files', 0),
        ('title-live-delta-20261113-01', 'inspect', 0),
    ]
    for entry in executions:
        execution(*entry)
    baseline = load(ART/'vertex-compute-game-avx2-20261113-r10/manifest.json')
    frozen_manifests = {}
    for revision, expected in (
        ('r12', 'ace258fef1ca8edeadbe51d607c6757b1341a1d81e6a83334a686bce6074ba46'),
        ('r13', 'ceaca684769cd69ac18b7329e04ede6a62884fdf566410939b637acfc390e6c8'),
        ('r14', '5a9c824ef11a6be85cc236d5859d3869692e7724ee804c9dca72dcdc43765a33')):
        folder = ART/('vertex-compute-game-avx2-20261113-'+revision)
        manifest = load(folder/'manifest.json')
        frozen_manifests[revision] = manifest
        verify(folder/'manifest.json')
        verify(folder/'DSIgnitionProbe.exe', expected)
        verify(folder/'DSIgnitionProbe.pdb', manifest['pdb_sha256'])
        for relative, sha in manifest['selected_source_sha256'].items():
            verify(folder/'source'/relative, sha)
        assert manifest['generated_geometry_rz_sha256'] == baseline['generated_geometry_rz_sha256']
        for relative, sha in manifest['generated_geometry_rz_sha256'].items():
            verify(folder/'generated_geometry_leaf_rz'/relative, sha)
        isa = load(folder/'cpu-isa-audit.json')
        assert isa['executable_sha256'] == expected and isa['avx512_candidate_count'] == 0
        verify(folder/'cpu-isa-audit.json')
        if revision == 'r12':
            assert not (folder/'observer-compile-commands.json').exists()
            continue
        verify(folder/'observer-compile-commands.json', manifest['title_clock_compile_commands_sha256'])
        commands = load(folder/'observer-compile-commands.json')
        assert commands['instrumented_units'] == len(commands['commands']) == 5
        assert all('-DRSX_FRAME_LINEAGE=1' in command for command in commands['commands'].values())
        stage = ROOT/'port/ds-ignition'/('probe-freeze-'+manifest['name'])
        identity = load(stage/'frozen-build.json')
        verify(stage/'frozen-build.json')
        for relative, sha in identity['stage_files'].items():
            verify(stage/relative, sha)
    for n in ('01', '02', '03'):
        folder = ART/('title-clock-native-build-20261113-'+n)
        tree(folder)
        if n == '01':
            rejection = load(folder/'rejection.json')
            assert rejection['state'] == 'rejected_before_game_launch'
            commands = (folder/'ninja-commands.stdout.log').read_text(encoding='utf-8', errors='replace')
            assert sum('-DRSX_FRAME_LINEAGE=1' in line for line in commands.splitlines()) == 4
        else:
            report = load(folder/'report.json')
            assert report['instrumented_units'] == len(report['objects']) == 5
            for entry in report['objects']:
                verify(folder/(entry['source']+'.obj'), entry['object_sha256'])
                assert '-DRSX_FRAME_LINEAGE=1' in entry['compile_command']
    for n in ('01', '02', '03', '04'):
        tree(ART/('title-clock-observer-correctness-20261113-'+n))
    oracle = load(ART/'title-clock-observer-correctness-20261113-04/report.json')
    assert sum(x['result']['clock_context_cases'] for x in oracle['cases']) == 220
    assert all(not x['result']['guest_memory_changed'] for x in oracle['cases'])
    assert next(x for x in oracle['cases'] if x['mode'] == 1)['result']['sampled_wait_checks'] == 8
    function = load(ART/'title-clock-observer-correctness-20261113-04/function-source.json')
    verify(ART/'title-clock-observer-correctness-20261113-04/title-clock-function.h', function['function_sha256'])
    for n in ('01', '02'):
        folder = ART/('title-live-lineage-fixture-20261113-'+n)
        tree(folder)
        report = load(folder/'runs/report.json')
        assert report['actual_observer_runs'] == 5 and report['fixture_expected_successes'] == 259
        assert len(report['rejected_evidence']) == 22 and report['bounded_bytes'] < 64*1024*1024
    for n in ('01', '02'):
        tree(ART/('title-clock-build-guards-20261113-'+n))
    guards = load(ART/'title-clock-build-guards-20261113-02/report.json')
    assert guards['no_game_launched'] and len(guards['rejected']) == 3
    games = []
    for n, revision in (('01', 'r13'), ('02', 'r14')):
        cohort = ART/('title-clock-hc-20261113-'+n)
        tree(cohort)
        request, session = load(cohort/'request.json'), load(cohort/'session/session.json')
        manifest = frozen_manifests[revision]
        assert session['executable_sha256'] == manifest['executable_sha256']
        assert request['spu_float_rz'] == '1' and request['max_fps'] == 120 and request['render_scale'] == 3
        assert request['frame_lineage'] and request['title_clock_observation']
        accepted = load(cohort/'session/report.json')
        assert accepted['gameplay_acceptance'] and accepted['dimensions'] == [3840, 2160] and accepted['speed_control'] == '1'
        native = load(cohort/'session/measurement/report.json')
        assert native['profile_before_sha256'] == native['profile_after_sha256'] and not native['guest_memory_writes']
        measurement = cohort/'session/measurement-inputs'/Path(native['measurement']['path']).name
        # Replay the analyzer actually frozen for each run, rather than changing
        # the expected schema when a later observer adds event kinds.
        run = BASE/('title-clock-game-20261113-'+n)/'runs/hc'
        command = load(run/'command.json')
        entry = command['source_before']['selected_files']['scripts\\analyze-frame-lineage.py']
        analyzer_path = ROOT/entry['file']
        verify(analyzer_path, entry['sha256'])
        spec = importlib.util.spec_from_file_location('lineage_'+n, analyzer_path)
        analyzer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(analyzer)
        replay = analyzer.analyze(cohort/'frame-lineage.jsonl', request['frame_lineage_run_id'], session['pid'], measurement, cohort/'session/measurement/report.json')
        assert replay == load(cohort/'frame-lineage-analysis.json')
        live_folder = ART/('title-live-clock-analysis-20261113-'+n)
        tree(live_folder)
        live = load(live_folder/'report.json')
        assert live['trace_sha256'] == replay['trace_sha256'] and live['getter_observations'] == replay['selected_events']['title_clock_read']
        window = replay['measurement_window']
        callers, count = Counter(), 0
        with (cohort/'frame-lineage.jsonl').open('rb') as f:
            next(f)
            for line in f:
                event = json.loads(line)
                if event['kind'] == 12 and window['start_qpc'] <= event['qpc'] < window['end_qpc']:
                    assert event['a'] & 0xffffffff == 0x12ecc
                    callers[hex(event['b'])] += 1
                    count += 1
        assert count == live['getter_observations']
        if revision == 'r14':
            assert callers == {'0x40d0c': count} and count == 466 and live['zero_caller_observations'] == 0
            assert len(live['contexts']) == 2 and all(e['c'] == 0 and e['d'] == 15 for e in live['contexts'])
        else:
            assert callers == {'0x0': count} and count == 468
        games.append(dict(revision=revision, seconds=window['seconds'], clock_observations=count,
                          callers=dict(callers), successful_presents=replay['selected_successful_presents'],
                          observed_clock_rates=live['clock_rates']))
    tree(ART/'title-live-delta-20261113-01')
    delta = load(ART/'title-live-delta-20261113-01/report.json')
    assert delta['decoded_instructions'] == 29 and delta['original_assertions'] == 12 and delta['arithmetic_cases'] == 65705
    verify(ROOT/'game/work/NPUB30269/EBOOT.ELF', delta['original_eboot_sha256'])
    verify(ART/'title-live-delta-20261113-01/func_00040CDC.ppc64be.bin', delta['original_bytes_sha256'])
    for relative, identity in delta['sources'].items():
        verify(ROOT/relative, identity['sha256'])
    for entry in load(ART/'merged-performance-preserved-identities-20261112.json'):
        verify(ROOT/entry['path'], entry['sha256'])
    for name, expected in (
        ('merged-performance-avx2-20261112', 'e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f'),
        ('vertex-compute-game-avx2-20261113-r9', '54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160'),
        ('vertex-compute-game-avx2-20261113-r10', '05b88d4ea66a4a63ae618f1815a1919316ec60fcc80ae90400227df5e5e7a6f7'),
        ('vertex-compute-game-avx2-20261113-r11', '08c15a0c4cc3bb479c2ca76d52bca76e472418ca723414891a8db8e71c21119f')):
        verify(ART/name/'DSIgnitionProbe.exe', expected)
    policy = load(BASE/'quota-reset-policy-20261113.json')
    assert policy['authorization_closed'] and policy['reset_completed_by'] == 'user_manual' and policy['automatic_redemptions'] == 0
    assert not (BASE/'quota-reset-attempt-20261113.json').exists()
    verify(BASE/'quota-reset-policy-20261113.json')
    verify(BASE/'quota-reset-result-20261113-01.json')
    for relative in ('scripts/verify-title-clock-live.py', 'scripts/inspect-live-title-delta.py',
                     'scripts/analyze-live-title-clock.py', 'scripts/check-codex-quota-reset.py',
                     'docs/performance/120hz-research/TITLE_CLOCK_LIVE.md', 'HANDOFF.md', 'ACTIVE_WORK.md'):
        verify(ROOT/relative)
    result = dict(state='r14_live_title_clock_verified_performance_pending', verified_hashes=len(hashes), sha256=hashes,
                  executions=len(executions), games=games, host_idle_screens=hosts,
                  oracle_full_context_cases=220, oracle_sampled_wait_checks=8, fixture_negative_cases=22,
                  original_delta_ppc_instructions=29, delta_arithmetic_cases=65705,
                  r12_rejected_before_game=True, geometry_generated_files_changed=False,
                  manual_quota_reset_completed=True, automatic_card_redemptions=0,
                  performance_validated=False, unique_game_frames_proven=False, goal_complete=False,
                  limitations=['Observed caller and object delta do not establish all physics or unique updates.',
                               'Diagnostic overhead is unmeasured; r13/r14 must not be used for gain A/B against r9/r10.',
                               'Runtime object reads occur outside the timed window and are not atomic.'])
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2)
    print(json.dumps({k: result[k] for k in ('state', 'verified_hashes', 'executions', 'goal_complete')}))


if __name__ == '__main__':
    main()
