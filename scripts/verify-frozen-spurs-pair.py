"""Recheck independent frozen launch identity and native HC functionality."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'artifacts/performance-research'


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
            raise ValueError('Identity mismatch: ' + str(path))
        hashes[str(path.resolve().relative_to(ROOT))] = sha

    def record(path):
        verify(path, digest(path))

    def execution(bundle, label):
        path = BASE / bundle / 'runs' / label
        result = load(path / 'result.json')
        if result['exit_code'] or result['interrupted'] or result['selected_source_changed_during_command'] or result['tracked_source_changed_during_command']:
            raise ValueError('Failed or drifting execution: ' + str(path))
        for name, entry in result['logs'].items():
            verify(path / name, entry['sha256'])
        record(path / 'result.json'); record(path / 'command.json')
        return result['host']['idle_screen']

    execution('frozen-spurs-identity-20261113-01', 'prepare-r8')
    execution('frozen-spurs-identity-20261113-01', 'prepare-r9')
    execution('frozen-spurs-identity-20261113-01', 'rejection-tests-final')
    rejection = ROOT / 'artifacts/frozen-spurs-identity-tests-20261113-02'
    rejected = load(rejection / 'report.json')
    negative_count = sum('rejection' in case for case in rejected['cases'])
    if rejected['count'] != 16 or negative_count != 15 or not rejected['synthetic_only'] or not rejected['no_test_executable_run']:
        raise ValueError('Identity failure coverage differs')
    for path in rejection.rglob('*'):
        if path.is_file():
            record(path)
    host_path = ROOT / 'artifacts/frozen-spurs-pair-host-20261113-01.json'
    host = load(host_path); record(host_path)
    execution('frozen-spurs-pair-20261113-01', 'host-screen')
    modes = []
    manifests = []
    reference_flags = reference_plan = reference_profile = None
    for version, suffix, expected_sha in (
            ('r8', 'vfa', '176940ef084fd35b0499bee982ad3e0e64e64b8de3ab81fb131d9af36b020782'),
            ('r9', 'vfb', '54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160')):
        frozen = ROOT / ('artifacts/vertex-compute-game-avx2-20261113-' + version)
        manifest = load(frozen / 'manifest.json'); record(frozen / 'manifest.json')
        manifests.append(manifest)
        stage = ROOT / 'port/ds-ignition' / ('probe-freeze-' + manifest['name'])
        identity = load(stage / 'frozen-build.json'); record(stage / 'frozen-build.json')
        if manifest['executable_sha256'] != expected_sha or identity['frozen_directory'] != str(frozen.resolve()) or identity['selected_source_sha256'] != manifest['selected_source_sha256']:
            raise ValueError('Unexpected original/staged identity')
        expected_files = {'DSIgnitionProbe.exe': expected_sha, 'DSIgnitionProbe.pdb': manifest['pdb_sha256'],
                          'CMakeCache.txt': digest(frozen / 'CMakeCache.txt'),
                          'frozen-manifest.json': digest(frozen / 'manifest.json')}
        if identity['stage_files'] != expected_files or identity['frozen_manifest_sha256'] != expected_files['frozen-manifest.json']:
            raise ValueError('Staged input inventory differs')
        for name, sha in expected_files.items():
            verify(stage / name, sha)
            if name != 'frozen-manifest.json':
                verify(frozen / name, sha)
        for name, sha in manifest['selected_source_sha256'].items():
            path = (frozen / 'source' / name).resolve()
            if not path.is_relative_to((frozen / 'source').resolve()):
                raise ValueError('Frozen source path escapes')
            verify(path, sha)
        options = dict(re.findall(r'^([A-Za-z0-9_]+):[^=]+=(.*)$', (stage / 'CMakeCache.txt').read_text(encoding='utf-8-sig'), re.M))
        if options != manifest['build_options']:
            raise ValueError('Staged cache semantics differ')
        audit = load(frozen / 'cpu-isa-audit.json')
        verify(frozen / 'cpu-isa-audit.json', identity['isa_audit_sha256'])
        if audit['executable_sha256'] != expected_sha or audit['avx512_candidate_count'] or audit['decoded_instructions'] < 100000:
            raise ValueError('Wrong ISA proof')
        bundle = 'frozen-spurs-' + version + '-hc-20261113-01'
        folder = ROOT / 'artifacts' / bundle
        request = load(folder / 'request.json'); record(folder / 'request.json')
        provenance = request['frozen_provenance']
        if request['executable_origin'] != 'owned_frozen_artifact_copy' or request['executable'] != str(stage / 'DSIgnitionProbe.exe') or request['profile'] != 'hc-stress-120-' + suffix + '-20261113':
            raise ValueError('Launch did not use the expected independent copy')
        verify(Path(provenance['identity']), provenance['identity_sha256'])
        if provenance['source_validation'] != 'frozen_selected_sources' or provenance['frozen_manifest_sha256'] != digest(frozen / 'manifest.json'):
            raise ValueError('Frozen source provenance absent')
        expected_drift = [] if version == 'r9' else ['port/ds-ignition/CMakeLists.txt', 'scripts/build-merged-performance-preview.ps1', 'tools/ps3recomp/runtime/spu/spurs_job.c']
        if provenance['current_source_differences'] != expected_drift or provenance['current_source_matches_frozen'] != (not expected_drift):
            raise ValueError('Worktree drift was not recorded accurately')
        archive = folder / 'session'; report = load(archive / 'report.json'); record(archive / 'report.json')
        for name, entry in report['files'].items():
            verify(archive / name, entry['sha256'])
        if report['state'] != 'actual_game_compute_disabled_control_clean_passed' or not report['gameplay_acceptance'] or report['executable_sha256'] != expected_sha or report['dimensions'] != [3840, 2160] or float(report['speed_control']) != 1:
            raise ValueError('Native identity/functionality absent')
        if report['compute_enabled'] or report['debug_device'] or report['info_queue_requested'] or report['stats'] or report['performance_validated'] or report['unique_game_frames_proven']:
            raise ValueError('Unexpected renderer/performance scope')
        session = load(archive / 'session.json')
        if session['executable'] != request['executable'] or session['pdb_sha256'] != manifest['pdb_sha256']:
            raise ValueError('Actual process/PDB differs')
        spurs = load(folder / 'spurs-mode-validation.json'); record(folder / 'spurs-mode-validation.json')
        enabled = version == 'r9'
        if spurs['context_reuse'] != enabled or not spurs['completed_ls_snapshot'] or bool(spurs['actual_worker_markers']) != enabled:
            raise ValueError('Actual SPURS mode differs')
        for key in ('PORT_SPURS_JOB_CONTEXT_REUSE', 'PORT_SPURS_JOB_REUSE_LS_MEMSET'):
            if (session['build_options'].get(key) in ('ON', 'True', '1')) != enabled:
                raise ValueError('Actual cache build flag differs')
        flags = {k: session['flags'].get(k) for k in ('D3D12_IGNITION_SCALE', 'DSIGN_GEOMETRY_LEAF', 'DSIGN_DYNAMIC_KERNEL', 'SPU_FLOAT_RZ', 'RSX_VERTEX_COMPUTE', 'RSX_VERTEX_COMPUTE_VALIDATE', 'D3D12_DBG', 'D3D12_IQ')}
        if flags['DSIGN_GEOMETRY_LEAF'] != '244' or flags['RSX_VERTEX_COMPUTE'] != '0' or flags['D3D12_IQ'] is not None:
            raise ValueError('Wrong native CPU clean flags')
        measured = load(archive / 'measurement/report.json')
        samples = load(archive / 'measurement-inputs' / Path(measured['measurement']['path']).name)
        if measured['guest_memory_writes'] or measured['profile_before_sha256'] != measured['profile_after_sha256'] or 'verified' not in measured['outcome'].lower() or samples['seconds'] != 10 or samples['count'] < 5 or any(float(x['speed']) != 1 for x in samples['samples']):
            raise ValueError('Native HC paired-state acceptance absent')
        if reference_flags is None:
            reference_flags, reference_plan, reference_profile = flags, measured['plan'], measured['profile_before_sha256']
        elif (flags, measured['plan'], measured['profile_before_sha256']) != (reference_flags, reference_plan, reference_profile):
            raise ValueError('Paired native environment/plan/profile differs')
        captures = list((archive / 'captures').rglob('backbuffer.bmp'))
        if not captures:
            raise ValueError('Actual native capture absent')
        for path in captures:
            with path.open('rb') as f:
                header = f.read(26)
            if header[:2] != b'BM' or struct.unpack_from('<i', header, 18)[0] != 3840 or abs(struct.unpack_from('<i', header, 22)[0]) != 2160:
                raise ValueError('Actual backbuffer dimensions differ')
        modes.append(dict(version=version, executable=request['executable'], executable_sha256=expected_sha,
                          profile=report['profile'], current_source_differences=expected_drift,
                          host_idle_screen=execution(bundle, 'gameplay'), native_outcome=measured['outcome']))
    option_differences = sorted(k for k in manifests[0]['build_options'].keys() | manifests[1]['build_options'].keys()
                                if k.startswith(('PORT_', 'PS3RECOMP_')) and manifests[0]['build_options'].get(k) != manifests[1]['build_options'].get(k))
    if option_differences != ['PORT_SPURS_JOB_CONTEXT_REUSE', 'PORT_SPURS_JOB_REUSE_LS_MEMSET']:
        raise ValueError('Unexpected build-option difference')
    preserved = ROOT / 'artifacts/merged-performance-preserved-identities-20261112.json'; record(preserved)
    for entry in load(preserved):
        verify(ROOT / entry['path'], entry['sha256'])
    verify(ROOT / 'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe',
           'e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    final = dict(state='independent_frozen_r8_r9_launch_and_native_hc_verified_performance_pending',
                 verified_hashes=len(hashes), sha256=hashes, modes=modes, option_differences=option_differences,
                 host_screen=host['busy_summary'], host_gate_passed=host['gate']['passed'], common_flags=reference_flags,
                 identity_cases=16, rejected_identity_cases=negative_count,
                 performance_validated=False, unique_game_frames_proven=False, goal_complete=False,
                 limitations=['Two functional launches, not stable-host alternating ABBA or unique-game-frame/FPS proof.',
                              'The frozen-source launch mode records current source drift explicitly; it never claims the current worktree built r8.',
                              'Synthetic negative-test files are not executable PE images and were never run.'])
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(final, f, indent=2); f.write('\n')
    print(json.dumps(dict(state=final['state'], verified_hashes=len(hashes), performance_validated=False)))


if __name__ == '__main__':
    main()
