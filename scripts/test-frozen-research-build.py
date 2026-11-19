"""Exercise identity failures with tiny synthetic files; never execute them."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('frozen_build', ROOT / 'scripts/prepare-frozen-research-build.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    if not out.is_relative_to(ROOT / 'artifacts') or out.exists():
        raise ValueError('Use a new workspace artifacts directory')
    out.mkdir()
    frozen = out / 'input'
    frozen.mkdir()
    source = frozen / 'source/scripts/fixtures/synthetic-identity-only.c'
    source.parent.mkdir(parents=True)
    source.write_bytes(b'synthetic source; not compiled or executed\n')
    (frozen / 'DSIgnitionProbe.exe').write_bytes(b'synthetic executable; never execute\n')
    (frozen / 'DSIgnitionProbe.pdb').write_bytes(b'synthetic pdb; never symbolize\n')
    (frozen / 'CMakeCache.txt').write_text('PORT_SPURS_JOB_LS_SNAPSHOT:BOOL=ON\n', encoding='utf-8')
    manifest = dict(kind='Merged performance preview; not a play release', name='input',
                    research_vertex_compute=True, completed_ls_snapshot=True, cpu_target='avx2-fma',
                    executable_sha256=module.digest(frozen / 'DSIgnitionProbe.exe'),
                    pdb_sha256=module.digest(frozen / 'DSIgnitionProbe.pdb'),
                    build_options={'PORT_SPURS_JOB_LS_SNAPSHOT': 'ON'},
                    selected_source_sha256={'scripts/fixtures/synthetic-identity-only.c': module.digest(source)})
    audit = dict(executable_sha256=manifest['executable_sha256'], avx512_candidate_count=0, decoded_instructions=100001)
    manifest_file = frozen / 'manifest.json'
    audit_file = frozen / 'cpu-isa-audit.json'
    manifest_file.write_text(json.dumps(manifest), encoding='utf-8')
    audit_file.write_text(json.dumps(audit), encoding='utf-8')
    name = 'probe-freeze-synthetic-' + out.name
    stage = ROOT / 'port/ds-ignition' / name
    if stage.exists():
        raise ValueError('Synthetic stage already exists; it is preserved')
    passed = []

    def reject(label, function):
        try:
            function()
        except (ValueError, OSError) as exc:
            passed.append(dict(case=label, rejection=str(exc)))
        else:
            raise AssertionError('Unexpected identity acceptance: ' + label)

    valid = module.prepare(frozen, name)
    assert not valid['current_source_matches_frozen']
    assert valid['current_source_differences'] == ['scripts/fixtures/synthetic-identity-only.c']
    assert module.prepare(frozen, name)['identity_sha256'] == valid['identity_sha256']
    passed.append(dict(case='explicit_frozen_source_drift_and_idempotent_stage', passed=True))
    for label, path in (('input_executable', frozen / 'DSIgnitionProbe.exe'),
                        ('input_pdb', frozen / 'DSIgnitionProbe.pdb'),
                        ('input_cache_options', frozen / 'CMakeCache.txt'),
                        ('input_source', source), ('staged_executable', stage / 'DSIgnitionProbe.exe'),
                        ('staged_pdb', stage / 'DSIgnitionProbe.pdb'), ('staged_cache', stage / 'CMakeCache.txt'),
                        ('staged_manifest', stage / 'frozen-manifest.json')):
        original = path.read_bytes()
        try:
            path.write_bytes(original + b'corrupt\n')
            # Changing a cache comment does not alter options, but its content
            # hash changes the existing stage identity and must still reject.
            reject(label, lambda: module.prepare(frozen, name))
            assert path.read_bytes() == original + b'corrupt\n'  # failed preparation never overwrites
        finally:
            path.write_bytes(original)
    for label, field, value in (('audit_binary', 'executable_sha256', '0' * 64),
                                ('audit_isa', 'avx512_candidate_count', 1),
                                ('audit_incomplete', 'decoded_instructions', 10)):
        changed = dict(audit); changed[field] = value
        try:
            audit_file.write_text(json.dumps(changed), encoding='utf-8')
            reject(label, lambda: module.prepare(frozen, name))
        finally:
            audit_file.write_text(json.dumps(audit), encoding='utf-8')
    cache = frozen / 'CMakeCache.txt'
    original = cache.read_bytes()
    try:
        cache.write_bytes(original.replace(b'=ON', b'=OFF'))
        reject('cache_option_mismatch_before_new_stage', lambda: module.prepare(frozen, name + '-new'))
    finally:
        cache.write_bytes(original)
    changed = copy.deepcopy(manifest)
    changed['selected_source_sha256'] = {'../escape.c': module.digest(source)}
    try:
        manifest_file.write_text(json.dumps(changed), encoding='utf-8')
        reject('manifest_source_traversal', lambda: module.prepare(frozen, name))
    finally:
        manifest_file.write_text(json.dumps(manifest), encoding='utf-8')
    reject('stage_name_traversal', lambda: module.prepare(frozen, '../escape'))
    partial = ROOT / 'port/ds-ignition' / (name + '-partial')
    partial.mkdir()
    (partial / 'diagnostic.txt').write_text('Synthetic interrupted preparation; preserve this evidence.', encoding='utf-8')
    reject('partial_stage_preserved', lambda: module.prepare(frozen, partial.name))
    assert (partial / 'diagnostic.txt').exists()
    assert module.prepare(frozen, name)['identity_sha256'] == valid['identity_sha256']
    # Preserve synthetic evidence in artifacts so these deliberately invalid PE
    # bytes are not left among real project Probe executables. Verify both ends
    # before moving either test-owned directory.
    for directory, target in ((stage, out / 'synthetic-stage'), (partial, out / 'synthetic-partial-stage')):
        assert directory.resolve().parent == (ROOT / 'port/ds-ignition').resolve()
        assert directory.name.startswith('probe-freeze-synthetic-')
        assert target.resolve().is_relative_to(out) and not target.exists()
        directory.rename(target)
    snapshot = out / 'source'; snapshot.mkdir()
    for file in ('prepare-frozen-research-build.py', 'test-frozen-research-build.py'):
        (snapshot / file).write_bytes((ROOT / 'scripts' / file).read_bytes())
    result = dict(state='identity_failure_cases_passed', cases=passed, count=len(passed),
                  synthetic_only=True, no_test_executable_run=True, performance_validated=False)
    (out / 'report.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(state=result['state'], cases=len(passed), synthetic_only=True)))


if __name__ == '__main__':
    main()
