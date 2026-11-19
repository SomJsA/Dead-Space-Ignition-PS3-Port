"""Verify title pacing, compiled clock source, original PPC and native GCM oracle."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'artifacts';BASE=ART/'performance-research'


def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))


def digest(p,algorithm='sha256'):
    h=hashlib.new(algorithm)
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():raise ValueError('Existing evidence is preserved')
    hashes={};hosts={}

    def verify(p,expected=None):
        actual=digest(p)
        if expected is not None and actual!=expected:raise ValueError('Hash differs: '+str(p))
        hashes[str(p.resolve().relative_to(ROOT))]=actual

    def tree(folder):
        for p in folder.rglob('*'):
            if p.is_file():verify(p)

    def execution(bundle,label,status=0):
        folder=BASE/bundle/'runs'/label;r=load(folder/'result.json')
        assert r['exit_code']==status and not r['interrupted']
        assert not r['selected_source_changed_during_command'] and not r['tracked_source_changed_during_command']
        for name,entry in r['logs'].items():verify(folder/name,entry['sha256'])
        tree(folder/'source-after');verify(folder/'result.json');verify(folder/'command.json')
        hosts[bundle+'/'+label]=r['host']['idle_screen']

    for b,l,s in (
        ('title-flip-gates-20261113-01','pdb-files',0),('title-flip-gates-20261113-01','guest-disassembly',1),
        ('title-flip-gates-analysis-20261113-01','analyze',0),
        ('title-flip-gates-ppc-20261113-01','decode',1),('title-flip-gates-ppc-20261113-01','decode-cr7',0),
        ('title-flip-gates-ppc-20261113-01','decode-one-shot',0),
        ('title-time-paths-20261113-01','extract',0),('title-time-paths-20261113-01','extract-clock',0),
        ('title-gcm-oracle-20261113-01','compile',1),('title-gcm-oracle-windows-20261113-01','oracle',1),
        ('title-gcm-fixture-fix-20261113-01','oracle',0),
        ('title-clock-interface-20261113-01','inspect',1),('title-clock-interface-20261113-01','inspect-utf8',0),
    ):execution(b,l,s)
    gate_folder=ART/'title-flip-gates-20261113-01';tree(gate_folder)
    gate=load(gate_folder/'report.json')
    exe=ART/'vertex-compute-game-avx2-20261113-r10/DSIgnitionProbe.exe';pdb=exe.with_suffix('.pdb')
    verify(exe,gate['executable_sha256']);verify(pdb,gate['pdb_sha256'])
    assert gate['window_samples']==551 and gate['samples_with_gate_and_usleep']==328
    assert any(x['line']==5028 and x['samples']>=328 for x in gate['gate_source_line_counts'])
    dump=BASE/'title-flip-gates-20261113-01/runs/pdb-files/stdout.log';verify(dump,gate['pdb_dump_sha256'])
    checksums={}
    for line in dump.read_text(encoding='utf-8',errors='replace').splitlines():
        m=re.fullmatch(r'- \(MD5: ([0-9A-F]{32})\) (.+)',line)
        if m:checksums[m[2].replace('\\','/').lower()]=m[1].lower()
    for relative,identity in gate['sources'].items():
        p=ROOT/relative;verify(p,identity['sha256']);assert digest(p,'md5')==identity['md5']
        compiled_path=str(p)
        prefix='artifacts/performance-research/frame-lineage-20261113-01/source-initial/files/'
        if relative.replace('\\','/').startswith(prefix):compiled_path=str(ROOT/relative.replace('\\','/')[len(prefix):])
        assert checksums[compiled_path.replace('\\','/').lower()]==identity['md5']
    for name,entry in gate['excerpts'].items():verify(gate_folder/'functions'/('func_'+name+'.cpp'),entry['sha256'])
    archive=ART/'geometry-rz-hoist-hc-20261113-01/session'
    sample=load(archive/'measurement-inputs/hc-stress-120-vha-20261113-measurement-thread-87584.json')
    timeline=archive/'measurement-inputs'/Path(sample['sampling']['timeline_file']).name
    verify(timeline,gate['timeline_sha256'])
    verify(archive/'measurement-inputs/hc-stress-120-vha-20261113-measurement-thread-87584.json',gate['sampler_report_sha256'])
    native=load(archive/'measurement/report.json')
    verify(archive/'measurement-inputs'/Path(native['measurement']['path']).name,gate['measurement_sha256'])
    for n in ('01','02','03'):tree(ART/('title-flip-gates-ppc-20261113-'+n))
    ppc_folder=ART/'title-flip-gates-ppc-20261113-03';ppc=load(ppc_folder/'report.json')
    assert ppc['decoded_instructions']==149 and len(ppc['assertions'])==13
    ins={int(x['address'],16):(x['mnemonic'],x['operands']) for x in ppc['assertions']}
    assert ins[0x14130]==('bl','0x210308') and ins[0x14144]==('bne','cr7, 0x1412c')
    assert ins[0x13fc8]==('beq','cr7, 0x14130') and ins[0x13fdc]==('stb','r0, 0xe0(r30)')
    verify(ROOT/'game/work/NPUB30269/EBOOT.ELF',ppc['original_eboot_sha256'])
    verify(BASE/'title-flip-gates-ppc-20261113-01/source-initial/files/game/work/NPUB30269/EBOOT.ELF',ppc['original_eboot_sha256'])
    verify(ppc_folder/'func_00013F60.ppc64be.bin',ppc['original_bytes_sha256'])
    for n in ('01','02'):tree(ART/('title-time-paths-20261113-'+n));tree(ART/('title-clock-interface-20261113-'+n))
    time_folder=ART/'title-time-paths-20261113-02';time=load(time_folder/'report.json')
    assert time['graph_nodes']==7482 and len(time['functions'])==14
    verify(gate_folder/'report.json',time['bound_report_sha256'])
    for name,entry in time['functions'].items():verify(time_folder/'functions'/('func_'+name+'.cpp'),entry['sha256'])
    clock_folder=ART/'title-clock-interface-20261113-02';clock=load(clock_folder/'report.json')
    assert clock['vtable']==0x271388 and clock['toc_slot']==0x27bea4
    v={x['offset']:x['code'] for x in clock['entries']}
    assert (v[0x10],v[0x44],v[0x14])==(0x13d48,0x13f60,0x12ebc)
    verify(time_folder/'report.json',clock['bound_time_report_sha256'])
    verify(time_folder/'functions/func_00012EBC.cpp',clock['getter_sha256'])
    verify(time_folder/'functions/func_00212368.cpp',clock['clock_stub_sha256'])
    for relative,identity in clock['host_compiled_sources'].items():
        path=ROOT/relative;verify(path,identity['sha256']);assert checksums[str(path).replace('\\','/').lower()]==digest(path,'md5')==identity['md5']
    proof=clock['reciprocal_proof'];assert proof['magic']==2361183241434822607 and proof['excess']==152
    assert proof['divisor']*proof['magic']-(1<<proof['shift'])==proof['excess']
    assert (1<<63)*proof['excess']<1<<proof['shift'] and proof['all_int64_bound']
    records=clock_folder/'clock-division-cases.bin';verify(records,clock['case_records_sha256'])
    count=0
    for x,q,low in struct.iter_unpack('<qqI',records.read_bytes()):
        expected=abs(x)//1000*(-1 if x<0 else 1)
        assert q==expected and low==q&0xffffffff;count+=1
    assert count==clock['integer_cases']==131147
    for n in ('01','02','03'):tree(ART/('title-gcm-oracle-20261113-'+n))
    oracle_folder=ART/'title-gcm-oracle-20261113-03';oracle=load(oracle_folder/'report.json')
    assert oracle['checks']==22 and load(oracle_folder/'native-result.json')['native_exit_code']==0
    verify(oracle_folder/'gcm-flip-stream.exe',oracle['executable_sha256'])
    verify(ROOT/'tools/ps3recomp/libs/video/cellGcmSys.c',oracle['gcm_source_sha256'])
    verify(ART/'vertex-compute-game-avx2-20261113-r11/source/tools/ps3recomp/libs/video/cellGcmSys.c',oracle['gcm_source_sha256'])
    test=ROOT/'tools/ps3recomp/libs/video/tests/test_gcm_flip_stream.c';verify(test,oracle['test_source_sha256'])
    previous=BASE/'title-gcm-fixture-fix-20261113-01/source-initial/files/tools/ps3recomp/libs/video/tests/test_gcm_flip_stream.c'
    old=previous.read_text(encoding='utf-8');new=test.read_text(encoding='utf-8')
    old_line='    const uint32_t vm_size = ppu_hle_inject_base + 0x10000u;'
    new_line='    /* Init also publishes driver-info at injection base+0x31000. Reserve the\n     * declared injection window, as the real VM does, rather than just labels. */\n    const uint32_t vm_size = ppu_hle_inject_base + VM_HLE_INJECT_SIZE;'
    assert old.count(old_line)==1 and old.replace(old_line,new_line)==new
    lines=[s for s in (oracle_folder/'compiler-driver.log').read_text(encoding='utf-8-sig').splitlines() if '"-cc1"' in s]
    assert lines and all(re.findall(r'"(-O[0-3sz])"',s)[-1]=='-O3' for s in lines)
    for entry in load(ART/'merged-performance-preserved-identities-20261112.json'):verify(ROOT/entry['path'],entry['sha256'])
    for name,expected in (
        ('merged-performance-avx2-20261112','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f'),
        ('vertex-compute-game-avx2-20261113-r9','54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160'),
        ('vertex-compute-game-avx2-20261113-r11','08c15a0c4cc3bb479c2ca76d52bca76e472418ca723414891a8db8e71c21119f'),
    ):verify(ART/name/'DSIgnitionProbe.exe',expected)
    for relative in ('scripts/analyze-title-flip-gates.py','scripts/disassemble-title-flip-gates.py',
        'scripts/extract-title-time-paths.py','scripts/inspect-title-clock-interface.py',
        'scripts/test-gcm-flip-stream-windows.ps1','scripts/fixtures/test-gcm-flip-stream-windows.c',
        'scripts/verify-title-flip-gates.py','docs/performance/120hz-research/TITLE_FLIP_GATES.md','HANDOFF.md','ACTIVE_WORK.md'):
        verify(ROOT/relative)
    result=dict(state='actual_title_flip_wait_clock_units_and_native_gcm_oracle_verified',
        verified_hashes=len(hashes),sha256=hashes,wait_samples=328,window_samples=551,original_ppc_checks=13,
        clock_integer_cases=count,clock_return_unit_all_int64_proof=True,actual_gcm_checks=22,
        no_game_executable_rebuilt=True,game_runtime_source_changed=False,host_idle_screens=hosts,
        performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
        limitations=['r10 native waits and r11 flip event counts come from different runs; no per-frame causal join.',
          'Observed path waits for flip completion, while the default notifier ticks at 60Hz; not a universal proof of all title frame-rate paths.',
          'Clock provider units are proven; all gameplay time-step consumers remain unaudited.',
          'Native GCM oracle uses absent-graphics fixture world; it is not gameplay or GPU acceptance.'])
    with args.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(state=result['state'],verified_hashes=len(hashes),game_runtime_source_changed=False,goal_complete=False)))


if __name__=='__main__':main()
