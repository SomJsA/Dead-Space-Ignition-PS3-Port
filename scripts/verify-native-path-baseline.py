"""Audit actual clean CPU/GPU path scopes, stacks and the separate LS model."""
import argparse
import csv
import hashlib
import json
import re
import struct
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'artifacts/performance-research'
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for data in iter(lambda:f.read(1024*1024),b''):h.update(data)
    return h.hexdigest()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True,type=Path);a=parser.parse_args();hashes={}
    if a.out.exists():raise ValueError('Existing evidence is preserved')
    def verify(p,sha):
        p=p.resolve();key=str(p.relative_to(ROOT))
        if digest(p)!=sha:raise ValueError('Hash mismatch: '+key)
        hashes[key]=sha
    def record(p):verify(p,digest(p))
    def execution(bundle,label):
        f=BASE/bundle/'runs'/label;r=load(f/'result.json')
        if r['exit_code'] or r['interrupted'] or r['selected_source_changed_during_command'] or r['tracked_source_changed_during_command']:raise ValueError('Unstable/failed execution: '+str(f))
        for name,x in r['logs'].items():verify(f/name,x['sha256'])
        record(f/'result.json');record(f/'command.json');return r['host']['idle_screen']
    def identity(folder):
        x=load(folder/'identity.json');record(folder/'identity.json')
        for entry in x['files'].values():
            if isinstance(entry,dict) and 'frozen' in entry:verify(ROOT/entry['frozen'],entry['sha256'])
        return x
    frozen=ROOT/'artifacts/vertex-compute-game-avx2-20261113-r8';m=load(frozen/'manifest.json')
    verify(frozen/'DSIgnitionProbe.exe',m['executable_sha256']);verify(frozen/'DSIgnitionProbe.pdb',m['pdb_sha256']);record(frozen/'manifest.json')
    for path,sha in m['selected_source_sha256'].items():verify(ROOT/path,sha);verify(frozen/'source'/path,sha)
    if not m['completed_ls_snapshot'] or m['build_options']['PORT_SPURS_JOB_CONTEXT_REUSE'] not in ('OFF','False','0'):raise ValueError('Baseline snapshot/context policy changed')
    rows=[]
    for bundle,mode,enabled in (('vertex-runtime-clean-hc-20261113-01','RuntimeClean',True),('vertex-cpu-control-clean-hc-20261113-01','ControlClean',False)):
        b=BASE/bundle;folder=b/'cohort/session';r=load(folder/'report.json');s=load(folder/'session.json');q=load(folder.parent/'request.json')
        for name,x in r['files'].items():verify(folder/name,x['sha256'])
        for file in (folder/'report.json',folder/'session.json',folder.parent/'request.json'):record(file)
        if r['mode']!=mode or r['executable_sha256']!=m['executable_sha256'] or not r['gameplay_acceptance'] or r['dimensions']!=[3840,2160] or float(r['speed_control'])!=1:
            raise ValueError('Wrong clean session scope')
        if q['mode']!=mode or q['diagnostic'] or q['debug_device'] or not q['stack_samples'] or q['max_fps']!=120:raise ValueError('Wrong requested clean controls')
        if s['flags']['D3D12_DBG']!='0' or s['flags'].get('D3D12_IQ') is not None or s['flags']['RSX_VERTEX_COMPUTE']!=('1' if enabled else '0') or s['flags']['RSX_VERTEX_COMPUTE_VALIDATE']!='0':raise ValueError('Wrong actual clean flags')
        if r['debug_device'] or r['info_queue_requested'] or r['vertex_diagnostic'] or r['performance_validated'] or r['unique_game_frames_proven']:raise ValueError('Incorrect validation/performance claim')
        out=(folder/'session-files'/Path(s['stdout']).name).read_text(encoding='utf-8-sig',errors='replace')
        err=(folder/'session-files'/Path(s['stderr']).name).read_text(encoding='utf-8-sig',errors='replace')
        if '[D3D12] Debug layer disabled' not in out or '[D3D12] Debug layer enabled' in out or 'Debug layer requested but unavailable' in out or '[D3D12-IQ]' in err:raise ValueError('Actual debug-off startup not proven')
        if '[VTX-COMPUTE-ERROR]' in err or re.search(r'D3D12 (?:ERROR|CORRUPTION)',out+err):raise ValueError('Renderer error')
        if enabled:
            last=r['stats'][-1]
            if last['checks'] or last['checked_jobs'] or not last['graphics_gpu'] or not re.search(r'\[VTX-COMPUTE\] enabled=1 validate=0 ',err):raise ValueError('Clean compute not executed')
        elif r['stats'] or r['profiles'] or r['sharing'] or r['run_profiles'] or '[VTX-COMPUTE] enabled=0' not in err or r.get('compute_enabled',True):raise ValueError('CPU control executed experimental compute')
        measured=load(folder/'measurement/report.json');p=load(folder/'measurement-inputs'/Path(measured['measurement']['path']).name)
        if measured['guest_memory_writes'] or measured['profile_before_sha256']!=measured['profile_after_sha256'] or 'verified' not in measured['outcome'].lower() or p['seconds']!=10 or p['count']<5 or any(float(x['speed'])!=1 for x in p['samples']):raise ValueError('Native HC acceptance absent')
        bitmaps=list((folder/'captures').rglob('backbuffer.bmp'))
        if not bitmaps:raise ValueError('Native capture absent')
        for file in bitmaps:
            with file.open('rb') as f:h=f.read(26)
            if h[:2]!=b'BM' or struct.unpack_from('<i',h,18)[0]!=3840 or abs(struct.unpack_from('<i',h,22)[0])!=2160:raise ValueError('Wrong actual native dimensions')
        d=load(b/'stacks.json');record(b/'stacks.json');execution(bundle,'symbolize');helper=identity(b/'baseline')
        if d['executable_sha256']!=m['executable_sha256'] or d['pdb_sha256']!=m['pdb_sha256']:raise ValueError('Wrong PDB identity')
        verify(folder/'measurement-inputs'/Path(d['measurement']).name,d['measurement_sha256'])
        cpu={t['tid']:t for t in p['cpu_threads']};hot=[]
        for t in d['threads']:
            a_report=load(folder/'measurement-inputs'/Path(t['report']).name);sample=a_report['sampling']
            if sample['pid']!=s['pid'] or a_report['session']['stamp']!=s['stamp'] or sample['mode']!='snapshot-stack-unwind' or sample['cpu_time_query_failures'] or sample['sampler_sha256']!=helper['files']['executable']['sha256'] or t['samples_in_window']<100:raise ValueError('Stack identity/counts differ')
            with (folder/'measurement-inputs'/Path(sample['timeline_file']).name).open(encoding='utf-8-sig') as f:n=sum(1 for _ in csv.DictReader(f))
            if n!=sample['samples']:raise ValueError('Stack raw count differs')
            source_copies=index_copies=0
            for c in t['executable_chain_counts']:
                if c['chain'] and c['chain'][0]=='rsx_vertex_snapshot_copy':
                    if 'rsx_vertex_packet_capture_shared_plan' in c['chain']:source_copies+=c['samples']
                    elif 'vcomp_upload_inner' in c['chain']:index_copies+=c['samples']
            hot.append(dict(tid=t['tid'],cpu=cpu.get(t['tid']),samples=t['samples_in_window'],max_suspend_ms=t['max_suspend_ms'],leaf=t['leaf_function_counts'][:10],source_copy_chain_samples=source_copies,index_copy_chain_samples=index_copies))
        if len(hot)<4:raise ValueError('Insufficient thread coverage')
        rows.append(dict(bundle=bundle,mode=mode,experimental_compute=enabled,host_idle_screen=execution(bundle,'gameplay-stack'),hotspots=hot,
            native_outcome=measured['outcome'],scope=r['renderer_validation_scope'],archive=str(folder.relative_to(ROOT))))
    if not any(t['source_copy_chain_samples'] for t in rows[0]['hotspots']):raise ValueError('Expected experiment copy cost absent')
    if not any(t['leaf'][0]['function']=='spu_run_spurs_job' for t in rows[1]['hotspots']):raise ValueError('Expected original-path SPU hotspot absent')
    execution('vertex-runtime-clean-hc-20261113-01','debug-scope-regression')
    model=BASE/'spu-ls-reset-model-20261113-01';mr=load(model/'model/report.json')
    for name,sha in mr['sha256'].items():verify(model/'model'/name,sha)
    record(model/'model/report.json');identity(model/'candidate');execution(model.name,'model')
    c=mr['correctness']
    if c['generations']!=256 or not all(c[k] for k in ('correctness','full_ls_and_arch_state','previous_snapshot_lifetime','external_embedded_ls_untouched')) or len(mr['timings'])!=12 or mr['production_spurs_changed'] or mr['performance_validated']:raise ValueError('LS model scope/correctness differs')
    expected={(mode,footprint,round_) for mode in ('baseline_clear_and_snapshot','reuse_discard','reuse_memset') for footprint in (65536,196608) for round_ in (0,1)}
    if {(x['mode'],x['footprint'],x['round']) for x in mr['timings']}!=expected:raise ValueError('LS model order/footprint/mode coverage differs')
    for x in mr['timings']:
        if x['iterations']!=3000 or x['footprint'] not in (65536,196608) or x['round'] not in (0,1) or x['wall_ms']<=0 or x['thread_cycles']<=0:raise ValueError('LS timing coverage incomplete')
        if x['mode']=='reuse_discard' and (x['discard_calls']!=x['iterations']+16 or x['discard_fallbacks']):raise ValueError('Discard model did not execute successful actual discard')
    for label in ('recorder-regression','source-check'):execution('native-path-baseline-evidence-20261113-01',label)
    audit=['tools/ps3recomp/runtime/memory/vm.h','tools/ps3recomp/runtime/spu/spu_dma.h','tools/ps3recomp/runtime/ppu/ppu_loader.cpp']
    for name in audit:record(ROOT/name)
    prior=ROOT/'docs/performance/120hz-research/vertex-fresh-job-budget-20261113.json';record(prior)
    identities=ROOT/'artifacts/merged-performance-preserved-identities-20261112.json';record(identities)
    for x in load(identities):verify(ROOT/x['path'],x['sha256'])
    verify(ROOT/'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    for cwd in (ROOT,ROOT/'tools/ps3recomp'):
        if subprocess.check_output(['git','diff','--cached','--name-only'],cwd=cwd).strip():raise ValueError('Unexpected staged edits')
    result=dict(state='clean_cpu_gpu_path_baselines_and_ls_mechanism_verified',verified_hashes=len(hashes),sha256=hashes,executable_sha256=m['executable_sha256'],native_binary_and_runtime_unchanged=True,
        profiles=rows,ls_model=mr,permission_audit_sources=audit,prior_r8_evidence=str(prior.relative_to(ROOT)),performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
        limitations=['Two actual clean functional/profiling runs, not stable-host alternating A/B or unique game frame proof.',
            'Stack counts include waits and brief suspension; CPU core averages are thread-window observations, not function CPU percentages.',
            'The LS model uses actual initializers with a mock staging workload, not SPURS/MFC/geometry execution or proof of old regression causality.',
            'GetThreadTimes granularity produces some zero/small CPU-ms rows; positive cycles/wall times and page faults are recorded without whole-game inference.',
            'Timed discard_calls include 16 warmups; timing deltas exclude warmups. No production context-reuse change was made.',
            'No permission cache or committed-bitmap fast copy was enabled; distributed protection paths still require a complete synchronization design.'])
    with a.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(dict(state=result['state'],verified_hashes=len(hashes),profiles=len(rows),ls_model_generations=c['generations'],performance_validated=False)))

if __name__=='__main__':main()
