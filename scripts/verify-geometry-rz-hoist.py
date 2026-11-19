"""Verify current closed-leaf C specialization, native state and game evidence."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'artifacts/performance-research'
CASE = ROOT / 'artifacts/geometry-rz-hoist-20261113-01'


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
        r = load(folder / 'result.json')
        if r['exit_code'] or r['interrupted'] or r['selected_source_changed_during_command'] or r['tracked_source_changed_during_command']:
            raise ValueError('Failed/drifting execution: ' + str(folder))
        for name, entry in r['logs'].items():
            verify(folder / name, entry['sha256'])
        record(folder / 'result.json'); record(folder / 'command.json')
        return r

    tree(CASE)
    for label in ('prototype-tests', 'generate', 'native-o3-replay', 'full-state-o3', 'build-r10', 'inspect-codegen', 'build-guards'):
        execution('geometry-rz-hoist-20261113-01', label)
    tests = load(CASE / 'correctness-o3/report.json')
    if len(tests['numeric']) != 1 or tests['numeric'][0]['vector_inputs'] != 132768 or tests['numeric'][0]['exact_and_dynamic_checks'] != 1593216 or tests['numeric'][0]['failures'] or not tests['numeric'][0]['scope_restored']:
        raise ValueError('Current numeric coverage differs')
    native, guards = tests['native']
    if any(native[k] for k in ('register_byte_differences', 'local_store_byte_differences', 'control_field_differences', 'additional_case_byte_differences')) or native['additional_reference_cases'] != 3 or native['external_channels_allowed'] or native['scoped_float_rz'] != 1 or native['host_float_state_restored'] != 1:
        raise ValueError('Native return oracle failed')
    if guards['leaf_full_context_comparisons'] != 80 or guards['failures'] or not all(guards[k] for k in ('guard_once', 'inactive_and_diagnostic_fallback', 'trampoline_and_mxcsr_equal')):
        raise ValueError('Native guard matrix incomplete')
    integration = load(CASE / 'build-guards/report.json')
    if not all(integration[k] for k in ('rz0_rejected_before_launch', 'no_game_or_output_created', 'frozen_r9_baseline_revalidated')):
        raise ValueError('Research build guards failed')
    for path in (CASE / 'correctness-o3/numeric-O3-driver.log', CASE / 'replay-o3/compiler-driver.log'):
        lines = [s for s in path.read_text(encoding='utf-8-sig', errors='replace').splitlines() if '"-cc1"' in s]
        if not lines or any(not re.findall(r'"(-O[0-3sz])"', s) or re.findall(r'"(-O[0-3sz])"', s)[-1] != '-O3' for s in lines):
            raise ValueError('Actual O3 frontend absent')

    frozen = ROOT / 'artifacts/vertex-compute-game-avx2-20261113-r10'
    manifest = load(frozen / 'manifest.json'); tree(frozen)
    expected = '05b88d4ea66a4a63ae618f1815a1919316ec60fcc80ae90400227df5e5e7a6f7'
    verify(frozen / 'DSIgnitionProbe.exe', expected)
    verify(frozen / 'DSIgnitionProbe.pdb', manifest['pdb_sha256'])
    if manifest['executable_sha256'] != expected or not manifest['research_geometry_rz_hoist'] or manifest['build_options']['PORT_SPU_X86_FLOAT_RZ_FORCE'] not in ('OFF', 'False', '0'):
        raise ValueError('Unexpected r10 identity/contract')
    for name, sha in manifest['selected_source_sha256'].items():
        verify(frozen / 'source' / name, sha)
    for name, sha in manifest['generated_geometry_rz_sha256'].items():
        verify(frozen / 'generated_geometry_leaf_rz' / name, sha)
    generated = load(frozen / 'generated_geometry_leaf_rz/generation-report.json')
    prototype = load(CASE / 'generated/generation-report.json')
    verify(CASE / 'generated/spu_recomp.c', generated['generated_sha256'])
    if generated['generated_sha256'] != prototype['generated_sha256'] or tests['prototype_sha256'] != generated['generated_sha256'] or generated['original_files_modified'] or tests['production_modified']:
        raise ValueError('Tested/generated source or isolation differs')
    verify(frozen / 'source/tools/ps3recomp/runtime/spu/spu_helpers.h', tests['helper_sha256'])
    baseline_source = ROOT / 'artifacts/scoped-rz-source-20261113-01/source/port/ds-ignition/build-vertex-compute-game-avx2-20261113/generated_geometry_leaf/spu_recomp.c'
    verify(baseline_source, generated['parent_generated_sha256'])
    audit = load(frozen / 'cpu-isa-audit.json')
    if audit['executable_sha256'] != expected or audit['avx512_candidate_count'] or audit['decoded_instructions'] < 100000:
        raise ValueError('ISA audit differs')
    baseline = load(ROOT / 'artifacts/vertex-compute-game-avx2-20261113-r9/manifest.json')
    record(ROOT / 'artifacts/vertex-compute-game-avx2-20261113-r9/manifest.json')
    verify(ROOT / 'artifacts/vertex-compute-game-avx2-20261113-r9/DSIgnitionProbe.pdb', baseline['pdb_sha256'])
    differences = sorted(k for k in manifest['build_options'].keys() | baseline['build_options'].keys()
                         if k.startswith(('PORT_', 'PS3RECOMP_')) and manifest['build_options'].get(k) != baseline['build_options'].get(k))
    if differences != ['PORT_GEOMETRY_LEAF_RZ_HOIST']:
        raise ValueError('Unexpected build-option difference')
    codegen = load(CASE / 'codegen/report.json')
    production_argv = load(CASE / 'codegen/r10-driver-argv.json')
    if any('DSIGN_GEOMETRY_RZ_HOIST_TEST' in arg for arg in production_argv):
        raise ValueError('Test-only per-leaf counters leaked into the production candidate')
    for row in codegen['variants'].values():
        if row['frontend']['optimization'] != ['-O3']:
            raise ValueError('Production geometry frontend differs')
    if any(row['optimization'] != ['-O3'] for row in codegen['arithmetic_recipes'].values()):
        raise ValueError('Compiler recipe mapping differs')
    if codegen['variants']['r10']['functions']['dsign_geometry_leaf_rz_active']['active_relocation_mentions']:
        raise ValueError('Specialized body still directly references active TLS symbol')

    games = []
    for code, case in (('hc', 'HardwareCrack'), ('tr', 'TraceRoute'), ('so', 'SystemOverride')):
        bundle = 'geometry-rz-hoist-' + code + '-20261113-01'
        folder = ROOT / 'artifacts' / bundle; archive = folder / 'session'
        report = load(archive / 'report.json'); record(archive / 'report.json')
        for name, entry in report['files'].items():
            verify(archive / name, entry['sha256'])
        request = load(folder / 'request.json'); record(folder / 'request.json')
        session = load(archive / 'session.json')
        if report['case'] != case or report['state'] != 'actual_game_compute_disabled_control_clean_passed' or not report['gameplay_acceptance'] or report['executable_sha256'] != expected or report['dimensions'] != [3840, 2160] or float(report['speed_control']) != 1:
            raise ValueError('Actual native gameplay acceptance differs')
        if report['compute_enabled'] or report['debug_device'] or report['info_queue_requested'] or report['stats'] or report['performance_validated'] or report['unique_game_frames_proven']:
            raise ValueError('Unexpected renderer/performance scope')
        if not request['research_geometry_rz_hoist'] or request['spu_float_rz'] != '1' or request['executable_origin'] != 'owned_frozen_artifact_copy' or session['executable'] != request['executable'] or session['pdb_sha256'] != manifest['pdb_sha256']:
            raise ValueError('Actual candidate process/contract differs')
        for key in ('PORT_GEOMETRY_LEAF_RZ_HOIST', 'PORT_SPURS_JOB_CONTEXT_REUSE', 'PORT_SPURS_JOB_REUSE_LS_MEMSET', 'PORT_SPURS_JOB_LS_SNAPSHOT'):
            if session['build_options'][key] not in ('ON', 'True', '1'):
                raise ValueError('Required actual build option absent: ' + key)
        verify(Path(session['executable']), expected)
        verify(Path(session['executable']).with_suffix('.pdb'), manifest['pdb_sha256'])
        rz = load(folder / 'rz-mode-validation.json'); record(folder / 'rz-mode-validation.json')
        spurs = load(folder / 'spurs-mode-validation.json'); record(folder / 'spurs-mode-validation.json')
        if rz['requested'] != '1' or rz['force_build'] or not rz['actual_scope_markers'] or not spurs['context_reuse'] or not spurs['completed_ls_snapshot'] or spurs['ls_reset'] != 'memset':
            raise ValueError('Actual RZ/reset/snapshot differs')
        err_path = archive / 'session-files' / Path(session['stderr']).name
        verify(err_path, rz['stderr_sha256'])
        markers = re.findall(r'^\[spu-x86-rz\] requested=([01]) active=([01]) mxcsr=([0-9A-Fa-f]{8})$', err_path.read_text(encoding='utf-8-sig', errors='replace'), re.M)
        if not markers or any((a, b, int(c, 16)) != ('1', '1', 0xFFC0) for a, b, c in markers):
            raise ValueError('Actual scoped mode not proven')
        measured = load(archive / 'measurement/report.json')
        samples = load(archive / 'measurement-inputs' / Path(measured['measurement']['path']).name)
        if measured['guest_memory_writes'] or samples['seconds'] != 10 or samples['count'] < 5 or any(float(s['speed']) != 1 for s in samples['samples']):
            raise ValueError('Native measured-window state differs')
        if code == 'tr':
            if measured['outcome'] != 'Native course interval measured; stress input and requested samplers completed':
                raise ValueError('Native course interval acceptance absent')
            for key in ('pause_verified_before_sampling', 'pause_verified_after_measurement'):
                if measured[key]['before']['course'] != measured[key]['after']['course']:
                    raise ValueError('Course pause verification absent')
            motion = measured['running_motion_verified_before_measurement']
            if motion['after']['course'] <= motion['before']['course']:
                raise ValueError('Course did not advance')
        elif measured['profile_before_sha256'] != measured['profile_after_sha256'] or 'verified' not in measured['outcome'].lower():
            raise ValueError('Native paired-state/profile acceptance absent')
        captures = list((archive / 'captures').rglob('backbuffer.bmp'))
        if not captures:
            raise ValueError('Native capture absent')
        for path in captures:
            with path.open('rb') as f:
                header = f.read(26)
            if header[:2] != b'BM' or struct.unpack_from('<i', header, 18)[0] != 3840 or abs(struct.unpack_from('<i', header, 22)[0]) != 2160:
                raise ValueError('Actual backbuffer dimensions differ')
        run = execution(bundle, 'gameplay-stack' if code == 'hc' else 'gameplay')
        games.append(dict(case=case, profile=report['profile'], native_outcome=measured['outcome'], host_idle_screen=run['host']['idle_screen']))

    stack_file = BASE / 'geometry-rz-hoist-hc-20261113-01/stacks.json'
    stacks = load(stack_file); record(stack_file); execution('geometry-rz-hoist-hc-20261113-01', 'symbolize')
    if stacks['executable_sha256'] != expected or stacks['pdb_sha256'] != manifest['pdb_sha256']:
        raise ValueError('Wrong stack EXE/PDB identity')
    archive = ROOT / 'artifacts/geometry-rz-hoist-hc-20261113-01/session'
    hc_session = load(archive / 'session.json')
    samples = load(archive / 'measurement-inputs' / Path(stacks['measurement']).name)
    verify(archive / 'measurement-inputs' / Path(stacks['measurement']).name, stacks['measurement_sha256'])
    sampler_path = BASE / 'vertex-cpu-control-clean-hc-20261113-01/baseline/identity.json'
    sampler = load(sampler_path); record(sampler_path)
    for entry in sampler['files'].values():
        if isinstance(entry, dict) and 'frozen' in entry:
            verify(ROOT / entry['frozen'], entry['sha256'])
    cpu = {t['tid']: t for t in samples['cpu_threads']}; hotspots = []; fast_samples = 0
    for thread in stacks['threads']:
        raw_report = load(archive / 'measurement-inputs' / Path(thread['report']).name); raw = raw_report['sampling']
        if raw['pid'] != hc_session['pid'] or raw_report['session']['stamp'] != hc_session['stamp'] or raw['sampler_sha256'] != sampler['files']['executable']['sha256'] or raw['cpu_time_query_failures'] or thread['samples_in_window'] < 100:
            raise ValueError('Raw sampler identity/coverage differs')
        with (archive / 'measurement-inputs' / Path(raw['timeline_file']).name).open(encoding='utf-8-sig') as f:
            if sum(1 for _ in csv.DictReader(f)) != raw['samples']:
                raise ValueError('Raw stack sample count differs')
        inclusive = {x['function']: x['samples'] for x in thread['inclusive_function_counts']}
        fast_samples += inclusive.get('dsign_geometry_leaf_rz_active', 0)
        hotspots.append(dict(tid=thread['tid'], cpu=cpu.get(thread['tid']), samples=thread['samples_in_window'],
                             max_suspend_ms=thread['max_suspend_ms'], specialized_inclusive_samples=inclusive.get('dsign_geometry_leaf_rz_active', 0),
                             leaf=thread['leaf_function_counts'][:12]))
    if not fast_samples:
        raise ValueError('Actual specialized leaf execution unproven')
    preserved = ROOT / 'artifacts/merged-performance-preserved-identities-20261112.json'; record(preserved)
    for entry in load(preserved):
        verify(ROOT / entry['path'], entry['sha256'])
    verify(ROOT / 'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe', 'e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    verify(ROOT / 'artifacts/vertex-compute-game-avx2-20261113-r9/DSIgnitionProbe.exe', '54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160')
    result = dict(state='r10_closed_leaf_C_specialization_verified_performance_pending', verified_hashes=len(hashes), sha256=hashes,
                  executable_sha256=expected, generated_sha256=generated['generated_sha256'], option_differences=differences,
                  numeric_checks=1593216, native_full_context_cases=80, actual_specialized_inclusive_samples=fast_samples,
                  production_test_counters=False,
                  games=games, hc_hotspots=hotspots, codegen=codegen['variants'],
                  compiler_recipe_correction='Current clang-cl CL /O2 and explicit /clang:-O3 both select LLVM O3; earlier two-level labels denote recipes.',
                  performance_validated=False, unique_game_frames_proven=False, goal_complete=False,
                  limitations=['Existing closed-leaf specialization reused on current r9/RZ1 baseline, not a newly invented algorithm.',
                               'Conditional equivalence under audited helper/scope contract, numeric inputs and native captures; not all title inputs or full-flow/audio acceptance.',
                               'Instruction counts and TLS relocation mentions are static code observations, not execution proportions or FPS.',
                               'Wall-clock stacks include waits/suspension; busy-host separate runs are not stable-host alternating A/B or unique-frame proof.'])
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2); f.write('\n')
    print(json.dumps(dict(state=result['state'], verified_hashes=len(hashes), specialized_samples=fast_samples, performance_validated=False)))


if __name__ == '__main__':
    main()
