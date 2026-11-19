"""Generate an isolated, default-OFF RZ-entry-guard experiment for leaf 8318.

The ordinary generator verifies the original source, header, exits and register
sets first. Original reference/local bodies and production build are unchanged.
Both comparison builds use this same derivative, differing only in a define.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parent.parent
OPS=('fa','fs','fm','fma','fms','fnms')
# Reject helper drift: each of these was inspected for scope mutations or
# arbitrary host callbacks. No channel access, double helper or guest call.
AUDITED_HELPERS=set('a ah ai and andbi andi ceqbi ceqi cflts clgtbi cuflt fcgt fi fm fma fnms frest fsmbi gbh il ila ilhu iohl ls_read128 ls_write128 orc ori rotmai rotqby rotqbyi rotqmbyi selb sfi shli shlqbyi shufb xor xsbh'.split())

def digest(data):
    return hashlib.sha256(data).hexdigest()

def prototype(source:Path, manifest:Path, output:Path, regenerate:bool=False):
    if output.exists():
        if not regenerate:
            raise FileExistsError('Existing prototype/evidence is preserved')
        if any(output.iterdir()):
            # CMake may regenerate its own verified derivative, never a capture,
            # original lift, or a manually modified output. Default stays strict.
            old=json.loads((output/'generation-report.json').read_text(encoding='utf-8-sig'))
            if not old.get('rz_leaf_prototype') or old.get('original_files_modified') is not False:
                raise ValueError('Only a verified RZ generated directory may be regenerated')
            if digest((output/'spu_recomp.c').read_bytes())!=old['generated_sha256']:
                raise ValueError('Existing generated source was modified; preserve it')
            if digest((output/'geometry-leaf-rz-known-active.h').read_bytes())!=old['rz_leaf_prototype']['known_active_header_sha256']:
                raise ValueError('Existing known-active helper was modified; preserve it')
    loader=importlib.util.spec_from_file_location('geometry_generator',Path(__file__).with_name('generate-geometry-leaf.py'))
    generator=importlib.util.module_from_spec(loader);loader.loader.exec_module(generator)
    report=generator.generate(source,manifest,output)
    target=output/'spu_recomp.c'
    text=target.read_text(encoding='utf-8')
    signature='void dsign_geometry_leaf_reference(spu_context* ctx) {'
    begin=text.index(signature);end=text.index('\nvoid ',begin+len(signature))
    original=text[begin:end]
    helpers=set(re.findall(r'\bspu_([a-zA-Z0-9_]+)\s*\(',original))
    if helpers!=AUDITED_HELPERS or 'SPU_RET(ctx);' not in original:
        raise ValueError('Closed leaf helper set changed; re-audit required')
    clone=original.replace(signature,'static void dsign_geometry_leaf_rz_active(spu_context* ctx) {',1)
    counts={}
    for op in OPS:
        clone,counts[op]=re.subn(r'\bspu_'+op+r'\s*\(', 'dsign_leaf_rz_'+op+'(',clone)
    if counts!={'fa':0,'fs':0,'fm':10,'fma':28,'fms':0,'fnms':1}:
        raise ValueError('Verified float instruction set changed')
    block='''
#ifdef DSIGN_GEOMETRY_RZ_HOIST
#include "geometry-leaf-rz-known-active.h"
'''+clone+'''
#endif
#ifdef DSIGN_GEOMETRY_RZ_HOIST_TEST
SPU_THREAD_LOCAL unsigned dsign_rz_leaf_guard_calls;
SPU_THREAD_LOCAL unsigned dsign_rz_leaf_fast_calls;
SPU_THREAD_LOCAL unsigned dsign_rz_leaf_fallback_calls;
#define DSIGN_RZ_LEAF_COUNT(name) (++dsign_rz_leaf_##name##_calls)
#else
#define DSIGN_RZ_LEAF_COUNT(name) ((void)0)
#endif
void dsign_geometry_leaf_rz_dispatch(spu_context* ctx) {
    DSIGN_RZ_LEAF_COUNT(guard);
#ifdef DSIGN_GEOMETRY_RZ_HOIST
    if (spu_x86_float_rz_active() && !g_spu_ls_rdiag && !g_spu_ls_wdiag) {
        DSIGN_RZ_LEAF_COUNT(fast);
        dsign_geometry_leaf_rz_active(ctx); return;
    }
#endif
    DSIGN_RZ_LEAF_COUNT(fallback);
    dsign_geometry_leaf_reference(ctx);
}
#undef DSIGN_RZ_LEAF_COUNT
#ifdef DSIGN_GEOMETRY_RZ_HOIST
#define DSIGN_RZ_LEAF_INVOKE dsign_geometry_leaf_rz_dispatch
#else
#define DSIGN_RZ_LEAF_INVOKE dsign_geometry_leaf_reference
#endif
'''
    # Only two calls in the existing public 8318 wrapper are redirected.
    spec=report['manifest']; public='void '+spec['function']+'(spu_context* ctx) {'
    at=text.index(public);stop=text.index('\nvoid ',at+len(public))
    wrapper=text[at:stop]
    if wrapper.count('dsign_geometry_leaf_reference(ctx);')!=2:
        raise ValueError('Public wrapper shape changed')
    wrapper=wrapper.replace('dsign_geometry_leaf_reference(ctx);','DSIGN_RZ_LEAF_INVOKE(ctx);')
    text=text[:at]+wrapper+'\n#undef DSIGN_RZ_LEAF_INVOKE\n'+text[stop:]
    text=text[:end]+block+text[end:]
    target.write_text(text,encoding='utf-8')
    helper=Path(__file__).with_name('fixtures')/'geometry-leaf-rz-known-active.h'
    (output/helper.name).write_bytes(helper.read_bytes())
    report.update(parent_generated_sha256=report['generated_sha256'],
        generated_sha256=digest(target.read_bytes()),
        rz_leaf_prototype={'compile_switch':'DSIGN_GEOMETRY_RZ_HOIST','default':False,
          'entry':'0x8318','float_replacements':counts,'entry_guard':'existing TLS RZ active and no LS diagnostics',
          'fallback':'original unchanged reference body','helpers_audited':sorted(helpers),
          'known_active_header_sha256':digest(helper.read_bytes()),
          'scope':'Existing closed leaf only; no new lifted entry, image or kernel'})
    (output/'generation-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'prototype_sha256':report['generated_sha256'],'default_enabled':False,'float_replacements':counts}))
    return report

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=ROOT/'port/ds-ignition/spu/lifted/spujob_21C3442AD039099A_56320/spu_recomp.c')
    parser.add_argument('--manifest',type=Path,default=ROOT/'port/ds-ignition/geometry-leaf-registers.json')
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--regenerate',action='store_true',help='Allow CMake to regenerate only its verified derivative')
    args=parser.parse_args();prototype(args.source,args.manifest,args.out,args.regenerate)
