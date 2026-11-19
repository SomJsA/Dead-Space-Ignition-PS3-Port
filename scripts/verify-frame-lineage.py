"""Verify frozen diagnostic binary, real frame lineage and preserved identities."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT/'artifacts'
BASE = ART/'performance-research'
EXPECTED = '08c15a0c4cc3bb479c2ca76d52bca76e472418ca723414891a8db8e71c21119f'


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError('Existing final evidence is preserved')
    hashes, hosts = {}, {}

    def verify(path, sha=None):
        actual = digest(path)
        if sha is not None and actual != sha:
            raise ValueError('Identity differs: '+str(path))
        hashes[str(path.resolve().relative_to(ROOT))] = actual

    def tree(folder):
        for p in folder.rglob('*'):
            if p.is_file():
                verify(p)

    def execution(bundle, label, expected_exit=0):
        folder = BASE/bundle/'runs'/label
        r = load(folder/'result.json')
        assert r['exit_code'] == expected_exit and not r['interrupted']
        assert not r['selected_source_changed_during_command'] and not r['tracked_source_changed_during_command']
        assert not r['performance_validated']
        for name, entry in r['logs'].items():
            verify(folder/name, entry['sha256'])
        tree(folder/'source-after')
        verify(folder/'result.json');verify(folder/'command.json')
        hosts[bundle+'/'+label] = r['host']['idle_screen']

    for bundle, label, status in (
        ('frame-lineage-test-20261113-01', 'fixture', 0),
        ('frame-lineage-build-20261113-01', 'build', 0),
        ('frame-lineage-game-20261113-01', 'hc', 1),
        ('frame-lineage-analysis-20261113-01', 'hc-replay', 0),
        ('frame-lineage-binding-20261113-01', 'fixture', 0),
        ('frame-lineage-intervals-20261113-01', 'fixture', 0),
        ('frame-lineage-intervals-20261113-01', 'hc-replay', 0),
        ('frame-lineage-cohort-20261113-02', 'hc', 1),
        ('frame-lineage-boundaries-20261113-01', 'fixture', 0),
        ('frame-lineage-boundaries-20261113-01', 'hc-first-offline', 0),
        ('frame-lineage-boundaries-20261113-01', 'hc-second-offline', 0),
        ('frame-lineage-guards-20261113-01', 'guards', 0),
        ('frame-lineage-evidence-20261113-01', 'verify-first', 1),
        ('frame-lineage-evidence-20261113-01', 'verify-second', 0),
        ('frame-lineage-native-build-20261113-01', 'archive', 0),
    ):
        execution(bundle, label, status)
    failed = (BASE/'frame-lineage-game-20261113-01/runs/hc/stderr.log').read_text(encoding='utf-8-sig')
    assert 'Missing verified measurement' in failed
    assert 'Short measurement' in (BASE/'frame-lineage-cohort-20261113-02/runs/hc/stderr.log').read_text(encoding='utf-8-sig')
    assert 'FileNotFoundError' in (BASE/'frame-lineage-evidence-20261113-01/runs/verify-first/stderr.log').read_text(encoding='utf-8-sig')
    frozen = ART/'vertex-compute-game-avx2-20261113-r11'
    manifest = load(frozen/'manifest.json')
    tree(frozen)
    verify(frozen/'DSIgnitionProbe.exe', EXPECTED)
    verify(frozen/'DSIgnitionProbe.pdb', manifest['pdb_sha256'])
    assert manifest['research_frame_lineage'] and manifest['research_geometry_rz_hoist']
    for name, sha in manifest['selected_source_sha256'].items():
        verify(frozen/'source'/name, sha)
    for name, sha in manifest['generated_geometry_rz_sha256'].items():
        verify(frozen/'generated_geometry_leaf_rz'/name, sha)
    r10 = load(ART/'vertex-compute-game-avx2-20261113-r10/manifest.json')
    options = manifest['build_options']
    differences = {k: [r10['build_options'].get(k), options.get(k)] for k in options.keys() | r10['build_options'].keys()
                   if k.startswith(('PORT_', 'PS3RECOMP_')) and options.get(k) != r10['build_options'].get(k)}
    assert differences == {'PORT_RSX_FRAME_LINEAGE': [None, 'True']}
    assert r10['generated_geometry_rz_sha256'] == manifest['generated_geometry_rz_sha256']
    audit = load(frozen/'cpu-isa-audit.json')
    assert audit['executable_sha256'] == EXPECTED and audit['avx512_candidate_count'] == 0 and audit['decoded_instructions'] > 100000
    native_build = ART/'frame-lineage-native-build-20261113-01'
    tree(native_build)
    commands = load(native_build/'report.json')
    assert commands['executable_sha256'] == EXPECTED and commands['instrumented_compile_units'] == 3
    assert len(commands['objects']) == 3
    for obj in commands['objects']:
        verify(native_build/(obj['source']+'.obj'), obj['object_sha256'])
        assert '-DRSX_FRAME_LINEAGE=1' in obj['compile_command']
    for name, entry in commands['files'].items():
        verify(native_build/name, entry['sha256'])
    verify(native_build/'CMakeCache.txt', digest(frozen/'CMakeCache.txt'))
    fixture = ART/'frame-lineage-fixture-20261113-01'
    for name in ('rsx_frame_lineage.h', 'rsx_frame_lineage_trace.inc'):
        verify(BASE/'frame-lineage-test-20261113-01/source-initial/files/tools/ps3recomp/libs/video'/name,
               digest(frozen/'source/tools/ps3recomp/libs/video'/name))
    frontend = (fixture/'compiler-driver.log').read_text(encoding='utf-8-sig')
    lines = [s for s in frontend.splitlines() if '"-cc1"' in s]
    assert lines and all(re.findall(r'"(-O[0-3sz])"', s)[-1] == '-O3' for s in lines)
    tree(fixture);tree(ART/'frame-lineage-fixture-20261113-02');tree(ART/'frame-lineage-fixture-20261113-03');tree(ART/'frame-lineage-fixture-20261113-04')
    tests = load(ART/'frame-lineage-fixture-20261113-04/report.json')
    assert tests['actual_observer_runs'] == 5 and len(tests['rejected_evidence']) == 22 and tests['bounded_bytes'] <= 67108992
    verify(fixture/'observer.exe', tests['executable_sha256'])
    guards = load(ART/'frame-lineage-build-guards-20261113-01/report.json')
    assert guards['no_game_started'] and len(guards['rejected']) == 3
    tree(ART/'frame-lineage-build-guards-20261113-01');tree(Path(guards['synthetic_manifest_only']))
    # Replay with the exact analyzer frozen around the successful offline run.
    final_run = load(BASE/'frame-lineage-boundaries-20261113-01/runs/hc-second-offline/result.json')
    entry = next(v for k, v in final_run['source_after']['selected_files'].items() if k.replace('\\', '/') == 'scripts/analyze-frame-lineage.py')
    frozen_analyzer = ROOT/entry['file']
    verify(frozen_analyzer, entry['sha256'])
    spec = importlib.util.spec_from_file_location('analyzer', frozen_analyzer)
    analyzer = importlib.util.module_from_spec(spec);spec.loader.exec_module(analyzer)
    games = []
    for index, analysis_name in (('01', 'frame-lineage-analysis.json'), ('02', 'frame-lineage-analysis.json')):
        folder = ART/('frame-lineage-hc-20261113-'+index)
        archive = folder/'session'
        tree(folder)
        request, session, acceptance = load(folder/'request.json'), load(archive/'session.json'), load(archive/'report.json')
        assert acceptance['gameplay_acceptance'] and acceptance['dimensions'] == [3840, 2160]
        assert not any(acceptance[k] for k in ('compute_enabled', 'debug_device', 'info_queue_requested', 'stats', 'performance_validated', 'unique_game_frames_proven', 'goal_complete'))
        assert request['diagnostic'] and request['frame_lineage'] and request['research_frame_lineage'] and request['spu_float_rz'] == '1'
        assert session['executable_sha256'] == EXPECTED and session['pdb_sha256'] == manifest['pdb_sha256']
        assert session['flags']['RSX_FRAME_LINEAGE_PATH'] == request['frame_lineage_path']
        assert session['flags']['RSX_FRAME_LINEAGE_RUN_ID'] == request['frame_lineage_run_id']
        for key in ('PORT_RSX_FRAME_LINEAGE', 'PORT_GEOMETRY_LEAF_RZ_HOIST', 'PORT_SPURS_JOB_CONTEXT_REUSE', 'PORT_SPURS_JOB_REUSE_LS_MEMSET', 'PORT_SPURS_JOB_LS_SNAPSHOT'):
            assert session['build_options'][key] in ('True', 'ON', '1')
        verify(Path(session['executable']), EXPECTED)
        verify(Path(session['executable']).with_suffix('.pdb'), manifest['pdb_sha256'])
        err = (archive/'session-files'/Path(session['stderr']).name).read_text(encoding='utf-8-sig', errors='replace')
        markers = re.findall(r'^\[spu-x86-rz\] requested=([01]) active=([01]) mxcsr=([0-9A-Fa-f]{8})$', err, re.M)
        assert markers and all((a, b, int(c, 16)) == ('1', '1', 0xffc0) for a, b, c in markers)
        assert '[spurs-job-reuse] ls_reset=memset snapshot=retained' in err
        assert '[frame-lineage] enabled=1 diagnostic_only=1' in err
        native = load(archive/'measurement/report.json')
        assert native['profile_before_sha256'] == native['profile_after_sha256'] and not native['guest_memory_writes']
        measurement = archive/'measurement-inputs'/Path(native['measurement']['path']).name
        m = load(measurement)
        assert m['seconds'] == 10 and all(float(s['speed']) == 1 for s in m['samples'])
        analysis = analyzer.analyze(folder/'frame-lineage.jsonl', request['frame_lineage_run_id'], session['pid'], measurement, archive/'measurement/report.json')
        assert analysis == load(folder/analysis_name)
        assert not any(analysis[k] for k in ('performance_validated', 'unique_game_frames_proven', 'goal_complete'))
        games.append(dict(archive=str(archive.relative_to(ROOT)), events=analysis['events'],
            counts=analysis['selected_events'], present_batch_empty=analysis['selected_empty_batch_successful_presents'],
            batch_entries=analysis['selected_batch_entry_reasons'], nonempty_entries=analysis['selected_nonempty_batch_entry_reasons'],
            present_intervals=analysis['selected_present_intervals']))
    for entry in load(ART/'merged-performance-preserved-identities-20261112.json'):
        verify(ROOT/entry['path'], entry['sha256'])
    for name, sha in (
        ('merged-performance-avx2-20261112', 'e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f'),
        ('vertex-compute-game-avx2-20261113-r9', '54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160'),
        ('vertex-compute-game-avx2-20261113-r10', '05b88d4ea66a4a63ae618f1815a1919316ec60fcc80ae90400227df5e5e7a6f7'),
    ):
        verify(ART/name/'DSIgnitionProbe.exe', sha)
    for path in ('scripts/verify-frame-lineage.py', 'scripts/validate-vertex-compute-cohort.ps1',
                 'scripts/test-frame-lineage.py', 'scripts/test-frame-lineage.ps1',
                 'scripts/test-frame-lineage-build-guards.ps1', 'scripts/analyze-frame-lineage.py',
                 'scripts/archive-frame-lineage-build.py',
                 'scripts/run-vertex-compute-game-cohort.ps1', 'scripts/start-local-probe.ps1',
                 'scripts/start-merged-performance-preview.ps1',
                 'docs/performance/120hz-research/FRAME_LINEAGE.md', 'HANDOFF.md', 'ACTIVE_WORK.md'):
        verify(ROOT/path)
    result = dict(state='r11_frame_lineage_diagnostic_verified_performance_pending', verified_hashes=len(hashes),
        sha256=hashes, executable_sha256=EXPECTED, option_differences=differences, native_geometry_changed=False,
        fixture_negative_cases=22, launch_guard_rejections=3, original_failed_analysis_preserved=True,
        games=games, host_idle_screens=hosts, performance_validated=False, unique_game_frames_proven=False, goal_complete=False,
        limitations=['Host call/batch IDs do not identify unique title updates or rendered game frames.',
            'Same-thread nonempty batch entries are not GPU completion/content provenance.',
            'Empty present batches can consume earlier work; no repetition inference.',
            'Bounded diagnostic adds unvalidated overhead; no A/B or performance promotion.'])
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2)
    print(json.dumps(dict(state=result['state'], verified_hashes=len(hashes), goal_complete=False)))


if __name__ == '__main__':
    main()
