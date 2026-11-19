"""Independently verify r8 fresh-run scheduling and bounded HC/stack evidence."""
import argparse
import csv
import hashlib
import json
import re
import struct
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'artifacts/performance-research'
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
        folder=BASE/bundle/'runs'/label;r=load(folder/'result.json')
        if r['exit_code'] or r['interrupted'] or r['selected_source_changed_during_command'] or r['tracked_source_changed_during_command']:
            raise ValueError('Not a stable successful execution: '+str(folder))
        for name,entry in r['logs'].items():verify(folder/name,entry['sha256'])
        record(folder/'result.json');record(folder/'command.json');return r['host']['idle_screen']
    oracle=BASE/'vertex-fresh-job-budget-20261113-02/oracle';o=load(oracle/'report.json');test=o['result']
    for name,sha in o['sha256'].items():verify(oracle/name,sha)
    record(oracle/'report.json');execution('vertex-fresh-job-budget-20261113-02','differential')
    if test['trials']!=8192 or test['fresh_job_rejections']<500 or test['fresh_caller_rejections']<300 or test['zero_room_continuation_hits']<200 or test['zero_room_empty_successes']<500 or test['first_cache_bit_checks']<10000:
        raise ValueError('Differential coverage incomplete')
    for key in ('frozen_r7_differential','prefix_and_guards_identical','early_rejection_entire_storage_unchanged','callback_publication_preserved'):
        if test[key] is not True:raise ValueError(key)
    frozen=ROOT/'artifacts/vertex-compute-game-avx2-20261113-r8';m=load(frozen/'manifest.json')
    old=ROOT/'artifacts/vertex-compute-game-avx2-20261113-r7';old_m=load(old/'manifest.json')
    verify(frozen/'DSIgnitionProbe.exe',m['executable_sha256']);verify(frozen/'DSIgnitionProbe.pdb',m['pdb_sha256'])
    for name,sha in m['selected_source_sha256'].items():verify(ROOT/name,sha);verify(frozen/'source'/name,sha)
    for name in ('manifest.json','CMakeCache.txt','cpu-isa-audit.json','rsx_vertex_compute_shader.h'):record(frozen/name)
    isa=load(frozen/'cpu-isa-audit.json')
    if isa['avx512_candidate_count'] or isa['decoded_instructions']<13000000:raise ValueError('ISA audit incomplete')
    for name in ('rsx_vertex_packet.c','rsx_vertex_packet.h','rsx_vertex_decode.c','rsx_vertex_decode.h',
        'rsx_d3d12_vertex_compute.c','rsx_d3d12_vertex_compute.h','rsx_vertex_snapshot_copy.c','rsx_vertex_snapshot_copy.h','rsx_d3d12_backend.c'):
        path='source/tools/ps3recomp/libs/video/'+name
        if digest(frozen/path)!=digest(old/path):raise ValueError('Unrelated decoder/executor/backend changed: '+name)
    if digest(frozen/'rsx_vertex_compute_shader.h')!=digest(old/'rsx_vertex_compute_shader.h'):raise ValueError('Shader changed')
    path='source/tools/ps3recomp/libs/video/rsx_vertex_batch.c';text=(frozen/path).read_text()
    start=text.index('rsx_vertex_batch_status rsx_vertex_batch_fresh_budget(');end=text.index('static int table_valid',start)
    if text[:start]+text[end:]!=(old/path).read_text():raise ValueError('Generic append/run implementation changed')
    verify(oracle/'frozen-r7-batch.c',old_m['selected_source_sha256']['tools/ps3recomp/libs/video/rsx_vertex_batch.c'])
    execution('vertex-compute-game-build-20261113-08','incremental-build');rows=[]
    for short,mode,label,fps in (('hc','Validate','gameplay',60),('hc-runtime','Runtime','gameplay-stack',120)):
        bundle='vertex-fresh-game-'+short+'-20261113-01';folder=BASE/bundle/'cohort/session';r=load(folder/'report.json')
        request=load(folder.parent/'request.json');session=load(folder/'session.json')
        for name,entry in r['files'].items():verify(folder/name,entry['sha256'])
        for name in ('report.json','session.json'):record(folder/name)
        record(folder.parent/'request.json')
        if r['executable_sha256']!=m['executable_sha256'] or not r['gameplay_acceptance'] or r['dimensions']!=[3840,2160] or float(r['speed_control'])!=1 or r['case']!='HardwareCrack' or r['mode']!=mode:
            raise ValueError('Wrong HC identity/scope')
        if request['prepare_mode']!='shared' or request['max_fps']!=fps or not r['debug_device'] or r['vertex_diagnostic']!=(mode=='Validate') or request['stack_samples']!=(mode=='Runtime'):
            raise ValueError('Wrong diagnostic/profiling controls')
        measurement=load(folder/'measurement/report.json')
        if measurement['guest_memory_writes'] or measurement['profile_before_sha256']!=measurement['profile_after_sha256'] or 'verified' not in measurement['outcome'].lower():raise ValueError('Native layout/motion/pause/save acceptance absent')
        p=load(folder/'measurement-inputs'/Path(measurement['measurement']['path']).name)
        if p['seconds']!=10 or p['count']<5 or any(float(x['speed'])!=1 for x in p['samples']):raise ValueError('Measured window not 1x')
        bitmaps=list((folder/'captures').rglob('backbuffer.bmp'))
        if not bitmaps:raise ValueError('Native capture absent')
        for file in bitmaps:
            with file.open('rb') as f:h=f.read(26)
            if h[:2]!=b'BM' or struct.unpack_from('<i',h,18)[0]!=3840 or abs(struct.unpack_from('<i',h,22)[0])!=2160:raise ValueError('Wrong native capture size')
        raw=(folder/'session-files'/Path(session['stderr']).name).read_text(encoding='utf-8-sig',errors='replace')
        if '[VTX-COMPUTE-ERROR]' in raw or re.search(r'\[D3D12-IQ\]\[sev=[01] ',raw):raise ValueError('GPU/debug error')
        for tag,key in (('STATS','stats'),('ADMISSION','admission'),('SHARING','sharing'),('RUN','run_profiles')):
            actual=[{k:float(v) if k.endswith('_ms') else int(v) for k,v in re.findall(r'(\w+)=([0-9.]+)',s)} for s in re.findall(r'\[VTX-COMPUTE-'+tag+r'\] (.*)',raw)]
            if actual!=r[key] or not actual:raise ValueError('Raw counter archive differs: '+key)
            for x,y in zip(actual,actual[1:]):
                if any(y[k]<v for k,v in x.items()):raise ValueError('Counters decreased')
        stats=r['stats'][-1];ad=r['admission'][-1];run=r['run_profiles'][-1];share=r['sharing'][-1]
        if not run['fresh_job_rejects'] or run['fresh_job_rejects']+run['fresh_cpu_room_rejects']>run['preflight_rejects'] or run['avoided_table_clear_bytes']!=run['preflight_rejects']*262144:
            raise ValueError('Fresh budget path/analytic clear accounting absent')
        if run['fresh_job_rejects']>ad['reject_job'] or not stats['takeovers'] or ad['capture_failures'] or not share['committed_calls_saved'] or not stats['graphics_gpu'] or not stats['graphics_cpu']:
            raise ValueError('Job pressure/shared capture/mixed fallback not exercised')
        if mode=='Validate':
            if not stats['checks'] or not stats['checked_jobs']:raise ValueError('Full VB comparison absent')
        elif stats['checks'] or stats['checked_jobs']:raise ValueError('Runtime unexpectedly full-VB diagnostic')
        if r['performance_validated'] or r['unique_game_frames_proven']:raise ValueError('Unsupported performance promotion')
        rows.append(dict(profile=r['profile'],mode=mode,stats=stats,admission=ad,run_profile=run,sharing=share,
            host_idle_screen=execution(bundle,label),archive=str(folder.relative_to(ROOT))))

    stack=BASE/'vertex-fresh-game-hc-runtime-20261113-01';derived=load(stack/'stacks.json');record(stack/'stacks.json');execution(stack.name,'symbolize')
    folder=stack/'cohort/session';measurement=load(folder/'measurement/report.json');session=load(folder/'session.json')
    p=load(folder/'measurement-inputs'/Path(measurement['measurement']['path']).name);cpu={t['tid']:t for t in p['cpu_threads']}
    verify(folder/'measurement-inputs'/Path(derived['measurement']).name,derived['measurement_sha256'])
    helper=load(stack/'baseline/identity.json');record(stack/'baseline/identity.json')
    for entry in helper['files'].values():
        if isinstance(entry,dict) and 'frozen' in entry:verify(ROOT/entry['frozen'],entry['sha256'])
    if derived['executable_sha256']!=m['executable_sha256'] or derived['pdb_sha256']!=m['pdb_sha256']:raise ValueError('Wrong frozen stack executable/PDB')
    hot=[]
    for t in derived['threads']:
        report=load(folder/'measurement-inputs'/Path(t['report']).name);sample=report['sampling']
        if t['samples_in_window']<100 or report['session']['stamp']!=session['stamp'] or sample['pid']!=session['pid'] or sample['cpu_time_query_failures'] or sample['sampler_sha256']!=helper['files']['executable']['sha256'] or sample['mode']!='snapshot-stack-unwind':raise ValueError('Stack identity/coverage differs')
        with (folder/'measurement-inputs'/Path(sample['timeline_file']).name).open(encoding='utf-8-sig') as f:count=sum(1 for _ in csv.DictReader(f))
        if count!=sample['samples']:raise ValueError('Stack raw count differs')
        hot.append(dict(tid=t['tid'],cpu=cpu.get(t['tid']),samples=t['samples_in_window'],max_suspend_ms=t['max_suspend_ms'],leaves=t['leaf_function_counts'][:10]))
    if len(hot)<4:raise ValueError('Insufficient selected thread coverage')
    off=BASE/'vertex-fresh-default-off-20261113-01/build-check';o=load(off/'report.json')
    if o['vertex_compute_option']!='OFF' or not o['executable_unchanged'] or len(o['objects'])!=5:raise ValueError('Default-off compatibility scope differs')
    verify(Path(o['frozen_library']),o['runtime_library_sha256'])
    for entry in o['objects'].values():verify(Path(entry['frozen']),entry['sha256'])
    record(off/'report.json');record(off/'CMakeCache-after.txt')
    for label in ('runtime-off','recorder-regression','source-check','preview-guard'):execution('vertex-fresh-default-off-20261113-01',label)
    identities=ROOT/'artifacts/merged-performance-preserved-identities-20261112.json';record(identities)
    for entry in load(identities):verify(ROOT/entry['path'],entry['sha256'])
    verify(ROOT/'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    for cwd in (ROOT,ROOT/'tools/ps3recomp'):
        if subprocess.check_output(['git','diff','--cached','--name-only'],cwd=cwd).strip():raise ValueError('Unexpected staged edits')
    prior=ROOT/'docs/performance/120hz-research/vertex-shared-capture-20261113.json';record(prior)
    result=dict(state='r8_fresh_job_preflight_hc_and_stack_passed',verified_hashes=len(hashes),sha256=hashes,executable_sha256=m['executable_sha256'],isa=isa,
        differential=test,cohorts=rows,stack_hotspots=hot,generic_append_source_unchanged=True,packet_decoder_shader_backend_unchanged=True,
        prior_r7_evidence=str(prior.relative_to(ROOT)),default_off_runtime_library_sha256=o['runtime_library_sha256'],performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
        limitations=['Only new r8 HC diagnostic/Runtime sessions were run; prior r7 TR/SO/fallback evidence is separate.',
            'Fresh predicate is only for independent runs. Empty draws and zero-room continuation reuse are explicitly preserved.',
            'Clear bytes are analytic eliminated work; counters include boot/layout/pause and runs later materialized. No FPS or bandwidth inference.',
            'Stack counts include waits and brief suspensions; Runtime retains D3D12 debug, profiling and hidden presentation.',
            'Stable host A/B, visible scanout, general guest writer synchronization, unique game frames and 4K120 remain unproven.'])
    with a.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(dict(state=result['state'],verified_hashes=len(hashes),cohorts=len(rows),hc_run=rows[0]['run_profile'],performance_validated=False)))

if __name__=='__main__':main()
