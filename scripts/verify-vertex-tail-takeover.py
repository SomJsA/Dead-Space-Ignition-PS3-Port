"""Rehash whole-run CPU takeover, real runtime builds and optimization-driver evidence."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'artifacts/performance-research'

def load(path: Path):return json.loads(path.read_text(encoding='utf-8-sig'))
def digest(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for data in iter(lambda:f.read(1024*1024),b''):h.update(data)
    return h.hexdigest()

def main() -> None:
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    verified=0;manifest={}
    def verify(path: Path,sha: str):
        nonlocal verified
        if digest(path)!=sha:raise ValueError('Evidence changed: '+str(path))
        verified+=1
        try:label=str(path.resolve().relative_to(ROOT))
        except ValueError:label=str(path.resolve())
        manifest[label]=sha
    def record(path: Path):verify(path,digest(path))
    def execution(bundle: str,label: str):
        folder=BASE/bundle/'runs'/label;r=load(folder/'result.json')
        if r['exit_code'] or r['selected_source_changed_during_command'] or r['tracked_source_changed_during_command']:
            raise ValueError('Failed run or source drift: '+bundle+'/'+label)
        for item in r['logs'].values():verify(ROOT/item['path'],item['sha256'])
        for item in r['source_after']['selected_files'].values():verify(ROOT/item['file'],item['sha256'])
        for repo in r['source_after']['repositories'].values():
            for item in repo.values():
                if item['exit_code']:raise ValueError('Source snapshot failed')
                verify(ROOT/item['file'],item['sha256'])
        record(folder/'result.json');record(folder/'command.json')
        return r['host']['idle_screen']
    takeover=BASE/'vertex-tail-takeover-20261113-01';hosts={}
    reports={}
    for name,label in (('batch','batch-cpu'),('materialize','materialize-cpu')):
        folder=takeover/name;r=load(folder/'report.json');reports[name]=r
        for file,sha in r['sha256'].items():verify(folder/file,sha)
        for file in ('rsx_vertex_batch.c','rsx_vertex_batch.h'):
            verify(ROOT/'tools/ps3recomp/libs/video'/file,digest(folder/file))
        if len(r['results'])!=2 or {row['nofreq'] for row in r['results']}!={False,True}:raise ValueError('Frequency coverage differs')
        for row in r['results']:
            if row['bit_differences'] or not row['guards_passed']:raise ValueError('Differential or guards failed')
            if name=='batch':
                if row['rejections']!=36 or row['committed_prefix_hash_checks']!=36 or not row['tail_rewind_prefix_and_rejections_checked']:
                    raise ValueError('Run-tail rejections did not execute')
            elif row['recovery_runs']!=8 or not row['takeover_rewinds_only_tail'] or not row['later_gpu_tail_reuse_checked'] or \
                not row['caller_fenv_preserved'] or not row['live_vm_disabled']:
                raise ValueError('Whole-run takeover/reuse checks did not execute')
        record(folder/'report.json');hosts[label]=execution(takeover.name,label)
    identity=load(takeover/'materialize/format-input-identity.json')
    for name,sha in identity['sha256'].items():verify(Path(identity['source_oracle'])/name,sha)
    verify(takeover/'materialize/format-actual.bin',identity['sha256']['cpu-expected.bin'])
    for row in load(takeover/'candidate/identity.json')['files'].values():
        if row:verify(ROOT/row['frozen'],row['sha256'])
    runtime=BASE/'vertex-runtime-build-20261113-02/build-check';r=load(runtime/'report.json')
    verify(Path(r['frozen_library']),r['runtime_library_sha256'])
    for row in r['objects'].values():verify(Path(row['frozen']),row['sha256'])
    if not r['executable_unchanged'] or r['executable_sha256']!='2eb5229c67b0d742ac6179721f22d04ab9cab4d797a3e7b82a01bdddb437cbde':
        raise ValueError('Runtime-only check changed game EXE')
    for name in ('report.json','commands.json','configure.log','build.log','CMakeCache-before.txt','CMakeCache-after.txt'):record(runtime/name)
    if "argument unused during compilation: '-O3'" in (runtime/'build.log').read_text(encoding='utf-8-sig',errors='replace'):
        raise ValueError('Bare runtime O3 is still unused')
    hosts['runtime-build']=execution('vertex-runtime-build-20261113-02','build-check')
    driver=BASE/'optimization-driver-audit-20261113-02/driver';d=load(driver/'report.json')
    if len(d['cases'])!=12 or not d['relwithdebinfo_cc1_identical']:raise ValueError('Driver audit incomplete')
    by_name={row['name']:row for row in d['cases']}
    if by_name['relwithdebinfo_bare']['cc1']!=by_name['relwithdebinfo_forwarded']['cc1']:raise ValueError('Release cc1 changed')
    for row in d['cases']:
        for stream in ('stdout','stderr'):record(driver/(row['name']+'.'+stream+'.log'))
    record(driver/'report.json');verify(Path(d['compiler']),d['compiler_sha256'])
    config=BASE/'runtime-optimization-config-20261113-01/configs';c=load(config/'report.json')
    wanted={'debug-on':['-O3'],'debug-off':['-O0'],'relwithdebinfo-on':['-O3']}
    if len(c['cases'])!=3:raise ValueError('Actual project configuration coverage differs')
    for row in c['cases']:
        if row['effective_optimization']!=wanted[row['name']]:raise ValueError('Actual optimization differs')
        verify(Path(row['object']),row['object_sha256']);directory=config/row['name']
        for file in directory.glob('*.log'):record(file)
        record(directory/'commands.json');record(directory/'build/CMakeCache.txt')
    record(config/'report.json');hosts['optimization-config']=execution('runtime-optimization-config-20261113-01','configure-and-compile')
    failure=load(BASE/'optimization-driver-audit-20261113-01/decision.json');record(BASE/'optimization-driver-audit-20261113-01/decision.json')
    verifier_failure=BASE/'vertex-tail-takeover-evidence-20261113-01'
    if load(verifier_failure/'runs/verify/result.json')['exit_code']==0:raise ValueError('Failed verifier was misclassified')
    for name in ('decision.json','runs/verify/result.json','runs/verify/stderr.log'):record(verifier_failure/name)
    for item in load(ROOT/'artifacts/merged-performance-preserved-identities-20261112.json'):verify(ROOT/item['path'],item['sha256'])
    verify(ROOT/'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    summary=dict(state='whole_run_cpu_takeover_tail_reuse_and_runtime_compile_passed',verified_hashes=verified,
        batch=reports['batch']['results'],materialize=reports['materialize']['results'],
        driver_cases=12,actual_project_configurations=[dict(name=row['name'],effective=row['effective_optimization']) for row in c['cases']],
        optimized_release_cc1_unchanged=True,retained_initial_driver_assumption_failure=failure,
        retained_initial_verifier_failure=load(verifier_failure/'decision.json'),
        frozen_runtime_library_sha256=r['runtime_library_sha256'],host_idle_screens=hosts,sha256=manifest,
        renderer_game_path_connected=False,performance_validated=False,goal_complete=False)
    with a.out.open('x',encoding='utf-8') as f:json.dump(summary,f,indent=2);f.write('\n')
    print(json.dumps(dict(verified_hashes=verified,recovery_runs=sum(row['recovery_runs'] for row in reports['materialize']['results']),
        driver_cases=12,actual_project_configurations=3,performance_validated=False)))

if __name__=='__main__':main()
