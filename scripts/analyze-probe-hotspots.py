"""Symbolize diagnostic snapshots inside a verified gameplay window.

Snapshot counts include waits; they are not CPU percentages. CPU counters are
reported separately, and diagnostic runs must not be mixed into A/B results.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import subprocess


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--symbolizer", default="C:/Users/somjs/AppData/Local/Programs/LLVM/bin/llvm-symbolizer.exe")
    args = parser.parse_args()
    wrapper = read(args.report)
    scene = read(wrapper["measurement"]["path"])
    session = scene["session"]
    exe = Path(session["executable"])
    assert hashlib.sha256(exe.read_bytes()).hexdigest() == session["executable_sha256"]
    assert hashlib.sha256(exe.with_suffix('.pdb').read_bytes()).hexdigest() == session["pdb_sha256"]
    origin = scene["clock_start_ticks"]
    frequency = scene["clock_frequency"]
    finish = origin+scene["seconds"]*frequency
    threads, addresses = [], set()
    for sampler in wrapper["samplers"]:
        report = args.report.parent.parent/(sampler["label"]+'.json')
        data = read(report)
        assert data["session"]["stamp"] == session["stamp"]
        sample = data["sampling"]
        assert sample["timestamp_frequency"] == frequency
        base = int(sample["image_base"],16)
        size = next(m['size'] for m in sample['modules'] if int(m['base'],16) == base)
        rows = []
        with Path(sample["timeline_file"]).open(encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                if not origin <= int(row["timestamp_ticks"]) <= finish:
                    continue
                row["rvas"] = [int(pc,16)-base for pc in row["stack"].strip(';').split(';')
                    if base <= int(pc,16) < base+size]
                addresses.update(row["rvas"])
                rows.append(row)
        threads.append((sample, rows))
    command=[args.symbolizer,'--obj='+str(exe),'--pdb='+str(exe.with_suffix('.pdb')),
             '--relative-address','--output-style=JSON']
    proc = subprocess.run(command,input='\n'.join(hex(a) for a in sorted(addresses))+'\n',
                          capture_output=True,text=True,check=True,timeout=60)
    decoder, at, symbols = json.JSONDecoder(), 0, {}
    while proc.stdout[at:].strip():
        at += len(proc.stdout[at:])-len(proc.stdout[at:].lstrip())
        records, at = decoder.raw_decode(proc.stdout,at)
        for record in records if isinstance(records,list) else [records]:
            symbols[int(record['Address'],16)] = record.get('Symbol',[])
    output=[]
    targets=['rsx_fetch_attrib','vp_record_cb','upload_tris_vp_ix','cellGcmResolveIO']
    for sample, rows in threads:
        leaf, inclusive, lines, external_sites = Counter(), Counter(), Counter(), Counter()
        for row in rows:
            names=[]
            for rva in row['rvas']:
                names.extend(s.get('FunctionName') or 'unresolved' for s in symbols.get(rva,[]))
            inclusive.update(set(names))
            ip = int(row['rva'],16)
            frames=symbols.get(ip,[])
            if frames:
                leaf[frames[0].get('FunctionName') or 'unresolved']+=1
                lines[(frames[0].get('FunctionName',''),frames[0].get('FileName',''),frames[0].get('Line',0))]+=1
            else:
                leaf['external:'+row['module']+':'+(names[0] if names else 'no-executable-frame')]+=1
                caller = symbols.get(row['rvas'][0],[]) if row['rvas'] else []
                if caller:
                    f=caller[0]
                    external_sites[(f.get('FunctionName',''),f.get('FileName',''),f.get('Line',0))]+=1
        cpu=[int(r['thread_cpu_100ns']) for r in rows if int(r['thread_cpu_100ns']) >= 0]
        output.append(dict(tid=sample['tid'],snapshots=len(rows),
            cpu_seconds=(max(cpu)-min(cpu))/1e7 if cpu else None,
            max_suspend_ms=sample['max_suspend_ms'],
            leaf=[dict(function=f,snapshots=n) for f,n in leaf.most_common(18)],
            requested_inclusive={f:inclusive[f] for f in targets},
            source_lines=[dict(function=f,file=p,line=line,snapshots=n) for (f,p,line),n in lines.most_common(15)]))
        output[-1]['external_call_sites']=[dict(function=f,file=p,line=line,snapshots=n)
            for (f,p,line),n in external_sites.most_common(15)]
    result=dict(kind='Diagnostic native 4K gameplay snapshots; excluded from A/B',
        executable_sha256=session['executable_sha256'],report=str(args.report),
        cpu_window_seconds=scene['seconds'],collected_window_seconds=scene['cpu_window_seconds'],threads=output,
        limitations=['Snapshots include waiting and do not represent CPU-time percentages.',
                     'CPU counters are separate from stack counts. Brief thread suspensions perturb diagnostics.',
                     'Inlining and incomplete unwind can hide a requested function; zero is not proof of no cost.'])
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for t in sorted(output,key=lambda t:t['cpu_seconds'] or 0,reverse=True):
        print(json.dumps({k:t[k] for k in ['tid','cpu_seconds','snapshots','requested_inclusive']}))
        print(json.dumps(t['leaf'][:6]))


if __name__ == '__main__':
    main()
