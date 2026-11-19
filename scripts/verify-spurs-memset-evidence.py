"""Recheck frozen real-runner and r9 native gameplay evidence, without FPS claims."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'artifacts/performance-research'


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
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
            raise ValueError('Hash mismatch: ' + str(path))
        hashes[str(path.resolve().relative_to(ROOT))] = sha

    def record(path):
        verify(path, digest(path))

    def execution(bundle, label):
        folder = BASE / bundle / 'runs' / label
        result = load(folder / 'result.json')
        if result['exit_code'] or result['interrupted'] or result['selected_source_changed_during_command'] or result['tracked_source_changed_during_command']:
            raise ValueError('Failed or drifting execution: ' + str(folder))
        for name, entry in result['logs'].items():
            verify(folder / name, entry['sha256'])
        record(folder / 'result.json')
        record(folder / 'command.json')
        return result['host']['idle_screen']

    oracle = ROOT / 'artifacts/spu-job-memset-oracle-20261113-03'
    result = load(oracle / 'report.json')
    record(oracle / 'report.json')
    for name, sha in result['sha256'].items():
        verify(oracle / name, sha)
    for key in ('full_state_identical', 'nested_outer_preserved', 'allocator_failure_and_busy_fallback',
                'simultaneous_worker_context_and_ls_isolation', 'global_snapshot_completions_serialized'):
        if result[key] is not True:
            raise ValueError('Incomplete runner coverage: ' + key)
    states = set()
    for mode in ('baseline', 'discard', 'memset'):
        row = result['modes'][mode]
        if row['result']['generations'] != 64 or row['result']['performance_validated']:
            raise ValueError('Incorrect runner scope')
        verify(oracle / mode / 'states.bin', row['state_sha256'])
        verify(oracle / mode / 'spurs-job-oracle.exe', row['executable_sha256'])
        states.add(row['state_sha256'])
        if 'spurs job stack: 37 passed, 0 failed' not in (oracle / mode / 'stdout.log').read_text(encoding='utf-8-sig'):
            raise ValueError('Legacy stack regression absent')
    if len(states) != 1 or result['modes']['memset']['result']['discard_calls'] or result['modes']['discard']['result']['discard_calls'] < 62:
        raise ValueError('Reset mode or byte comparison differs')
    execution('spu-job-memset-oracle-20261113-01', 'oracle-03')

    frozen = ROOT / 'artifacts/vertex-compute-game-avx2-20261113-r9'
    manifest = load(frozen / 'manifest.json')
    record(frozen / 'manifest.json')
    verify(frozen / 'DSIgnitionProbe.exe', manifest['executable_sha256'])
    verify(frozen / 'DSIgnitionProbe.pdb', manifest['pdb_sha256'])
    for name, sha in manifest['selected_source_sha256'].items():
        verify(ROOT / name, sha)
        verify(frozen / 'source' / name, sha)
    for key in ('PORT_SPURS_JOB_CONTEXT_REUSE', 'PORT_SPURS_JOB_REUSE_LS_MEMSET', 'PORT_SPURS_JOB_LS_SNAPSHOT'):
        if manifest['build_options'][key] not in ('ON', 'True', '1'):
            raise ValueError('Required isolated SPURS option absent: ' + key)
    audit = load(frozen / 'cpu-isa-audit.json')
    record(frozen / 'cpu-isa-audit.json')
    if audit['executable_sha256'] != manifest['executable_sha256'] or audit['avx512_candidate_count']:
        raise ValueError('Wrong ISA audit')
    obj = frozen / 'native-objects/spurs_job.c.obj'
    record(obj)
    nm = Path(os.environ['LOCALAPPDATA']) / 'Programs/LLVM/bin/llvm-nm.exe'
    symbols = subprocess.run([str(nm), '--undefined-only', str(obj)], check=True, capture_output=True, text=True).stdout
    if 'DiscardVirtualMemory' in symbols or 'memset' not in symbols or 'spu_mfc_release' not in symbols or 'spu_coh_unregister' not in symbols:
        raise ValueError('Unexpected production object reset/cleanup references')
    execution('spu-job-memset-reuse-20261113-01', 'build-r9-01')

    games = []
    for code, case in (('hc', 'HardwareCrack'), ('tr', 'TraceRoute'), ('so', 'SystemOverride')):
        bundle = 'spu-job-memset-' + code + '-20261113-01'
        folder = ROOT / 'artifacts' / bundle
        archive = folder / 'session'
        report = load(archive / 'report.json')
        record(archive / 'report.json')
        for name, entry in report['files'].items():
            verify(archive / name, entry['sha256'])
        if report['case'] != case or report['state'] != 'actual_game_compute_disabled_control_clean_passed' or not report['gameplay_acceptance'] or report['executable_sha256'] != manifest['executable_sha256'] or report['dimensions'] != [3840, 2160] or float(report['speed_control']) != 1:
            raise ValueError('Native gameplay identity or acceptance differs')
        if report['debug_device'] or report['info_queue_requested'] or report['compute_enabled'] or report['stats'] or report['performance_validated'] or report['unique_game_frames_proven']:
            raise ValueError('Incorrect clean CPU path or performance claim')
        mode = load(folder / 'spurs-mode-validation.json')
        record(folder / 'spurs-mode-validation.json')
        if not mode['context_reuse'] or mode['ls_reset'] != 'memset' or not mode['completed_ls_snapshot'] or mode['actual_worker_markers'] < 1:
            raise ValueError('Actual reset mode marker absent')
        session = load(archive / 'session.json')
        err_path = archive / 'session-files' / Path(session['stderr']).name
        verify(err_path, mode['stderr_sha256'])
        err = err_path.read_text(encoding='utf-8-sig', errors='replace')
        out = (archive / 'session-files' / Path(session['stdout']).name).read_text(encoding='utf-8-sig', errors='replace')
        if '[VTX-COMPUTE] enabled=0' not in err or '[D3D12] Debug layer disabled' not in out or '[D3D12-IQ]' in err or 'ls_reset=discard' in err or re.search(r'D3D12 (?:ERROR|CORRUPTION)', out + err):
            raise ValueError('Runtime mode/error evidence differs')
        measured = load(archive / 'measurement/report.json')
        p = load(archive / 'measurement-inputs' / Path(measured['measurement']['path']).name)
        if measured['guest_memory_writes'] or p['seconds'] != 10 or p['count'] < 5 or any(float(s['speed']) != 1 for s in p['samples']):
            raise ValueError('Native measured-window acceptance absent')
        if code == 'tr':
            if measured['outcome'] != 'Native course interval measured; stress input and requested samplers completed':
                raise ValueError('Native course acceptance absent')
            for key in ('pause_verified_before_sampling', 'pause_verified_after_measurement'):
                pause = measured[key]
                if pause['before']['course'] != pause['after']['course']:
                    raise ValueError('Native course pause check differs')
            motion = measured['running_motion_verified_before_measurement']
            if motion['after']['course'] <= motion['before']['course']:
                raise ValueError('Native course did not advance')
        elif measured['profile_before_sha256'] != measured['profile_after_sha256'] or 'verified' not in measured['outcome'].lower():
            raise ValueError('Native paired-state/profile acceptance absent')
        bitmaps = list((archive / 'captures').rglob('backbuffer.bmp'))
        if not bitmaps:
            raise ValueError('Native captures absent')
        for bitmap in bitmaps:
            with bitmap.open('rb') as f:
                header = f.read(26)
            if header[:2] != b'BM' or struct.unpack_from('<i', header, 18)[0] != 3840 or abs(struct.unpack_from('<i', header, 22)[0]) != 2160:
                raise ValueError('Actual capture dimensions differ')
        games.append(dict(case=case, profile=report['profile'], host_idle_screen=execution(bundle, 'gameplay-01'),
                          native_outcome=measured['outcome'], reset_worker_initialization_markers=mode['actual_worker_markers']))

    stack_folder = BASE / 'spu-job-memset-hc-20261113-01'
    stacks = load(stack_folder / 'stacks.json')
    record(stack_folder / 'stacks.json')
    if stacks['executable_sha256'] != manifest['executable_sha256'] or stacks['pdb_sha256'] != manifest['pdb_sha256']:
        raise ValueError('Wrong stack executable/PDB identity')
    execution(stack_folder.name, 'symbolize')
    archive = ROOT / 'artifacts/spu-job-memset-hc-20261113-01/session'
    hc_session = load(archive / 'session.json')
    measured = load(archive / 'measurement/report.json')
    samples = load(archive / 'measurement-inputs' / Path(stacks['measurement']).name)
    verify(archive / 'measurement-inputs' / Path(stacks['measurement']).name, stacks['measurement_sha256'])
    cpu = {t['tid']: t for t in samples['cpu_threads']}
    sampler_identity = BASE / 'vertex-cpu-control-clean-hc-20261113-01/baseline/identity.json'
    sampler = load(sampler_identity)
    record(sampler_identity)
    for entry in sampler['files'].values():
        if isinstance(entry, dict) and 'frozen' in entry:
            verify(ROOT / entry['frozen'], entry['sha256'])
    hotspots = []
    for thread in stacks['threads']:
        report = load(archive / 'measurement-inputs' / Path(thread['report']).name)
        sampling = report['sampling']
        if sampling['pid'] != hc_session['pid'] or report['session']['stamp'] != hc_session['stamp'] or sampling['sampler_sha256'] != sampler['files']['executable']['sha256'] or sampling['cpu_time_query_failures'] or sampling['mode'] != 'snapshot-stack-unwind' or thread['samples_in_window'] < 100:
            raise ValueError('Stack scope/coverage differs')
        with (archive / 'measurement-inputs' / Path(sampling['timeline_file']).name).open(encoding='utf-8-sig') as f:
            if sum(1 for _ in csv.DictReader(f)) != sampling['samples']:
                raise ValueError('Raw stack sample count differs')
        hotspots.append(dict(tid=thread['tid'], cpu=cpu.get(thread['tid']), samples=thread['samples_in_window'],
                             max_suspend_ms=thread['max_suspend_ms'], leaf=thread['leaf_function_counts'][:10]))
    preserved = ROOT / 'artifacts/merged-performance-preserved-identities-20261112.json'
    record(preserved)
    for entry in load(preserved):
        verify(ROOT / entry['path'], entry['sha256'])
    verify(ROOT / 'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe',
           'e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    final = dict(state='spurs_memset_real_runner_and_native_gameplay_verified_performance_pending',
                 verified_hashes=len(hashes), sha256=hashes, executable_sha256=manifest['executable_sha256'],
                 runner_state_sha256=next(iter(states)), games=games, hc_hotspots=hotspots,
                 production_object_no_discard_reference=True, performance_validated=False,
                 llvm_nm_sha256=digest(nm),
                 unique_game_frames_proven=False, goal_complete=False,
                 limitations=['Synthetic guest entries validate real runner state/ownership, not every real SPURS kernel result.',
                              '64 generations compare full LS and all architectural object bytes except physical LS storage/pointer.',
                              'Worker isolation uses overlapping execution with serialized global snapshot completion; no concurrent-reader guarantee.',
                              'Mode markers report worker initialization attempts, not completed job counts or allocation success counters.',
                              'Three native gameplay regressions and one profiled HC window are not alternating stable-host A/B.',
                              'Wall-clock stack counts include waits and suspension; no function CPU percentage or FPS gain claim.'])
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(final, f, indent=2)
        f.write('\n')
    print(json.dumps(dict(state=final['state'], verified_hashes=len(hashes), games=len(games), performance_validated=False)))


if __name__ == '__main__':
    main()
