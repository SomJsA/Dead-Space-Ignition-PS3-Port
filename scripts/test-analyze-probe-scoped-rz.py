"""Accept real old/new native scenes and reject falsified float-mode metadata."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('avx2_analysis', Path(__file__).with_name('analyze-probe-avx2.py'))
analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analysis)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit('Existing parser evidence is preserved')
    frozen = analysis.read('artifacts/avx2-scoped-rz-frozen-build-20261103.json')
    reports = [Path(f'artifacts/hc-stress-60-{label}-20261103-measurement/report.json') for label in ('ab', 'ac')]
    rows = [analysis.analyze(p, frozen) for p in reports]
    assert [r['float_rz_mode'] for r in rows] == ['0', '1']
    legacy = analysis.analyze(Path('artifacts/tr-stress-60-w-20261103-measurement/report.json'),
                              analysis.read('artifacts/avx2-compat-frozen-build-20261103.json'))
    assert legacy['float_rz_mode'] == '0' and not legacy['x86_float_rz_build']
    wrapper = analysis.read(reports[1])
    measurement = Path(wrapper['measurement']['path'])
    original = analysis.read(measurement)
    cases = []

    def reject(name, mutate, manifest_mutation=None):
        scene = copy.deepcopy(original)
        mutate(scene['session'])
        selected = copy.deepcopy(frozen)
        if manifest_mutation:
            manifest_mutation(selected)
        real_read = analysis.read
        def altered_read(path):
            return scene if Path(path) == measurement else real_read(path)
        # Real inputs were fully validated above. Isolate metadata corruptions
        # without hashing the same large EXE/PDB for every negative case.
        with patch.object(analysis, 'read', side_effect=altered_read), \
             patch.object(analysis.address, 'analyze', return_value=copy.deepcopy(rows[1])):
            try:
                analysis.analyze(reports[1], selected)
            except ValueError as exc:
                cases.append(dict(case=name, rejected=True, reason=str(exc)))
            else:
                raise AssertionError('Accepted falsified mode: '+name)

    reject('invalid runtime request', lambda s: s['flags'].update(SPU_FLOAT_RZ='invalid'))
    reject('active log versus inactive metadata', lambda s: s['flags'].update(SPU_FLOAT_RZ='0'))
    reject('missing runtime request versus active log', lambda s: s['flags'].pop('SPU_FLOAT_RZ'))
    reject('actual build mode mismatch', lambda s: s['build_options'].update(PORT_SPU_X86_FLOAT_RZ='False'))
    reject('active request in a build without the feature',
           lambda s: s['build_options'].update(PORT_SPU_X86_FLOAT_RZ='False'),
           lambda m: m['build_options'].update(PORT_SPU_X86_FLOAT_RZ='False'))
    result = dict(kind='Three real native scenes plus five isolated metadata rejection cases',
                  real_scenes_accepted=3, invalid_cases_rejected=len(cases), cases=cases)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(real_scenes_accepted=3, invalid_cases_rejected=len(cases))))


if __name__ == '__main__':
    run()
