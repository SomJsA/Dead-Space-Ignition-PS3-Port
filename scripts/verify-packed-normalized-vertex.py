"""Recheck r19 FP semantics, frozen objects, native games and preserved failures."""
import argparse
from collections import Counter
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1];ART=ROOT/'artifacts';BASE=ART/'performance-research'


def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def imported(name,path):
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module);return module


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():raise ValueError('Existing packed proof preserved')
    hashes={};hosts={};executions=[]

    def verify(path,expected=None):
        actual=sha(path)
        if expected is not None:assert actual==expected,'Hash differs: '+str(path)
        hashes[str(path.resolve().relative_to(ROOT))]=actual

    def tree(folder):
        assert folder.is_dir(),str(folder)
        for path in folder.rglob('*'):
            if path.is_file():verify(path)

    cases={'packed-normalized-vertex-20261113-01':{'oracle':1,'oracle-diagnostics':1,'oracle-strict-fenv':0,'oracle-all-exception-masks':0},
           'packed-normalized-r19-build-20261113-01':{'build':0},'packed-normalized-game-20261113-01':{'hc':1},
           'packed-normalized-game-20261113-02':{'hc-offline':0,'tr':0,'so':0},
           'packed-normalized-integration-20261113-01':{'codegen':0,'off':1,'guards':0,'pdb':0,'off-absolute-path':0,'stacks':0}}
    for bundle,labels in cases.items():
        for label,status in labels.items():
            folder=BASE/bundle/'runs'/label;r=load(folder/'result.json')
            assert r['exit_code']==status and not r['interrupted']
            assert not r['selected_source_changed_during_command'] and not r['tracked_source_changed_during_command']
            for name,entry in r['logs'].items():verify(folder/name,entry['sha256'])
            verify(folder/'command.json');verify(folder/'result.json');tree(folder/'source-before');tree(folder/'source-after')
            hosts[bundle+'/'+label]=r['host']['idle_screen'];executions.append([bundle,label,status])
    frozen=ART/'vertex-compute-game-avx2-20261113-r19';m=load(frozen/'manifest.json');tree(frozen)
    verify(frozen/'DSIgnitionProbe.exe','e0108468223b6d3f8f84dae3d06951a2f3d32d5d2e085c31f1a2301705199a73')
    verify(frozen/'DSIgnitionProbe.pdb','7d8464e139aeefc828660786a944c5b9a45d3144e295774af05f3f707156dc0b')
    for relative,digest in m['selected_source_sha256'].items():verify(frozen/'source'/relative,digest);verify(ROOT/relative,digest)
    previous=load(ART/'vertex-compute-game-avx2-20261113-r18/manifest.json')
    assert {k:(previous['build_options'].get(k),v) for k,v in m['build_options'].items() if previous['build_options'].get(k)!=v}=={'PORT_RSX_VERTEX_PACKED_SIMD':(None,'True')}
    assert m['research_vertex_packed_simd'] and m['research_vertex_fetch_simd'] and m['generated_geometry_rz_sha256']==previous['generated_geometry_rz_sha256']
    for relative,digest in m['generated_geometry_rz_sha256'].items():verify(frozen/'generated_geometry_leaf_rz'/relative,digest)
    proof=load(frozen/'vertex-simd-compile-command.json');verify(frozen/'vertex-simd-compile-command.json',m['vertex_simd_compile_command_sha256'])
    assert proof['packed_normalized'] and proof['command'].count('-DRSX_VERTEX_PACKED_SIMD=1')==1 and proof['command'].count('-DRSX_VERTEX_FETCH_SIMD=1')==1
    isa=load(frozen/'cpu-isa-audit.json');assert isa['executable_sha256']==m['executable_sha256'] and isa['avx512_candidate_count']==0 and isa['decoded_instructions']==13398114
    native=ART/'packed-normalized-native-build-20261113-01';tree(native);objects=load(native/'report.json')
    old={r['source']:r['object_sha256'] for r in load(ART/'selective-vertex-native-build-20261113-01/report.json')['objects']}
    assert len(objects['objects'])==5 and objects['executable_sha256']==m['executable_sha256']
    for r in objects['objects']:verify(native/(r['source']+'.obj'),r['object_sha256']);assert r['object_sha256']==old[r['source']]
    stage=ROOT/'port/ds-ignition'/('probe-freeze-'+m['name']);identity=load(stage/'frozen-build.json');verify(stage/'frozen-build.json')
    for relative,digest in identity['stage_files'].items():verify(stage/relative,digest)
    for name in ('packed-normalized-fetch-object-20261113-01','packed-normalized-codegen-20261113-01','packed-normalized-build-guards-20261113-01',
                 'packed-normalized-synthetic-launch-guard-20261113-01','packed-normalized-off-20261113-01','packed-normalized-off-20261113-02',
                 'packed-normalized-pre-render-stacks-20261113-01',*[f'packed-normalized-oracle-20261113-0{i}' for i in range(1,5)]):tree(ART/name)
    obj=load(ART/'packed-normalized-fetch-object-20261113-01/report.json')
    verify(ART/'packed-normalized-fetch-object-20261113-01/rsx_vertex_fetch.c.obj',obj['fetch_object_sha256'])
    assert obj['executable_sha256']==m['executable_sha256'] and obj['packed_shuffle_instructions']==8 and not obj['hardware_half_conversion']
    codegen=load(ART/'packed-normalized-codegen-20261113-01/report.json')
    assert [r['zero_lane_divisors'] for r in codegen['records']]==[2,0]
    assert codegen['records'][1]['object_sha256']==obj['fetch_object_sha256'] and codegen['records'][1]['division_instructions']==6
    assert load(ART/'packed-normalized-build-guards-20261113-01/report.json')['no_game_launched']
    off=load(ART/'packed-normalized-off-20261113-02/report.json')
    assert off['removed_macro']=='RSX_VERTEX_PACKED_SIMD' and off['records'][0]['normalized_sha256']==off['records'][1]['normalized_sha256']
    oracle=load(ART/'packed-normalized-oracle-20261113-04/report.json');totals=Counter()
    assert oracle['packed_normalized']
    for mode in oracle['modes']:
        r=mode['result'];assert r['candidate_modes']==2 and r['mxcsr_environments']==16 and r['legacy_alias_counterexample']
        for key in ('full_state_cases','dense_cases','normalized_dense_cases','normalized_mask_cases','precision_trap_cases','protected_cases','destination_protected_cases'):totals[key]+=r[key]
    assert totals==dict(full_state_cases=263168,dense_cases=25211840,normalized_dense_cases=8421376,normalized_mask_cases=12288,
                        precision_trap_cases=27648,protected_cases=960,destination_protected_cases=960)
    verify(ROOT/'tools/ps3recomp/libs/video/rsx_vertex_fetch.c',oracle['candidate_source_sha256']);verify(ROOT/'tools/ps3recomp/libs/video/rsx_vertex_simd.h',oracle['candidate_header_sha256'])
    games=[]
    for case,expected in (('hc',510),('tr',609),('so',604)):
        cohort=ART/('packed-normalized-'+case+'-20261113-01');tree(cohort);request=load(cohort/'request.json');session=load(cohort/'session/session.json')
        accepted=load(cohort/'session/report.json');native=load(cohort/'session/measurement/report.json');packed=load(cohort/'packed-mode-validation.json')
        assert accepted['gameplay_acceptance'] and accepted['dimensions']==[3840,2160] and accepted['speed_control']=='1'
        assert session['executable_sha256']==m['executable_sha256'] and session['pdb_sha256']==m['pdb_sha256']
        assert request['vertex_simd']=='1' and request['spu_float_rz']=='1' and request['max_fps']==120 and request['research_vertex_packed_simd']
        assert packed['compiled'] and packed['session_option_present']==(case!='hc') and packed['compile_proof_sha256']==m['vertex_simd_compile_command_sha256']
        assert session['flags']['D3D12_VERTEX_SIMD']=='1' and not native['guest_memory_writes']
        assert '[VP-FETCH] startup_requested=1 actual=1' in (cohort/'session/session-files'/Path(session['stderr']).name).read_text(encoding='utf-8',errors='replace').splitlines()
        if case!='tr':assert native['profile_before_sha256']==native['profile_after_sha256']
        bundle='packed-normalized-game-20261113-01' if case=='hc' else 'packed-normalized-game-20261113-02'
        files=load(BASE/bundle/'runs'/case/'command.json')['source_before']['selected_files']
        basic=imported('basic_'+case,ROOT/files['scripts\\analyze-frame-lineage.py']['file'])
        measurement=cohort/'session/measurement-inputs'/Path(native['measurement']['path']).name
        replay=basic.analyze(cohort/'frame-lineage.jsonl',request['frame_lineage_run_id'],session['pid'],measurement,cohort/'session/measurement/report.json')
        assert replay==load(cohort/'frame-lineage-analysis.json')
        marker=imported('marker_'+case,ROOT/files['scripts\\analyze-flip-marker-lineage.py']['file'])
        markers=marker.analyze(cohort/'frame-lineage.jsonl',True,replay['measurement_window']);assert markers==load(cohort/'flip-marker-analysis.json')
        # These imports use adjacent helpers; all three must match this game's archive.
        for name in ('analyze-fifo-submit-scope.py','analyze-frame-lineage.py','analyze-flip-wait-latency.py'):verify(ROOT/'scripts'/name,sha(ROOT/files['scripts\\'+name]['file']))
        scope=imported('scope_'+case,ROOT/'scripts/analyze-fifo-submit-scope.py').analyze(cohort/'frame-lineage.jsonl',markers['selected_marker_records'])
        assert scope==load(cohort/'fifo-submit-analysis.json') and scope['all_selected_qpc_ordered'] and len(scope['records'])==markers['strict_scope_tokens']
        if expected is not None:assert scope['matched_selected_requests']==expected
        games.append(dict(case=case,requests=scope['matched_selected_requests'],ready_values_observed=scope['selected_ready_values_observed'],advanced=scope['consuming_put_advanced_records']))
    hot=load(ART/'packed-normalized-pre-render-stacks-20261113-01/report.json');assert hot['executable_sha256']==m['executable_sha256'] and hot['pdb_sha256']==m['pdb_sha256']
    cohort=ART/'packed-normalized-hc-20261113-01';request=load(cohort/'request.json')
    sampler=cohort/'session/measurement-inputs'/(request['profile']+'-measurement-thread-'+str(hot['native_tid'])+'.json')
    sample=load(sampler)['sampling'];timeline=sampler.parent/Path(sample['timeline_file']).name;verify(sampler,hot['sampler_sha256']);verify(timeline,hot['timeline_sha256'])
    text=(ART/'packed-normalized-pre-render-stacks-20261113-01/symbolizer.stdout.json').read_text();decoder=json.JSONDecoder();offset=0;symbols={}
    while text[offset:].strip():
        offset+=len(text[offset:])-len(text[offset:].lstrip());records,offset=decoder.raw_decode(text,offset)
        for record in records if isinstance(records,list) else [records]:symbols[int(record['Address'],16)]=record.get('Symbol',[])
    counts=Counter();window=hot['measurement_window']
    with timeline.open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            if window['start_qpc']<=int(row['timestamp_ticks'])<window['end_qpc']:
                counts['window']+=1
                for symbol in symbols.get(int(row['rva'],16),[]):
                    if symbol['FunctionName'] in ('rsx_vertex_snorm16_simd','rsx_vertex_ub_normalized_simd'):counts[symbol['FunctionName']]+=1
    assert counts['window']==hot['window_snapshots']==639 and counts['rsx_vertex_snorm16_simd']>0
    pdb=BASE/'packed-normalized-integration-20261113-01/runs/pdb/stdout.log';verify(pdb,hot['pdb_dump_sha256']);checksums={}
    for line in pdb.read_text(encoding='utf-8',errors='replace').splitlines():
        match=re.fullmatch(r'- \(MD5: ([0-9A-F]{32})\) (.+)',line)
        if match:checksums[match[2].replace('\\','/').lower()]=match[1].lower()
    for name in ('rsx_vertex_fetch.c','rsx_vertex_simd.h'):
        path=ROOT/'tools/ps3recomp/libs/video'/name;assert checksums[str(path).replace('\\','/').lower()]==hashlib.md5(path.read_bytes()).hexdigest()
    for revision,old in (('r18',previous),):
        for file,key in (('DSIgnitionProbe.exe','executable_sha256'),('DSIgnitionProbe.pdb','pdb_sha256')):verify(ART/('vertex-compute-game-avx2-20261113-'+revision)/file,old[key])
    for entry in load(ART/'merged-performance-preserved-identities-20261112.json'):verify(ROOT/entry['path'],entry['sha256'])
    verify(ART/'merged-performance-avx2-20261112/DSIgnitionProbe.exe','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    policy=load(BASE/'quota-reset-policy-20261113.json');assert policy['authorization_closed'] and policy['automatic_redemptions']==0
    for relative in ('scripts/verify-packed-normalized-vertex.py','docs/performance/120hz-research/PACKED_NORMALIZED_VERTEX.md','HANDOFF.md','ACTIVE_WORK.md'):verify(ROOT/relative)
    for directory in (ROOT,ROOT/'tools/ps3recomp'):assert subprocess.run(['git','diff','--cached','--quiet'],cwd=directory).returncode==0
    result=dict(state='r19_packed_normalized_vertex_correctness_passed_performance_pending',verified_hashes=len(hashes),sha256=hashes,
                executions=executions,host_idle_screens=hosts,oracle_totals=dict(totals),games=games,native_window_packed_leaf_samples=dict(counts),
                observer_objects_unchanged_from_r18=True,packed_off_preprocessing_identical_except_whitespace=True,
                original_hc_metadata_rejection_preserved=True,original_session_not_rewritten=True,
                performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
                limitations=['Host screens failed; no valid speed A/B or 4K120 unique-frame claim.',
                             'R17 scalar source is frozen; common-header provenance limits remain as in the oracle report.',
                             'Native sample includes S1 path; UB has no sampled-path confirmation if its count is absent.',
                             'Private PROFILE hash checked only for HC/SO; stack sampling perturbs timing.'])
    with args.out.open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(state=result['state'],verified_hashes=len(hashes),executions=len(executions),packed_samples=dict(counts))))


if __name__=='__main__':main()
