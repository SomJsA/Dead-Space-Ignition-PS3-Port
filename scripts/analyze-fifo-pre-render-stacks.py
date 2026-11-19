"""Classify real walker snapshots using verified PUT-to-first-render intervals."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cohort',type=Path,required=True)
    parser.add_argument('--pdb-files',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(exist_ok=False)
    cohort=args.cohort;request=load(cohort/'request.json');session=load(cohort/'session/session.json')
    accepted=load(cohort/'session/report.json');assert accepted['gameplay_acceptance'] and accepted['dimensions']==[3840,2160]
    analysis=load(cohort/'frame-lineage-analysis.json');scope=load(cohort/'fifo-submit-analysis.json')
    assert analysis['trace_sha256']==scope['trace_sha256']==sha(cohort/'frame-lineage.jsonl')
    frozen=Path(request['frozen_provenance']['frozen_directory']);manifest=load(frozen/'manifest.json')
    exe,pdb=frozen/'DSIgnitionProbe.exe',frozen/'DSIgnitionProbe.pdb'
    assert sha(exe)==manifest['executable_sha256']==session['executable_sha256'] and sha(pdb)==session['pdb_sha256']
    with (cohort/'frame-lineage.jsonl').open('rb') as f:
        header=json.loads(f.readline());events=[json.loads(line) for line in f]
    tids={events[r['read']-1]['tid'] for r in scope['records']};assert len(tids)==1;tid=tids.pop()
    pre=[(events[r['processing_origin']-1]['qpc'],events[r['first_nonempty_batch']-1]['qpc']) for r in scope['records'] if r['first_nonempty_batch']]
    pre=sorted(pre);assert all(a<=b for a,b in pre)
    sample_path=cohort/'session/measurement-inputs'/(request['profile']+'-measurement-thread-'+str(tid)+'.json')
    wrapper=load(sample_path);sample=wrapper['sampling']
    assert sample['mode']=='snapshot-stack-unwind' and sample['pid']==session['pid'] and wrapper['session']['stamp']==session['stamp']
    assert sample['timestamp_frequency']==header['qpc_frequency']
    timeline=sample_path.parent/Path(sample['timeline_file']).name
    with timeline.open(encoding='utf-8-sig') as f:all_rows=list(csv.DictReader(f))
    assert len(all_rows)==sample['samples']
    base=int(sample['image_base'],16);size=next(m['size'] for m in sample['modules'] if int(m['base'],16)==base)
    window=analysis['measurement_window'];rows=[];addresses=set();prior=0
    for raw in all_rows:
        tick=int(raw['timestamp_ticks']);assert tick>prior;prior=tick
        if not window['start_qpc']<=tick<window['end_qpc']:continue
        pcs=[]
        for depth,text in enumerate(raw['stack'].strip(';').split(';')):
            pc=int(text,16)
            if base<=pc<base+size:
                rva=pc-base-(depth>0);pcs.append(rva);addresses.add(rva)
        leaf=int(raw['rva'],16)
        if leaf:addresses.add(leaf)
        rows.append(dict(tick=tick,leaf=leaf,module=raw['module'],frames=pcs,
                         pre_render=any(a<=tick<b for a,b in pre),thread_cpu_100ns=int(raw['thread_cpu_100ns'])))
    assert rows and any(r['pre_render'] for r in rows)
    command=[str(Path('C:/Users/somjs/AppData/Local/Programs/LLVM/bin/llvm-symbolizer.exe')),
             '--obj='+str(exe.resolve()),'--pdb='+str(pdb.resolve()),'--relative-address','--output-style=JSON']
    inputs='\n'.join(hex(a) for a in sorted(addresses))+'\n'
    (args.out/'symbolizer-command.json').write_text(json.dumps(command,indent=2))
    (args.out/'symbolizer-input.txt').write_text(inputs)
    result=subprocess.run(command,input=inputs.encode(),capture_output=True,check=True,timeout=60)
    (args.out/'symbolizer.stdout.json').write_bytes(result.stdout);(args.out/'symbolizer.stderr.log').write_bytes(result.stderr)
    decoder=json.JSONDecoder();text=result.stdout.decode();offset=0;symbols={}
    while text[offset:].strip():
        offset+=len(text[offset:])-len(text[offset:].lstrip());records,offset=decoder.raw_decode(text,offset)
        for record in records if isinstance(records,list) else [records]:symbols[int(record['Address'],16)]=record.get('Symbol',[])
    leaf,inclusive,lines=Counter(),Counter(),Counter()
    for row in rows:
        if not row['pre_render']:continue
        frames=[frame for pc in row['frames'] for frame in symbols.get(pc,[])]
        inclusive.update({f.get('FunctionName','unresolved') for f in frames})
        at=symbols.get(row['leaf'],[]) if row['leaf'] else []
        name=at[0].get('FunctionName','unresolved') if at else 'external:'+row['module']
        leaf[name]+=1
        if at:
            f=at[0];lines[(f.get('FunctionName',''),f.get('FileName',''),f.get('Line',0))]+=1
    checksums={}
    for line in args.pdb_files.read_text(encoding='utf-8',errors='replace').splitlines():
        match=re.fullmatch(r'- \(MD5: ([0-9A-F]{32})\) (.+)',line)
        if match:checksums[match[2].replace('\\','/').lower()]=match[1].lower()
    source_lines=[]
    for index,((function,file,line),count) in enumerate(lines.most_common(20)):
        path=Path(file);entry=dict(function=function,file=file,line=line,snapshots=count)
        if path.is_file() and path.resolve().is_relative_to(ROOT) and line>0:
            raw=path.read_bytes();md5=hashlib.md5(raw).hexdigest()
            assert checksums.get(str(path).replace('\\','/').lower())==md5,'Compiled hotspot source differs: '+file
            entry.update(source_sha256=sha(path),compiled_md5=md5)
            excerpt=args.out/f'source-{index:02d}.txt'
            text=raw.decode('utf-8',errors='replace').splitlines()
            excerpt.write_text('\n'.join(f'{i+1}: {text[i]}' for i in range(max(0,line-7),min(len(text),line+6)))+'\n',encoding='utf-8')
            entry['excerpt']=excerpt.name
        source_lines.append(entry)
    cpu=[r['thread_cpu_100ns'] for r in rows if r['thread_cpu_100ns']>=0]
    report=dict(state='actual_walker_pre_render_snapshots_symbolized',executable_sha256=sha(exe),pdb_sha256=sha(pdb),
                trace_sha256=analysis['trace_sha256'],scope_analysis_sha256=sha(cohort/'fifo-submit-analysis.json'),
                sampler_sha256=sha(sample_path),timeline_sha256=sha(timeline),pdb_dump_sha256=sha(args.pdb_files),
                native_tid=tid,measurement_window=window,window_snapshots=len(rows),pre_render_snapshots=sum(r['pre_render'] for r in rows),
                scope_records=len(scope['records']),scope_records_without_first_batch=sum(not r['first_nonempty_batch'] for r in scope['records']),
                cpu_counter_window_seconds=(max(cpu)-min(cpu))/1e7 if cpu else None,max_suspend_ms=sample['max_suspend_ms'],
                pre_render_leaf=[dict(function=f,snapshots=n) for f,n in leaf.most_common(20)],
                pre_render_inclusive=[dict(function=f,snapshots=n) for f,n in inclusive.most_common(20)],source_lines=source_lines,
                performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
                limitations=['Stack snapshots include waits and sampling bias; counts are not CPU percentages.',
                             'Native stack capture briefly suspends the observed thread and adds overhead; excluded from performance A/B.',
                             'Pre-render intervals are unions of audited selected marker scopes; not unique game update IDs.',
                             'Non-leaf return PCs use PC-1 for source association; incomplete unwinds/inlining can hide work.'])
    (args.out/'report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({k:report[k] for k in ('native_tid','window_snapshots','pre_render_snapshots','pre_render_leaf')}))


if __name__=='__main__':main()
