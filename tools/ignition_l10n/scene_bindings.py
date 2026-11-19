"""Read-only TEXT object/font/scissor bindings; no inferred movie timestamps."""
from __future__ import annotations
import argparse
from collections import Counter
import json
from pathlib import Path
import struct
try:
    from .formats import Bundle,chunk_map,read_fonts,read_texts,sha
except ImportError:
    from formats import Bundle,chunk_map,read_fonts,read_texts,sha


def inspect(bundle: Bundle) -> dict:
    parts=chunk_map(bundle.ptex)
    texts={int(row['key'],16):row['source'] for row in read_texts(bundle.ptex)}
    result={'text_entries':len(texts),'objects':0,'bindings':[],
        'scope':'Initial static references only. Missing direct bindings do not prove text unused; scripts can select it at runtime.'}
    if b'OBJS' not in parts:
        result['unbound_initial_text_keys']=[f'{key:08X}' for key in sorted(texts)]
        return result
    objects=parts[b'OBJS'];data=objects.data
    count=struct.unpack_from('>I',data,24)[0]
    if 28+count*16>16+objects.used:
        raise ValueError('Object table exceeds used chunk')
    records=[struct.unpack_from('>I4sII',data,28+16*i) for i in range(count)]
    by_key={row[0]:row for row in records}
    if len(by_key)!=count or list(by_key)!=sorted(by_key):
        raise ValueError('Expected unique, hash-sorted object table')
    fonts={row['key']:row for row in read_fonts(bundle.ptex)} if b'FONT' in parts else {}
    bindings=[]
    for key,kind,offset,flags in records:
        if kind!=b'TEXT':continue
        start=16+offset
        if start<28+count*16 or start+68>16+objects.used:
            raise ValueError('TEXT property record exceeds object property storage')
        words=struct.unpack_from('>17I',data,start)
        font_key,text_key,self_key=words[:3]
        if self_key!=key or text_key not in texts or font_key not in fonts:
            raise ValueError('TEXT object identity, text or font reference differs')
        scissor=words[4]
        if scissor and (scissor not in by_key or by_key[scissor][1]!=b'SCIS'):
            raise ValueError('TEXT word4 does not reference a SCIS object')
        font=fonts[font_key]
        bindings.append({'object_key':f'{key:08X}','text_key':f'{text_key:08X}',
            'font_key':f'{font_key:08X}','native_font_height':struct.unpack_from('>I',font['descriptor'],20)[0],
            'scissor_key':f'{scissor:08X}','property_offset':offset,'object_flags':flags,
            'source':texts[text_key],'property_words':[f'{value:08X}' for value in words]})
    bound={int(row['text_key'],16) for row in bindings}
    result.update(objects=count,object_types=dict(Counter(row[1].decode('ascii') for row in records)),
        bindings=bindings,unbound_initial_text_keys=[f'{key:08X}' for key in sorted(texts.keys()-bound)],
        static_layout_chunk_sha256={tag.decode('ascii'):sha(parts[tag].data) for tag in [b'KFRM',b'OBJS',b'SCNE'] if tag in parts})
    # These floats are deliberately not presented as Bink cue times. Their
    # runtime interpretation must be proven before adding timed overlay events.
    if b'KFRM' in parts:
        tracks=parts[b'KFRM'];n=struct.unpack_from('>I',tracks.data,16)[0]
        if 20+n*20>16+tracks.used:raise ValueError('KFRM table exceeds used chunk')
        values=[struct.unpack_from('>IIIff',tracks.data,20+i*20) for i in range(n)]
        if {row[0] for row in values}!=by_key.keys():raise ValueError('KFRM/object identities differ')
        result['track_records']=n
        result['track_last_pair_raw_counts']=dict(Counter(f'{row[3]:g},{row[4]:g}' for row in values))
    return result


def audit(catalog_path: Path,built: Path|None=None) -> dict:
    catalog=json.loads(catalog_path.read_text(encoding='utf-8-sig'))
    resources=[]
    for source in catalog['resources']:
        if source['language']!='en':continue
        path=Path(source['source_path'])
        bundle=Bundle.read_raw(path) if source.get('container_type')=='raw' else Bundle.read(path)
        if sha(bundle.original)!=source['sha256']:raise ValueError('Source changed')
        if source.get('container_type')=='raw' and any(
                sha(path.with_suffix(ext).read_bytes())!=digest
                for ext,digest in source['companion_sha256'].items()):
            raise ValueError('Source companion stream changed')
        report=inspect(bundle)
        report.update(resource=source['file'],source_sha256=source['sha256'])
        if built:
            target=built/source['file']
            rebuilt=Bundle.read_raw(target) if source.get('container_type')=='raw' else Bundle.read(target)
            changed=inspect(rebuilt)
            before=[{k:v for k,v in row.items() if k!='source'} for row in report['bindings']]
            after=[{k:v for k,v in row.items() if k!='source'} for row in changed['bindings']]
            if before!=after or report.get('static_layout_chunk_sha256')!=changed.get('static_layout_chunk_sha256'):
                raise ValueError('Translation changed native object/font/scissor/layout bindings')
            report['rebuilt_static_bindings_identical']=True
        resources.append(report)
    return {'scope':'Read-only initial native TEXT bindings, all English resource containers. Not a movie timing map and not proof of runtime visibility.','catalog_sha256':sha(catalog_path.read_bytes()),'resources':resources,
        'counts':{'resources':len(resources),'text_entries':sum(r['text_entries'] for r in resources),'text_object_bindings':sum(len(r['bindings']) for r in resources)}}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog',type=Path,required=True)
    parser.add_argument('--built',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():raise FileExistsError('Existing binding evidence is preserved')
    result=audit(args.catalog,args.built)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result['counts']))
