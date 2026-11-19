"""Freeze the current runtime/test input trees and bind them to r9 SDK state."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    if not out.is_relative_to(ROOT / 'artifacts') or out.exists():
        raise ValueError('Choose a fresh artifacts directory')
    sdk = ROOT / 'tools/ps3recomp'
    built = json.loads((ROOT / 'artifacts/performance-research/spu-job-memset-reuse-20261113-01/runs/build-r9-01/result.json').read_text())
    reference = built['source_after']['repositories']['sdk']
    commands = {'head': ['git', '-C', str(sdk), 'rev-parse', 'HEAD'],
                'tracked-diff': ['git', '-C', str(sdk), 'diff', '--binary', 'HEAD', '--']}
    raw = {name: subprocess.run(argv, cwd=ROOT, check=True, capture_output=True).stdout for name, argv in commands.items()}
    if any(hashlib.sha256(data).hexdigest() != reference[name]['sha256'] for name, data in raw.items()):
        raise ValueError('Current SDK state differs from the frozen r9 build')
    out.mkdir()
    for name, data in raw.items():
        (out / ('sdk-' + name + '.txt')).write_bytes(data)
    files = []
    for part in ('include', 'runtime/spu', 'runtime/platform'):
        files.extend(p for p in (sdk / part).rglob('*') if p.is_file() and p.suffix in ('.c', '.h', '.inc'))
    generated = ROOT / 'port/ds-ignition/build-vertex-compute-game-avx2-20261113/generated_geometry_leaf'
    files.extend(p for p in generated.iterdir() if p.is_file() and p.suffix in ('.c', '.h', '.json'))
    files.extend((ROOT / 'port/ds-ignition').glob('*.h'))
    files.extend(ROOT / name for name in (
        'scripts/freeze-scoped-rz-source.py', 'scripts/recheck-scoped-rz-o3.ps1', 'scripts/test-spu-avx2-compat.ps1',
        'scripts/test-spu-x86-float-scope.ps1', 'scripts/test-spu-x86-float-double.ps1', 'scripts/replay-geometry-caller.ps1',
        'scripts/fixtures/test-spu-x86-float-scope.c', 'scripts/fixtures/test-spu-x86-float-double.c',
        'scripts/fixtures/replay-geometry-caller.c', 'scripts/fixtures/spu-channels-no-io.c',
        'scripts/run-vertex-compute-game-cohort.ps1', 'scripts/prepare-frozen-research-build.py',
        'scripts/start-local-probe.ps1', 'scripts/archive-vertex-compute-session.py'))
    hashes = {}
    for source in sorted(set(files)):
        relative = source.relative_to(ROOT)
        target = out / 'source' / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        before = digest(source)
        shutil.copyfile(source, target)
        if digest(target) != before or digest(source) != before:
            raise ValueError('Source changed during freeze: ' + str(relative))
        hashes[str(relative)] = before
    after = {name: subprocess.run(argv, cwd=ROOT, check=True, capture_output=True).stdout for name, argv in commands.items()}
    if after != raw:
        raise ValueError('SDK state changed during freeze')
    report = dict(state='runtime_and_oracle_input_source_frozen', files=hashes,
                  sdk_matches_r9_build=True, sdk_snapshot={name: hashlib.sha256(data).hexdigest() for name, data in raw.items()},
                  scope='Runtime include/SPU/platform C/header trees, selected oracle/cohort scripts and generated geometry inputs; not a full game source distribution.',
                  performance_validated=False)
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(state=report['state'], source_files=len(hashes), sdk_matches_r9_build=True)))


if __name__ == '__main__':
    main()
