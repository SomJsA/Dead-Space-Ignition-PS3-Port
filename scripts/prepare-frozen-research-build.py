"""Prepare or verify an owned Probe copy from an immutable research artifact."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for data in iter(lambda: f.read(1024 * 1024), b''):
            h.update(data)
    return h.hexdigest()


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def checked_child(folder, relative):
    child = (folder / relative).resolve()
    if not child.is_relative_to(folder.resolve()):
        raise ValueError('Manifest path leaves its source tree: ' + relative)
    return child


def check_hash(path, expected):
    if digest(path) != expected:
        raise ValueError('Frozen identity mismatch: ' + str(path))


def cache_options(path):
    options = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        match = re.match(r'^([A-Za-z0-9_]+):[^=]+=(.*)$', line)
        if match:
            options[match[1]] = match[2]
    return options


def prepare(frozen, name):
    frozen = frozen.resolve()
    if not frozen.is_relative_to((ROOT / 'artifacts').resolve()):
        raise ValueError('Frozen build must belong to workspace artifacts')
    if not re.fullmatch(r'probe-freeze-[A-Za-z0-9_-]+', name):
        raise ValueError('Expected an isolated probe-freeze stage name')
    manifest_path = frozen / 'manifest.json'
    manifest = load(manifest_path)
    if manifest['kind'] != 'Merged performance preview; not a play release' or manifest['name'] != frozen.name:
        raise ValueError('Unexpected frozen research manifest')
    if not manifest.get('research_vertex_compute') or not manifest['completed_ls_snapshot'] or manifest['cpu_target'] != 'avx2-fma':
        raise ValueError('Expected an AVX2 vertex research build with retained LS snapshots')
    expected = {'DSIgnitionProbe.exe': manifest['executable_sha256'],
                'DSIgnitionProbe.pdb': manifest['pdb_sha256'],
                'CMakeCache.txt': digest(frozen / 'CMakeCache.txt'),
                'frozen-manifest.json': digest(manifest_path)}
    for file in ('DSIgnitionProbe.exe', 'DSIgnitionProbe.pdb'):
        check_hash(frozen / file, expected[file])
    if cache_options(frozen / 'CMakeCache.txt') != manifest['build_options']:
        raise ValueError('Frozen cache options differ from the manifest')
    hoist = manifest['build_options'].get('PORT_GEOMETRY_LEAF_RZ_HOIST') in ('ON', 'True', '1')
    if hoist != bool(manifest.get('research_geometry_rz_hoist')):
        raise ValueError('Geometry hoist research mode differs')
    lineage = manifest['build_options'].get('PORT_RSX_FRAME_LINEAGE') in ('ON', 'True', '1')
    packed=manifest['build_options'].get('PORT_RSX_VERTEX_PACKED_SIMD') in ('ON','True','1')
    if packed!=bool(manifest.get('research_vertex_packed_simd')):
        raise ValueError('Frozen packed normalization mode differs')
    if packed and not manifest.get('research_vertex_fetch_simd'):
        raise ValueError('Packed normalization requires the frozen SIMD proof')
    if manifest.get('research_vertex_fetch_simd'):
        proof_hash=manifest.get('vertex_simd_compile_command_sha256')
        if manifest['build_options'].get('PORT_RSX_VERTEX_SIMD') not in ('ON','True','1') or not proof_hash:
            raise ValueError('Frozen vertex SIMD mode/proof missing')
        check_hash(frozen/'vertex-simd-compile-command.json',proof_hash)
        proof=load(frozen/'vertex-simd-compile-command.json')
        if proof.get('instrumented_units')!=1 or proof.get('source')!='rsx_vertex_fetch.c' or '-DRSX_VERTEX_FETCH_SIMD=1' not in proof.get('command','') or 'mssse3' not in proof.get('command',''):
            raise ValueError('Frozen vertex SIMD actual compile command differs')
        expected['vertex-simd-compile-command.json']=proof_hash
        if packed and (not proof.get('packed_normalized') or proof['command'].count('-DRSX_VERTEX_PACKED_SIMD=1')!=1):
            raise ValueError('Frozen packed normalization actual compile command missing')
        required={'tools/ps3recomp/libs/video/rsx_vertex_fetch.c','tools/ps3recomp/libs/video/rsx_vertex_simd.h'}
        if not required.issubset({p.replace('\\','/') for p in manifest['selected_source_sha256']}):
            raise ValueError('Frozen vertex SIMD source missing')
    if lineage != bool(manifest.get('research_frame_lineage')):
        raise ValueError('Frame lineage research mode differs')
    kick = manifest['build_options'].get('PORT_RSX_FIFO_KICK_WAIT') in ('ON','True','1')
    if kick != bool(manifest.get('research_fifo_kick_wait')):
        raise ValueError('FIFO kick research mode differs')
    if kick:
        proof_hash=manifest.get('fifo_kick_compile_command_sha256')
        if not proof_hash:raise ValueError('Frozen FIFO kick compile proof missing')
        check_hash(frozen/'fifo-kick-compile-command.json',proof_hash)
        proof=load(frozen/'fifo-kick-compile-command.json')
        if proof.get('instrumented_units')!=1 or proof.get('source')!='main.cpp' or '-DRSX_FIFO_KICK_WAIT=1' not in proof.get('command',''):
            raise ValueError('Frozen FIFO kick compile command differs')
        expected['fifo-kick-compile-command.json']=proof_hash
        if 'port/ds-ignition/main.cpp' not in {p.replace('\\','/') for p in manifest['selected_source_sha256']}:
            raise ValueError('Frozen FIFO kick main source missing')
    if manifest.get('research_fifo_submit_scope'):
        required='tools/ps3recomp/libs/video/rsx_title_submit_trace.h'
        if not lineage or required not in {p.replace('\\','/') for p in manifest['selected_source_sha256']}:
            raise ValueError('Frozen FIFO submit scope source missing')
    if manifest.get('research_title_clock_trace'):
        proof_hash=manifest.get('title_clock_compile_commands_sha256')
        if not proof_hash:
            raise ValueError('Frozen title clock compile proof missing')
        check_hash(frozen/'observer-compile-commands.json',proof_hash)
        proof=load(frozen/'observer-compile-commands.json')
        names={'main.cpp','cellGcmSys.c','rsx_d3d12_backend.c','ppu_sysprx.cpp','sys_timer.c'}
        if proof.get('instrumented_units')!=5 or set(proof.get('commands',{}))!=names:
            raise ValueError('Frozen title clock compile inventory differs')
        if any('-DRSX_FRAME_LINEAGE=1' not in line or ' -c ' not in line or name+'.obj' not in line for name,line in proof['commands'].items()):
            raise ValueError('Frozen title clock definition missing on actual source')
        expected['observer-compile-commands.json']=proof_hash
        required_clock = {'tools/ps3recomp/runtime/ppu/ppu_sysprx.cpp',
                          'tools/ps3recomp/runtime/syscalls/sys_timer.c',
                          'tools/ps3recomp/libs/video/rsx_title_clock_trace.h'}
        if not lineage or not required_clock.issubset({p.replace('\\','/') for p in manifest['selected_source_sha256']}):
            raise ValueError('Frozen title clock trace source inventory incomplete')
    if lineage:
        required_sources = {'port/ds-ignition/main.cpp', 'tools/ps3recomp/libs/video/cellGcmSys.c',
                            'tools/ps3recomp/libs/video/rsx_d3d12_backend.c',
                            'tools/ps3recomp/libs/video/rsx_frame_lineage.h',
                            'tools/ps3recomp/libs/video/rsx_frame_lineage_trace.inc'}
        if not required_sources.issubset({p.replace('\\', '/') for p in manifest['selected_source_sha256']}):
            raise ValueError('Frozen lineage source inventory incomplete')
    if hoist:
        generated = manifest.get('generated_geometry_rz_sha256', {})
        required = {'spu_recomp.c', 'spu_recomp.h', 'generation-report.json', 'geometry-leaf-rz-known-active.h'}
        if set(generated) != required:
            raise ValueError('Frozen generated geometry inventory incomplete')
        for file, sha in generated.items():
            check_hash(checked_child(frozen / 'generated_geometry_leaf_rz', file), sha)
        report = load(frozen / 'generated_geometry_leaf_rz/generation-report.json')
        if report['generated_sha256'] != generated['spu_recomp.c'] or report['rz_leaf_prototype']['known_active_header_sha256'] != generated['geometry-leaf-rz-known-active.h']:
            raise ValueError('Frozen generated geometry report differs')
    audit = load(frozen / 'cpu-isa-audit.json')
    if audit['executable_sha256'] != expected['DSIgnitionProbe.exe'] or audit['avx512_candidate_count'] or audit['decoded_instructions'] < 100000:
        raise ValueError('Frozen ISA audit differs')
    drift = []
    for path, sha in manifest['selected_source_sha256'].items():
        check_hash(checked_child(frozen / 'source', path), sha)
        current = checked_child(ROOT, path)
        if not current.is_file() or digest(current) != sha:
            drift.append(path)
    stage = ROOT / 'port/ds-ignition' / name
    identity_path = stage / 'frozen-build.json'
    identity = dict(kind='owned immutable research Probe copy; no play release',
                    frozen_directory=str(frozen), frozen_manifest_sha256=expected['frozen-manifest.json'],
                    executable_sha256=expected['DSIgnitionProbe.exe'], pdb_sha256=expected['DSIgnitionProbe.pdb'],
                    stage_files=expected, selected_source_sha256=manifest['selected_source_sha256'],
                    isa_audit_sha256=digest(frozen / 'cpu-isa-audit.json'),
                    performance_validated=False)
    if stage.exists():
        if load(identity_path) != identity:
            raise ValueError('Existing stage identity differs; it is preserved')
    else:
        stage.mkdir()
        for file in expected:
            if file!='frozen-manifest.json':
                shutil.copy2(frozen / file, stage / file)
        shutil.copy2(manifest_path, stage / 'frozen-manifest.json')
        # A partial copy/failure is retained for diagnosis, never overwritten.
        for file, sha in expected.items():
            check_hash(stage / file, sha)
        with identity_path.open('x', encoding='utf-8') as f:
            json.dump(identity, f, indent=2)
            f.write('\n')
    for file, sha in expected.items():
        check_hash(stage / file, sha)
    return dict(executable=str(stage / 'DSIgnitionProbe.exe'), identity=str(identity_path),
                identity_sha256=digest(identity_path), frozen_directory=str(frozen),
                frozen_manifest_sha256=expected['frozen-manifest.json'],
                executable_sha256=expected['DSIgnitionProbe.exe'], pdb_sha256=expected['DSIgnitionProbe.pdb'],
                cmake_cache_sha256=expected['CMakeCache.txt'],
                source_validation='frozen_selected_sources', current_source_differences=drift,
                current_source_matches_frozen=not drift, performance_validated=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frozen-build', required=True, type=Path)
    parser.add_argument('--stage-name', required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.frozen_build, args.stage_name)))


if __name__ == '__main__':
    main()
