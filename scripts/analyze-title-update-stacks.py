"""Locate real title update/wait callers in an archived native game window."""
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


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def title_name(text):
    match=re.match(r'^(func_[0-9A-Fa-f]{8})(?:\(|$)',text)
    return match[1] if match else None


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--cohort',type=Path,required=True)
    parser.add_argument('--pdb-files',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(exist_ok=False)
    request=load(args.cohort/'request.json');session=load(args.cohort/'session/session.json')
    accepted=load(args.cohort/'session/report.json');native=load(args.cohort/'session/measurement/report.json')
    assert accepted['gameplay_acceptance'] and accepted['dimensions']==[3840,2160] and accepted['speed_control']=='1'
    frozen=Path(request['frozen_provenance']['frozen_directory']);m=load(frozen/'manifest.json')
    exe,pdb=frozen/'DSIgnitionProbe.exe',frozen/'DSIgnitionProbe.pdb'
    assert sha(exe)==session['executable_sha256']==m['executable_sha256'] and sha(pdb)==session['pdb_sha256']==m['pdb_sha256']
    window=load(args.cohort/'frame-lineage-analysis.json')['measurement_window']
    addresses=set();threads=[]
    for entry in native['profiling_threads']:
        tid=entry['tid'];path=args.cohort/'session/measurement-inputs'/(request['profile']+'-measurement-thread-'+str(tid)+'.json')
        wrapper=load(path);sample=wrapper['sampling'];assert sample['mode']=='snapshot-stack-unwind' and sample['pid']==session['pid']
        assert wrapper['session']['stamp']==session['stamp']
        timeline=path.parent/Path(sample['timeline_file']).name;base=int(sample['image_base'],16)
        size=next(module['size'] for module in sample['modules'] if int(module['base'],16)==base)
        rows=[]
        with timeline.open(encoding='utf-8-sig') as f:
            for row in csv.DictReader(f):
                if not window['start_qpc']<=int(row['timestamp_ticks'])<window['end_qpc']:continue
                frames=[]
                for depth,pc in enumerate(row['stack'].strip(';').split(';')):
                    pc=int(pc,16)
                    if base<=pc<base+size:frames.append(pc-base-(depth>0))
                leaf=int(row['rva'],16);addresses.update(frames)
                if leaf:addresses.add(leaf)
                rows.append(dict(tick=int(row['timestamp_ticks']),leaf=leaf,frames=frames))
        threads.append(dict(tid=tid,rows=rows,sampler_sha256=sha(path),timeline_sha256=sha(timeline),max_suspend_ms=sample['max_suspend_ms']))
    command=['C:/Users/somjs/AppData/Local/Programs/LLVM/bin/llvm-symbolizer.exe','--obj='+str(exe.resolve()),
             '--pdb='+str(pdb.resolve()),'--relative-address','--output-style=JSON']
    inputs='\n'.join(hex(a) for a in sorted(addresses))+'\n'
    (args.out/'symbolizer-input.txt').write_text(inputs);(args.out/'symbolizer-command.json').write_text(json.dumps(command,indent=2))
    result=subprocess.run(command,input=inputs.encode(),capture_output=True,check=True,timeout=60)
    (args.out/'symbolizer.stdout.json').write_bytes(result.stdout);(args.out/'symbolizer.stderr.log').write_bytes(result.stderr)
    decoder=json.JSONDecoder();text=result.stdout.decode();offset=0;symbols={}
    while text[offset:].strip():
        offset+=len(text[offset:])-len(text[offset:].lstrip());records,offset=decoder.raw_decode(text,offset)
        for record in records if isinstance(records,list) else [records]:symbols[int(record['Address'],16)]=record.get('Symbol',[])
    checksums={}
    for line in args.pdb_files.read_text(encoding='utf-8',errors='replace').splitlines():
        match=re.fullmatch(r'- \(MD5: ([0-9A-F]{32})\) (.+)',line)
        if match:checksums[match[2].replace('\\','/').lower()]=match[1].lower()
    summaries=[];sites={};source_cache={}
    wanted={'func_00013F60','func_00013D48','func_00013880','func_00040CDC','func_00012EBC'}
    for thread in threads:
        leaf=Counter();chains=Counter()
        for row in thread['rows']:
            at=symbols.get(row['leaf'],[]);leaf[at[0]['FunctionName'] if at else 'external/unresolved']+=1
            all_frames=[dict(frame,pc=pc) for pc in row['frames'] for frame in symbols.get(pc,[])]
            names=[title_name(f['FunctionName']) for f in all_frames if title_name(f['FunctionName'])]
            names=[name for i,name in enumerate(names) if i==0 or names[i-1]!=name]
            if not wanted.intersection(names):continue
            chains[tuple(names)]+=1
            for frame in all_frames:
                if not title_name(frame['FunctionName']):continue
                key=(frame['pc'],frame['FileName'],frame['Line'])
                if key in sites:continue
                path=Path(frame['FileName']);raw=source_cache.get(path)
                if raw is None:
                    raw=path.read_bytes();source_cache[path]=raw
                    assert checksums.get(str(path).replace('\\','/').lower())==hashlib.md5(raw).hexdigest(),'Compiled PPU source differs'
                line=frame['Line'];lines=raw.decode('utf-8',errors='replace').splitlines()
                snippet='\n'.join(f'{i+1}: {lines[i]}' for i in range(max(0,line-5),min(len(lines),line+4)))
                name='site-'+str(len(sites)).zfill(3)+'.txt';(args.out/name).write_text(snippet+'\n',encoding='utf-8')
                sites[key]=dict(frame,source_sha256=hashlib.sha256(raw).hexdigest(),compiled_md5=hashlib.md5(raw).hexdigest(),excerpt=name)
        summaries.append(dict(tid=thread['tid'],window_snapshots=len(thread['rows']),max_suspend_ms=thread['max_suspend_ms'],
                              sampler_sha256=thread['sampler_sha256'],timeline_sha256=thread['timeline_sha256'],
                              leaf_top=[dict(function=f,count=n) for f,n in leaf.most_common(8)],
                              observed_title_chains=[dict(functions=list(f),count=n) for f,n in chains.most_common()]))
    assert any(t['observed_title_chains'] for t in summaries),'No title wait/update frame in actual sampled window'
    report=dict(state='actual_title_wait_update_native_callers_bound',executable_sha256=sha(exe),pdb_sha256=sha(pdb),
                pdb_dump_sha256=sha(args.pdb_files),measurement_window=window,threads=summaries,sites=list(sites.values()),
                performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
                limitations=['Native stack sampling has suspension overhead and bias; no CPU percentages or speed comparison.',
                             'Return PCs use PC-1; inlining, trampolines and missing unwind frames can hide callers.',
                             'Wait/update stack identity is not proof of all physics dt consumers or unique GPU content.'])
    (args.out/'report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(dict(threads=[dict(tid=t['tid'],title_chains=t['observed_title_chains'][:3]) for t in summaries],source_sites=len(sites))))


if __name__=='__main__':main()
