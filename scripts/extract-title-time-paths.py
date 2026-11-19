"""Extract bound PPU timing paths and static direct-call/import evidence."""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
WANTED = {'0003E0F8','0003E3A0','0003E764','0003EB68','000407E4','00050DE0',
          '000336DC','0005408C','000F2EC0','000F2F64','0003D8D0',
          '00010338','00012EBC','00212368'}


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):
            h.update(b)
    return h.hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(exist_ok=False)
    (args.out/'functions').mkdir()
    bound=ROOT/'artifacts/title-flip-gates-20261113-01/report.json'
    source=json.loads(bound.read_text())
    nodes={};excerpts={};sources={}
    for relative,identity in source['sources'].items():
        if not relative.replace('\\','/').startswith('port/ds-ignition/recompiled/ppu_recomp_'):
            continue
        path=ROOT/relative
        if path.suffix!='.cpp':
            continue
        if sha(path)!=identity['sha256']:
            raise ValueError('Bound compiled PPU changed: '+str(path))
        sources[relative]=identity['sha256']
        current=None;body=[];prior=deque(maxlen=5);offset=0

        def finish(end):
            if current is None:return
            nodes[current]['end_line']=end
            if current in WANTED:
                raw=b''.join(body)
                (args.out/'functions'/('func_'+current+'.cpp')).write_bytes(raw)
                excerpts[current]=dict(source=relative,start_line=nodes[current]['start_line'],end_line=end,
                    byte_offset=offset,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())

        with path.open('rb') as f:
            i=0
            for i,line in enumerate(f,1):
                match=re.match(rb'void func_([0-9A-F]{8})\(ppu_context\* ctx\) \{',line)
                if match:
                    finish(i-1);current=match[1].decode();body=[];prior.clear();offset=f.tell()-len(line)
                    if current in nodes:raise ValueError('Duplicate physical function '+current)
                    nodes[current]=dict(source=relative,start_line=i,calls=[],imports=[],syscalls=[],timebase=[])
                if current is None:continue
                if current in WANTED:body.append(line)
                node=nodes[current]
                if not match:
                    for call in re.finditer(rb'ctx->lr = 0x([0-9A-F]{8}); func_([0-9A-F]{8})\(ctx\)',line):
                        node['calls'].append(dict(line=i,lr=call[1].decode(),target=call[2].decode(),kind='direct'))
                    for call in re.finditer(rb'g_trampoline_fn = .*func_([0-9A-F]{8})',line):
                        node['calls'].append(dict(line=i,target=call[1].decode(),kind='tail'))
                for imp in re.finditer(rb'ps3_hle_call\(0x([0-9A-F]{8})u',line):
                    node['imports'].append(imp[1].decode())
                if b'lv2_syscall(ctx)' in line:
                    node['syscalls'].append(dict(line=i,prior=[x.decode('utf-8',errors='replace').strip() for x in prior]))
                if b'ppu_timebase_now()' in line:node['timebase'].append(i)
                prior.append(line)
            finish(i)
    if set(excerpts)!=WANTED:raise ValueError('Missing time path function')
    (args.out/'direct-call-graph.json').write_text(json.dumps(nodes),encoding='utf-8')
    result=dict(state='compiled_title_time_path_excerpts_and_static_edges_frozen',bound_report_sha256=sha(bound),
        sources=sources,functions=excerpts,graph_nodes=len(nodes),
        selected_calls={key:nodes[key]['calls'] for key in sorted(WANTED)},
        static_imports={key:n['imports'] for key,n in nodes.items() if n['imports']},
        timebase_sites={key:n['timebase'] for key,n in nodes.items() if n['timebase']},
        performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
        limitations=['Direct and trampoline edges only; unresolved virtual/indirect calls are omitted.',
          'The lift can include unreachable data decoded as code; graph nodes and apparent timebase sites are not validated executable paths.',
          'Static call reachability is not runtime occurrence or proof of title time-step semantics.'])
    (args.out/'report.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(dict(nodes=len(nodes),extracted=len(excerpts),timebase_functions=list(result['timebase_sites']),
                         excerpt_bytes=sum(v['bytes'] for v in excerpts.values()))))


if __name__=='__main__':main()
