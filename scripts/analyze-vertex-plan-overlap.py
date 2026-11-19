"""Estimate overlap-only, aligned source-span sharing in frozen real draw captures."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--capture',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    source=a.capture.resolve();source.relative_to(ROOT/'artifacts');rows=[];hashes={}
    for case in ('hc','tr','so'):
        directory=source/(case+'-capture')
        for file in sorted(directory.glob('draw-*.json')):
            if not file.with_suffix('.complete').exists():continue
            m=json.loads(file.read_text(encoding='utf-8-sig'))
            if m['status'] or not m['postcheck_bytes_equal'] or not m['postcheck_mapping_equal']:raise ValueError('Unstable capture')
            groups={};payload=0;spans=m['spans'];original=m['count']*4
            for s in spans:
                original+=(s['bytes']+35)&~3;payload+=s['bytes']
                groups.setdefault((s['location'],s['offset']%4),[]).append((s['offset'],s['offset']+s['bytes']))
            if original!=m['raw_bytes']:raise ValueError('Raw layout does not match captured span accounting')
            merged=[]
            for key,ranges in groups.items():
                active=None
                for start,end in sorted(ranges):
                    if active is not None and start<active[1]:active=(active[0],max(active[1],end))
                    else:
                        if active is not None:merged.append((*key,*active))
                        active=(start,end)
                if active is not None:merged.append((*key,*active))
            compact=m['count']*4+sum(((end-start+35)&~3) for _,_,start,end in merged)
            unique=sum(end-start for _,_,start,end in merged)
            rows.append(dict(case=case,metadata=str(file.relative_to(ROOT)),references=m['count'],spans=len(spans),
                aligned_overlap_groups=len(merged),raw_bytes=original,projected_shared_raw_bytes=compact,
                source_bytes=payload,overlap_source_bytes=payload-unique))
            hashes[str(file.relative_to(ROOT))]=hashlib.sha256(file.read_bytes()).hexdigest()
    totals=[]
    for case in ('hc','tr','so'):
        selected=[r for r in rows if r['case']==case]
        if not selected:raise ValueError('No complete captures: '+case)
        raw=sum(r['raw_bytes'] for r in selected);compact=sum(r['projected_shared_raw_bytes'] for r in selected)
        totals.append(dict(case=case,packets=len(selected),raw_bytes=raw,projected_shared_raw_bytes=compact,
            projected_raw_reduction_percent=100*(1-compact/raw),overlap_source_bytes=sum(r['overlap_source_bytes'] for r in selected)))
    result=dict(state='bounded_frozen_capture_overlap_estimate',cases=totals,draws=rows,metadata_sha256=hashes,
        implementation_complete=False,performance_validated=False,
        limitations=['Only previously captured 24 draws, not the later full HC fixed-layout session or an FPS result.',
            'Merges require same location and source-offset modulo 4, with strict overlap; no disjoint gaps or cross-location alias assumptions.',
            'Sharing changes raw layout and per-attribute padding contents; all padding must remain initialized/addressable and each group needs a 32-byte zero tail.',
            'The current APIs still produce byte-identical legacy arenas. A future shared-layout API needs separate CPU/GPU correctness evidence.'])
    with a.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(totals))
if __name__=='__main__':main()
