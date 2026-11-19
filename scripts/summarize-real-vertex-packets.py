"""Verify retained evidence and summarize this real-draw diagnostic cohort."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'artifacts/performance-research'
REPLAY=BASE/'real-draw-packet-replay-20261113-01'
CAPTURE=BASE/'real-draw-packet-capture-20261113-01'

def load(path: Path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def digest(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for part in iter(lambda:f.read(1024*1024),b''):
            h.update(part)
    return h.hexdigest()

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    verified=0
    def verify(path: Path,expected: str):
        nonlocal verified
        if digest(path)!=expected:
            raise ValueError('Retained artifact identity mismatch: '+str(path))
        verified+=1
    rows=[]
    windows={'hc':'After native six-reflector placement, before the stress measurement',
        'tr':'Gameplay entry before the course-160 prefix',
        'so':'After native gameplay confirmation inputs, before the stress measurement'}
    for case in ('hc','tr','so'):
        analysis=load(REPLAY/(case+'-analysis.json'))
        report=load(REPLAY/(case+'-gpu/report.json'))
        gpu=report['result']
        directory=REPLAY/(case+'-gpu')
        for name,expected in report['sha256'].items():
            verify(directory/name,expected)
        before=load(directory/'capture-sha256-before.json')
        for name,expected in before.items():
            verify(CAPTURE/(case+'-capture')/name,expected)
        archive_directory=REPLAY/(case+'-full-session' if case=='hc' else case+'-session')
        archive=load(archive_directory/'archive.json')
        for name,data in archive['files'].items():
            verify(archive_directory/name,data['sha256'])
        if not report['checks_passed'] or not report['capture_unchanged'] or report['changed_postchecks'] or analysis['postchecks_changed']:
            raise ValueError('Live diagnostic checks did not pass')
        if gpu['draws']!=analysis['completed'] or gpu['vertices']!=analysis['vertices'] or gpu['words']!=gpu['vertices']*64:
            raise ValueError('GPU/capture accounting differs')
        if gpu['bit_differences'] or gpu['guard_differences'] or gpu['failure_mask'] or gpu['debug_errors'] or gpu['software'] or not gpu['debug_layer']:
            raise ValueError('GPU replay was not clean hardware execution')
        metadata=[load(p) for p in (CAPTURE/(case+'-capture')).glob('draw-*.json')]
        rows.append(dict(case=case,capture_window=windows[case],asset=archive['asset'],
            draws=gpu['draws'],vertices=gpu['vertices'],words=gpu['words'],
            unique_indices_per_draw=analysis['per_draw_unique_indices'],raw_bytes=analysis['raw_bytes'],
            distinct_descriptor_sets=analysis['distinct_descriptor_sets'],index16_draws=sum(m['index16'] for m in metadata),
            bit_differences=0,guard_differences=0,debug_errors=0,postcheck_changed=0,
            render_dimensions=archive['dimensions'],speed_control=archive['speed_control'],
            executable_sha256=archive['executable_sha256'],gpu_vendor=gpu['vendor'],gpu_device=gpu['device']))
    run_results=[]
    for name in ('vertex-packet-capture-build-20261113-01','vertex-packet-capture-unit-20261113-03',
                 'gpu-packet-capture-replay-20261113-02','real-draw-packet-capture-20261113-01',
                 'real-draw-packet-replay-20261113-01'):
        for path in sorted((BASE/name/'runs').glob('*/result.json')):
            result=load(path)
            if result['exit_code'] or result['selected_source_changed_during_command'] or result['tracked_source_changed_during_command']:
                raise ValueError('Research run failed or source drifted: '+str(path))
            run_results.append(dict(bundle=name,label=result['label'],state=result['state'],
                host_idle_screen=result['host']['idle_screen']))
        identity_path=BASE/name/'candidate/identity.json'
        if identity_path.is_file():
            for item in load(identity_path)['files'].values():
                if item:
                    verify(ROOT/item['frozen'],item['sha256'])
    for identity in load(ROOT/'artifacts/merged-performance-preserved-identities-20261112.json'):
        verify(ROOT/identity['path'],identity['sha256'])
    verify(ROOT/'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe',
        'e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    audit=load(ROOT/'artifacts/vertex-packet-capture-avx2-20261113/cpu-isa-audit.json')
    if audit['avx512_candidate_count'] or audit['executable_sha256']!=rows[0]['executable_sha256'] or audit['decoded_instructions']<100000:
        raise ValueError('Diagnostic binary ISA audit incomplete')
    for mode,negative in (('index16',False),('drift',True)):
        directory=BASE/'gpu-packet-capture-replay-20261113-02'/mode
        evidence=load(directory/'report.json')
        if not evidence['checks_passed'] or evidence['expected_differences']!=negative or \
           evidence['result']['bit_differences']!=int(negative) or evidence['changed_postchecks']!=int(negative):
            raise ValueError('Synthetic replay control did not demonstrate expected behavior')
        for name,expected in evidence['sha256'].items():
            verify(directory/name,expected)
    regression_logs={}
    for kind,count in (('recorder',6),('evaluator',8)):
        path=ROOT/('artifacts/continuous-'+kind+'-regression-20261113-r4.log')
        data=path.read_bytes()
        text=data.decode('utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
        if not re.search(r'Ran '+str(count)+r' tests? in ',text) or not text.rstrip().endswith('OK'):
            raise ValueError('Infrastructure regression evidence incomplete')
        regression_logs[kind]=dict(path=str(path.relative_to(ROOT)),sha256=digest(path),tests=count)
    result=dict(state='real_draw_differential_passed_gpu_integration_pending',cases=rows,
        totals={key:sum(r[key] for r in rows) for key in ('draws','vertices','words','unique_indices_per_draw','raw_bytes')},
        verified_artifact_hashes=verified,research_runs=run_results,
        synthetic_negative_test=dict(source_changed_after_snapshot=True,observed_word_differences=1,
            evidence='artifacts/performance-research/gpu-packet-capture-replay-20261113-02/drift/report.json'),
        infrastructure_regressions=regression_logs,
        preserved_release_and_original_save=True,renderer_gpu_path_enabled=False,
        synchronization_proven=False,performance_validated=False,goal_complete=False,
        limitations=['Only fresh indexed runs with 64..2048 indices and enabled position array are captured.',
            'Eight packets per case are finite format/address samples, not whole-game coverage.',
            'Stable postchecks cannot exclude ABA writes or establish a live-guest synchronization contract.',
            'GPU replay overlapped another diagnostic game session in some runs; no A/B or FPS claim.',
            'Diagnostic CPU reference repeats duplicate indices; existing rendering already deduplicates them.'])
    with args.out.open('x',encoding='utf-8') as f:
        json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(dict(totals=result['totals'],verified_artifact_hashes=verified,performance_validated=False)))

if __name__=='__main__':
    main()
