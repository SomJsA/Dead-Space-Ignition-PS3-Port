"""Validate AVX2-only native scene trials without pretending to test an i3."""
import argparse
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location('address_analysis', Path(__file__).with_name('analyze-spu-address-filter.py'))
address = importlib.util.module_from_spec(spec)
spec.loader.exec_module(address)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def analyze(path, frozen):
    row = address.analyze(path)
    wrapper = read(path)
    session = read(wrapper['measurement']['path'])['session']
    if row['executable_sha256'] != frozen['executable_sha256'] or row['pdb_sha256'] != frozen['pdb_sha256']:
        raise ValueError('Expected frozen AVX2 executable/PDB')
    for key in ('PORT_SPU_AVX512_RZ', 'PORT_SPU_VBMI', 'PORT_SPU_VBMI_RUNTIME', 'PORT_SPU_WIDE_REPAIR', 'PS3RECOMP_SPU_INTERP_ADDRESS_INLINE'):
        if (session['build_options'].get(key, '').lower() not in ('0', 'false', 'off')
                or frozen['build_options'].get(key, '').lower() not in ('0', 'false', 'off')):
            raise ValueError('AVX-512 or experimental build option was not disabled: '+key)
    runtime = frozen['build_options'].get('PORT_SPU_RUNTIME_SIMD', '').lower()
    runtime_modes = {'0': False, 'false': False, 'off': False, '1': True, 'true': True, 'on': True}
    if runtime not in runtime_modes or runtime_modes.get(session['build_options'].get('PORT_SPU_RUNTIME_SIMD', '').lower()) != runtime_modes[runtime]:
        raise ValueError('Runtime SIMD differs from the selected frozen AVX2 build')
    row['runtime_simd_build'] = runtime_modes[runtime]
    scoped_build = frozen['build_options'].get('PORT_SPU_X86_FLOAT_RZ', 'False').lower()
    actual_scoped = session['build_options'].get('PORT_SPU_X86_FLOAT_RZ', 'False').lower()
    if scoped_build not in runtime_modes or runtime_modes.get(actual_scoped) != runtime_modes[scoped_build]:
        raise ValueError('Scoped x86 float build mode differs from the frozen candidate')
    requested = session['flags'].get('SPU_FLOAT_RZ', '0')
    if requested not in ('0', '1') or (requested == '1' and not runtime_modes[scoped_build]):
        raise ValueError('Scoped float request is not supported by this build')
    if runtime_modes[scoped_build]:
        log = Path(session['stderr']).read_text(encoding='utf-8', errors='replace')
        expected = f'[spu-x86-rz] requested={requested} active={requested}'
        if expected not in log:
            raise ValueError('Actual x86 float scope differs from the recorded request')
    row['x86_float_rz_build'] = runtime_modes[scoped_build]
    row['float_rz_mode'] = requested
    if (session['build_options'].get('PORT_SPU_AVX2', '').lower() not in ('1', 'true', 'on')
            or frozen['build_options'].get('PORT_SPU_AVX2', '').lower() not in ('1', 'true', 'on')):
        raise ValueError('Actual AVX2 build option missing')
    if session['flags'].get('SPU_INTERP_ADDRESS_INLINE') != '0' or row['mode'] != '1':
        raise ValueError('Expected the regular runtime cache configuration')
    if row['native_outcome'] not in (
        'Planned native layout, running rotation and paused states verified around measured window',
        'Native clock, active phase, unit counts and paused states verified around measured window',
        'Native course interval measured; stress input and requested samplers completed',
    ):
        raise ValueError('Native scene did not finish motion/pause/stress checks')
    expected = {'hc':'648cb1e86029d96731f7cea461b4d05d5575cd205f3aaf51ba17e78be1df43b0',
                'so':'272fce0e2bb227d4f500edbb89bffbf563cc65c80ba5103ac65d0b9a134709ec',
                'tr':'86da5962107e892957bbebd69424d36b2373c1ca15d7cd74b03798eee5d3388f'}[session['profile'][:2]]
    profile = Path('artifacts/profiles')/session['profile']/'dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA/PROFILE.DAT'
    if address.sha(profile) != expected:
        raise ValueError('Private native performance profile changed')
    row['private_profile_unchanged'] = True
    return row


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', type=Path, nargs='+')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--frozen-build', type=Path, default=Path('artifacts/avx2-compat-frozen-build-20261103.json'))
    parser.add_argument('--isa-audit', type=Path, default=Path('artifacts/avx2-compat-linked-isa-20261103.json'))
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit('Existing compatibility evidence is preserved')
    frozen = read(args.frozen_build)
    isa = read(args.isa_audit)
    if isa['avx512_candidate_count'] or isa['decoded_instructions'] < 100000 or isa['executable_sha256'] != frozen['executable_sha256']:
        raise SystemExit('Linked ISA audit did not validate this executable')
    rows = [analyze(p, frozen) for p in args.reports]
    result = dict(kind='AVX2-only code-path compatibility and native scene test; not target-PC performance',
        frozen_build=str(args.frozen_build), frozen_build_sha256=address.sha(args.frozen_build),
        isa_audit=str(args.isa_audit), isa_audit_sha256=address.sha(args.isa_audit),
        trials=rows, test_host_cpu=frozen['test_host_reported_cpu'], test_host_adapter=frozen['test_host_reported_adapter'],
        limitations=['These runs are on the existing 9950X/4090D host. They do not emulate or benchmark i3-12100/RTX2060.',
                    'One-second native DISPLAY buckets, selected hidden stages and the native motion/pause checks do not establish full foreground play or all supported CPUs.',
                    'No existing release, user profile or normal 30fps entry was replaced.'])
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(out=str(args.out), rows=[dict(profile=r['profile'],cap=r['max_fps'],mean=r['mean_fps'],min_bucket=r['min_bucket_fps'],gaps=r['frame_gaps_over_50ms']) for r in rows])))
