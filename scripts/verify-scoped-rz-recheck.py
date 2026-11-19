"""Verify current scoped RZ oracles, native game archives and profile scope."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'artifacts/performance-research'
EXPECTED_EXE = '54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160'


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for data in iter(lambda: f.read(1024 * 1024), b''):
            h.update(data)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError('Existing evidence is preserved')
    hashes = {}

    def verify(path, sha):
        if digest(path) != sha:
            raise ValueError('Hash differs: ' + str(path))
        hashes[str(path.resolve().relative_to(ROOT))] = sha

    def record(path):
        verify(path, digest(path))

    def tree(folder):
        for path in folder.rglob('*'):
            if path.is_file():
                record(path)

    def execution(bundle, label):
        folder = BASE / bundle / 'runs' / label
        result = load(folder / 'result.json')
        if result['exit_code'] or result['interrupted'] or result['selected_source_changed_during_command'] or result['tracked_source_changed_during_command']:
            raise ValueError('Failed/drifting command: ' + str(folder))
        for name, entry in result['logs'].items():
            verify(folder / name, entry['sha256'])
        record(folder / 'result.json'); record(folder / 'command.json')
        return result['host']['idle_screen']

    source = ROOT / 'artifacts/scoped-rz-source-20261113-01'
    frozen_source = load(source / 'report.json'); record(source / 'report.json')
    if not frozen_source['sdk_matches_r9_build']:
        raise ValueError('SDK provenance absent')
    built = load(BASE / 'spu-job-memset-reuse-20261113-01/runs/build-r9-01/result.json')
    record(BASE / 'spu-job-memset-reuse-20261113-01/runs/build-r9-01/result.json')
    for name, sha in frozen_source['sdk_snapshot'].items():
        if sha != built['source_after']['repositories']['sdk'][name]['sha256']:
            raise ValueError('SDK snapshot differs from r9 build')
        verify(source / ('sdk-' + name + '.txt'), sha)
    for name, sha in frozen_source['files'].items():
        verify(source / 'source' / name, sha)
    execution('scoped-rz-runtime-candidate-20261113-01', 'freeze-source')

    math = ROOT / 'artifacts/scoped-rz-math-20261113-01'; tree(math)
    rows = load(math / 'report.json')
    if len(rows) != 4 or any(r['float_mode'] != 'TowardZero' or r['exit_code'] or r['helper_header_override'] for r in rows):
        raise ValueError('Arithmetic oracle coverage differs')
    for row in rows:
        verify(source / 'source/tools/ps3recomp/runtime/spu/spu_helpers.h', row['helpers_sha256'])
        verify(math / (row['test'] + '.exe'), row['executable_sha256'])
        text = (math / (row['test'] + '-run.log')).read_text(encoding='utf-8-sig')
        if '[x86-float-oracle] mode=TowardZero active=1 mxcsr=0000FFC0' not in text:
            raise ValueError('Arithmetic active mode absent')
    exact = (math / 'test_spu_float_exact-run.log').read_text(encoding='utf-8-sig')
    lanes = sum(int(x) for x in re.findall(r': (\d+) lanes, 0 mismatches', exact))
    if lanes != 446840832:
        raise ValueError('Exact arithmetic lane coverage differs')
    execution('scoped-rz-recheck-20261113-01', 'math-rz')

    scope = ROOT / 'artifacts/scoped-rz-runtime-scope-20261113-01'; tree(scope)
    sr = load(scope / 'report.json')
    if [(x['mode'], x['checks'], x['exit_code']) for x in sr['cases']] != [('0', 483, 0), ('1', 531, 0)]:
        raise ValueError('Runtime scope matrix differs')
    execution('scoped-rz-recheck-20261113-01', 'runtime-scope')
    double = ROOT / 'artifacts/scoped-rz-double-20261113-01'; tree(double)
    dr = load(double / 'report.json')
    if dr['operations'] != 52000000 or dr['mismatches']:
        raise ValueError('Double precision oracle differs')
    execution('scoped-rz-recheck-20261113-01', 'double-rn')
    native = ROOT / 'artifacts/scoped-rz-native-8770-20261113-01'; tree(native)
    nr = load(native / 'report.json')['result']

    def native_result(result):
        if any(result[k] for k in ('register_byte_differences', 'local_store_byte_differences', 'control_field_differences', 'additional_case_byte_differences')) or result['additional_reference_cases'] != 3 or result['external_channels_allowed'] or result['scoped_float_rz'] != 1 or result['host_float_state_restored'] != 1:
            raise ValueError('Native geometry state comparison failed')

    native_result(nr)
    execution('scoped-rz-native-oracle-20261113-01', 'geometry-8770')
    o3 = ROOT / 'artifacts/scoped-rz-o3-20261113-01'; tree(o3)
    o3_report = load(o3 / 'report.json')
    if len(o3_report['cases']) != 7:
        raise ValueError('O3 executable coverage differs')
    for case in o3_report['cases']:
        if case['optimization'] != 'O3' or any(r['exit_code'] for r in case['runs']):
            raise ValueError('O3 case failed')
        folder = o3 / case['name']
        driver = (folder / 'compiler-driver.log').read_text(encoding='utf-8-sig', errors='replace')
        units = [line for line in driver.splitlines() if '"-cc1"' in line]
        if len(units) != case['compiler_frontend_units'] or not units:
            raise ValueError('Actual compiler frontend inventory differs')
        for unit in units:
            opts = re.findall(r'"(-O[0-3sz])"', unit)
            if not opts or opts[-1] != '-O3' or '"+avx512' in unit:
                raise ValueError('Unexpected compiler target/optimization')
        exe_names = {'runtime-scope': 'scope.exe', 'double-rn': 'double.exe', 'native-8770': 'replay-caller.exe'}
        verify(folder / exe_names.get(case['name'], case['name'] + '.exe'), case['executable_sha256'])
        verify(folder / 'oracle.pdb', case['pdb_sha256'])
        if case['name'].startswith('test_spu_'):
            mode_log = (folder / 'mode-1.stderr.log').read_text(encoding='utf-8-sig')
            if '[x86-float-oracle] mode=TowardZero active=1 mxcsr=0000FFC0' not in mode_log:
                raise ValueError('O3 arithmetic scoped path absent')
    for mode, checks in (('0', 483), ('1', 531)):
        text = (o3 / 'runtime-scope' / ('mode-' + mode + '.stdout.log')).read_text(encoding='utf-8-sig')
        if f'PASS checks={checks} enabled={mode}' not in text or 'host_state_restored=1' not in text:
            raise ValueError('O3 actual scope checks absent')
    o3_exact = (o3 / 'test_spu_float_exact/mode-1.stdout.log').read_text(encoding='utf-8-sig')
    if sum(int(x) for x in re.findall(r': (\d+) lanes, 0 mismatches', o3_exact)) != lanes:
        raise ValueError('O3 exact lane count differs')
    if 'operations=52000000 mismatches=0' not in (o3 / 'double-rn/mode-1.stdout.log').read_text(encoding='utf-8-sig'):
        raise ValueError('O3 double oracle absent')
    native_result(json.loads((o3 / 'native-8770/mode-1.stdout.log').read_text(encoding='utf-8-sig')))
    execution('scoped-rz-o3-20261113-01', 'oracles')

    frozen = ROOT / 'artifacts/vertex-compute-game-avx2-20261113-r9'
    manifest = load(frozen / 'manifest.json'); record(frozen / 'manifest.json')
    verify(frozen / 'DSIgnitionProbe.exe', EXPECTED_EXE)
    verify(frozen / 'DSIgnitionProbe.pdb', manifest['pdb_sha256'])
    if manifest['build_options']['PORT_SPU_X86_FLOAT_RZ_FORCE'] not in ('OFF', 'False', '0'):
        raise ValueError('Unexpected FORCE build')
    games = []
    for code, case in (('hc', 'HardwareCrack'), ('tr', 'TraceRoute'), ('so', 'SystemOverride')):
        folder = ROOT / 'artifacts' / ('scoped-rz-' + code + '-20261113-01')
        archive = folder / 'session'; report = load(archive / 'report.json'); record(archive / 'report.json')
        for name, entry in report['files'].items():
            verify(archive / name, entry['sha256'])
        request = load(folder / 'request.json'); record(folder / 'request.json')
        if request['executable_origin'] != 'owned_frozen_artifact_copy' or request['spu_float_rz'] != '1' or request['executable_sha256'] != EXPECTED_EXE:
            raise ValueError('Runtime-only frozen candidate provenance absent')
        if report['case'] != case or report['state'] != 'actual_game_compute_disabled_control_clean_passed' or not report['gameplay_acceptance'] or report['executable_sha256'] != EXPECTED_EXE or report['dimensions'] != [3840, 2160] or float(report['speed_control']) != 1:
            raise ValueError('Native gameplay acceptance differs')
        if report['compute_enabled'] or report['debug_device'] or report['info_queue_requested'] or report['stats'] or report['performance_validated'] or report['unique_game_frames_proven']:
            raise ValueError('Unexpected validation/performance scope')
        session = load(archive / 'session.json')
        if session['executable'] != request['executable'] or session['pdb_sha256'] != manifest['pdb_sha256'] or session['flags']['SPU_FLOAT_RZ'] != '1':
            raise ValueError('Actual process/PDB/RZ differs')
        verify(Path(session['executable']), EXPECTED_EXE)
        verify(Path(session['executable']).with_suffix('.pdb'), manifest['pdb_sha256'])
        rz = load(folder / 'rz-mode-validation.json'); record(folder / 'rz-mode-validation.json')
        err_path = archive / 'session-files' / Path(session['stderr']).name
        verify(err_path, rz['stderr_sha256'])
        err = err_path.read_text(encoding='utf-8-sig', errors='replace')
        markers = re.findall(r'^\[spu-x86-rz\] requested=([01]) active=([01]) mxcsr=([0-9A-Fa-f]{8})$', err, re.M)
        if rz['requested'] != '1' or rz['force_build'] or len(markers) != rz['actual_scope_markers'] or not markers or any((a, b, int(c, 16)) != ('1', '1', 0xFFC0) for a, b, c in markers):
            raise ValueError('Actual scoped mode marker differs')
        spurs = load(folder / 'spurs-mode-validation.json'); record(folder / 'spurs-mode-validation.json')
        if not spurs['context_reuse'] or spurs['ls_reset'] != 'memset' or not spurs['completed_ls_snapshot']:
            raise ValueError('SPURS snapshot/reset changed')
        measured = load(archive / 'measurement/report.json')
        samples = load(archive / 'measurement-inputs' / Path(measured['measurement']['path']).name)
        if measured['guest_memory_writes'] or samples['seconds'] != 10 or samples['count'] < 5 or any(float(s['speed']) != 1 for s in samples['samples']):
            raise ValueError('Native measured-window state differs')
        if code == 'tr':
            if measured['outcome'] != 'Native course interval measured; stress input and requested samplers completed':
                raise ValueError('Native course acceptance absent')
            for key in ('pause_verified_before_sampling', 'pause_verified_after_measurement'):
                if measured[key]['before']['course'] != measured[key]['after']['course']:
                    raise ValueError('Native course pause absent')
            motion = measured['running_motion_verified_before_measurement']
            if motion['after']['course'] <= motion['before']['course']:
                raise ValueError('Native course motion absent')
        elif measured['profile_before_sha256'] != measured['profile_after_sha256'] or 'verified' not in measured['outcome'].lower():
            raise ValueError('Native paired state/profile acceptance absent')
        captures = list((archive / 'captures').rglob('backbuffer.bmp'))
        if not captures:
            raise ValueError('Native backbuffer absent')
        for path in captures:
            with path.open('rb') as f:
                header = f.read(26)
            if header[:2] != b'BM' or struct.unpack_from('<i', header, 18)[0] != 3840 or abs(struct.unpack_from('<i', header, 22)[0]) != 2160:
                raise ValueError('Actual native dimensions differ')
        bundle = 'scoped-rz-' + code + '-20261113-01'
        games.append(dict(case=case, profile=report['profile'], native_outcome=measured['outcome'],
                          host_idle_screen=execution(bundle, 'gameplay-stack' if code == 'hc' else 'gameplay')))

    stack_file = BASE / 'scoped-rz-hc-20261113-01/stacks.json'
    stacks = load(stack_file); record(stack_file)
    if stacks['executable_sha256'] != EXPECTED_EXE or stacks['pdb_sha256'] != manifest['pdb_sha256']:
        raise ValueError('Wrong profile executable/PDB')
    execution('scoped-rz-hc-20261113-01', 'symbolize')
    archive = ROOT / 'artifacts/scoped-rz-hc-20261113-01/session'
    hc_session = load(archive / 'session.json')
    sampler_file = BASE / 'vertex-cpu-control-clean-hc-20261113-01/baseline/identity.json'
    sampler = load(sampler_file); record(sampler_file)
    for entry in sampler['files'].values():
        if isinstance(entry, dict) and 'frozen' in entry:
            verify(ROOT / entry['frozen'], entry['sha256'])
    measured = load(archive / 'measurement-inputs' / Path(stacks['measurement']).name)
    verify(archive / 'measurement-inputs' / Path(stacks['measurement']).name, stacks['measurement_sha256'])
    cpu = {t['tid']: t for t in measured['cpu_threads']}; hotspots = []
    for thread in stacks['threads']:
        raw_report = load(archive / 'measurement-inputs' / Path(thread['report']).name)
        raw = raw_report['sampling']
        if raw['pid'] != hc_session['pid'] or raw_report['session']['stamp'] != hc_session['stamp'] or raw['sampler_sha256'] != sampler['files']['executable']['sha256'] or raw['cpu_time_query_failures'] or raw['mode'] != 'snapshot-stack-unwind' or thread['samples_in_window'] < 100:
            raise ValueError('Stack coverage/scope differs')
        with (archive / 'measurement-inputs' / Path(raw['timeline_file']).name).open(encoding='utf-8-sig') as f:
            if sum(1 for _ in csv.DictReader(f)) != raw['samples']:
                raise ValueError('Raw stack sample count differs')
        leaves = {x['function']: x['samples'] for x in thread['leaf_function_counts']}
        hotspots.append(dict(tid=thread['tid'], cpu=cpu.get(thread['tid']), samples=thread['samples_in_window'],
                             max_suspend_ms=thread['max_suspend_ms'], leaf=thread['leaf_function_counts'][:10],
                             wide_truncation_samples=leaves.get('spu__x8_trunc0', 0), narrow_samples=leaves.get('spu__x8_narrow', 0)))
    baseline_source = BASE / 'scoped-rz-baseline-alignment-20261113-01/source-initial/files/scripts'
    for name in ('start-interactive-ball.ps1', 'start-merged-performance-preview.ps1'):
        record(baseline_source / name)
        verify(ROOT / 'scripts' / name, digest(baseline_source / name))
    if "$env:SPU_FLOAT_RZ='1'" not in (baseline_source / 'start-interactive-ball.ps1').read_text(encoding='utf-8-sig') or "'start-interactive-ball.ps1'" not in (baseline_source / 'start-merged-performance-preview.ps1').read_text(encoding='utf-8-sig'):
        raise ValueError('Existing play-preview RZ baseline evidence differs')
    protected = ROOT / 'artifacts/merged-performance-preserved-identities-20261112.json'; record(protected)
    for entry in load(protected):
        verify(ROOT / entry['path'], entry['sha256'])
    verify(ROOT / 'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe',
           'e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    result = dict(state='current_scoped_rz_O2_O3_and_native_gameplay_verified_performance_pending',
                  verified_hashes=len(hashes), sha256=hashes, source_files=len(frozen_source['files']),
                  exact_lanes_per_optimization=lanes, scope_checks_per_optimization=1014,
                  double_operations_per_optimization=52000000, O3_executables=7, games=games, hc_hotspots=hotspots,
                  executable_sha256=EXPECTED_EXE, runtime_candidate='SPU_FLOAT_RZ=1; FORCE off; same frozen r9',
                  ordinary_play_preview_already_requests_rz1=True, new_native_C_optimization=False,
                  future_comparison_baseline='Hold SPU_FLOAT_RZ=1 on both arms; keep the research CLI default0 for compatibility.',
                  performance_validated=False, unique_game_frames_proven=False, goal_complete=False,
                  limitations=['O2/O3 arithmetic and selected native geometry oracles plus three functional gameplay regressions; not every job/input or full-flow/audio acceptance.',
                               'O3 compiler frontend verified; oracle switches are not an assertion that every game translation unit has identical compiler arguments.',
                               'SDK tracked head/diff matches the r9 build; selected runtime/oracle/generated inputs frozen, not a full game source distribution.',
                               'Profile counts include waits and suspension, and busy-host separated windows do not prove FPS/CPU percentage improvement.',
                               'No stable-host alternating A/B or foreground unique-game-frame provenance; research CLI default remains zero.',
                               'RZ1 already exists in the ordinary play-preview entry; this work aligns research configuration and does not establish a new native C optimization.'])
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2); f.write('\n')
    print(json.dumps(dict(state=result['state'], verified_hashes=len(hashes), games=len(games), performance_validated=False)))


if __name__ == '__main__':
    main()
