"""Freeze raw native build logs/commands and three instrumented object files."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'artifacts/frame-lineage-native-build-20261113-01'


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    frozen = ROOT/'artifacts/vertex-compute-game-avx2-20261113-r11'
    manifest = json.loads((frozen/'manifest.json').read_text(encoding='utf-8-sig'))
    build = Path(manifest['build_directory'])
    if digest(build/'DSIgnitionProbe.exe') != manifest['executable_sha256']:
        raise ValueError('Mutable build no longer matches r11; do not attribute its objects')
    options = manifest['build_options']
    ninja = options['CMAKE_MAKE_PROGRAM']
    OUT.mkdir(exist_ok=False)
    files = {}
    for source in (build/'build.ninja', build/'CMakeFiles/rules.ninja', build/'CMakeCache.txt',
                   ROOT/('artifacts/ds-ignition-build-'+build.name+'.log'),
                   ROOT/('artifacts/ds-ignition-configure-'+build.name+'.log')):
        copy = OUT/source.name
        shutil.copyfile(source, copy)
        files[str(copy.relative_to(OUT))] = dict(source=str(source), sha256=digest(copy))
    p = subprocess.run([ninja, '-C', str(build), '-t', 'commands'], capture_output=True, check=True)
    (OUT/'ninja-commands.stdout.log').write_bytes(p.stdout)
    (OUT/'ninja-commands.stderr.log').write_bytes(p.stderr)
    lines = p.stdout.decode('utf-8', errors='replace').splitlines()
    observed = [line for line in lines if '-DRSX_FRAME_LINEAGE=1' in line]
    if len(observed) != 3:
        raise ValueError('Expected only three source-local instrumented commands')
    objects = []
    for source, relative in (
        ('main.cpp', 'CMakeFiles/DSIgnitionRecomp.dir/main.cpp.obj'),
        ('cellGcmSys.c', 'ps3recomp_sdk/CMakeFiles/ps3recomp_runtime.dir/libs/video/cellGcmSys.c.obj'),
        ('rsx_d3d12_backend.c', 'ps3recomp_sdk/CMakeFiles/ps3recomp_runtime.dir/libs/video/rsx_d3d12_backend.c.obj'),
    ):
        candidates = [line for line in observed if source+'.obj' in line and ' -c ' in line]
        if len(candidates) != 1:
            raise ValueError('Unexpected observer command: '+source)
        copy = OUT/(source+'.obj')
        shutil.copyfile(build/relative, copy)
        objects.append(dict(source=source, object_sha256=digest(copy), compile_command=candidates[0]))
    result = dict(executable_sha256=manifest['executable_sha256'], instrumented_compile_units=3,
                  objects=objects, files=files, performance_validated=False)
    (OUT/'report.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(dict(instrumented_compile_units=3, executable_sha256=result['executable_sha256'])))


if __name__ == '__main__':
    main()
