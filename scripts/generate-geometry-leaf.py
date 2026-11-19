"""Generate an opt-in local-register copy of one verified native geometry leaf.

The original generated files remain untouched. Every architectural exit stores
all modified registers before returning or transferring to an interrupt entry.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def cache_caller(original: str, signature: str, name: str) -> tuple[str, dict]:
    """Cache SIMD values, publishing at every call/exit and reloading on return."""
    body = original[len(signature):].rstrip()
    if not body.endswith('}'):
        raise ValueError('Malformed caller boundary')
    body = body[:-1]
    used = sorted(set(map(int, re.findall(r'ctx->gpr\[(\d+)\]', body))) - {0, 1})
    written = sorted(set(map(int, re.findall(r'ctx->gpr\[(\d+)\]\s*=(?!=)', body))) - {0, 1})
    if 'ctx->gpr' in re.sub(r'ctx->gpr\[\d+\]', 'REGISTER', body):
        raise ValueError('Dynamic caller register access is unsupported')
    calls = []
    lines = body.splitlines()
    for i, line in enumerate(lines):
        if 'spu_drain_call(ctx,' not in line:
            continue
        if line.count('spu_drain_call(ctx,') != 1 or not line.rstrip().endswith('}'):
            raise ValueError('Caller boundary shape changed')
        calls.append(line)
        lines[i] = f'DSIGN_CALL_BOUNDARY_{len(calls)-1}'
    body = '\n'.join(lines)
    if len(calls) != 5 or body.count('return;') != 16 or body.count('SPU_RET(ctx);') != 1:
        raise ValueError('Verified 8770 call/exit set changed')
    def assign(match: re.Match) -> str:
        n = int(match[1])
        return f'v_{n} = spu__xl({match[2]});' if n in used else match[0]
    local = re.sub(r'ctx->gpr\[(\d+)\]\s*=\s*([^;\n]+);', assign, body)
    local = re.sub(r'ctx->gpr\[(\d+)\]',
                   lambda m: f'spu__xs(v_{m[1]})' if int(m[1]) in used else m[0], local)
    initialize = '\n'.join(f'    __m128i v_{n} = spu__xl(ctx->gpr[{n}]);' for n in used)
    publish = '\n'.join(f'    ctx->gpr[{n}] = spu__xs(v_{n});' for n in written)+'\n'
    reload = '\n'.join(f'    v_{n} = spu__xl(ctx->gpr[{n}]);' for n in used)+'\n'
    local = local.replace('return;', publish+'    return;')
    local = local.replace('SPU_RET(ctx);', publish+'    SPU_RET(ctx);')
    for i, call in enumerate(calls):
        local = local.replace(f'DSIGN_CALL_BOUNDARY_{i}', publish+call+'\n'+reload)
    generated = f'void {name}(spu_context* ctx) {{\n'+initialize+'\n'+local+'\n'+publish+'}\n'
    return generated, {'cached': used, 'published': written, 'call_boundaries': len(calls),
                       'all_exits_published': 17, 'stack_and_link_architectural': True}

def generate(source: Path, manifest: Path, output: Path) -> dict:
    spec = json.loads(manifest.read_text(encoding='utf-8'))
    header = source.with_suffix('.h')
    if sha(source.read_bytes()) != spec['source_sha256'] or sha(header.read_bytes()) != spec['header_sha256']:
        raise ValueError('Geometry source/header differs from the verified native lift')
    text = source.read_text(encoding='utf-8')
    name = spec['function']
    declaration = 'void '+name+'(spu_context* ctx) {'
    begin = text.index(declaration)
    end = text.index('\nvoid ', begin + len(declaration))
    original = text[begin:end]
    if sha(original.encode()) != spec['function_sha256']:
        raise ValueError('Geometry leaf body changed')
    body = original[len(declaration):].rstrip()
    if not body.endswith('}'):
        raise ValueError('Malformed function boundary')
    body = body[:-1]
    used = sorted(set(map(int, re.findall(r'ctx->gpr\[(\d+)\]', body))))
    written = sorted(set(map(int, re.findall(r'ctx->gpr\[(\d+)\]\s*=(?!=)', body))))
    if len(used) != spec['used_registers'] or len(written) != spec['written_registers'] or {0, 1} & set(written):
        raise ValueError('Unexpected register set; return/stack registers must remain architectural')
    if body.count('return;') != spec['explicit_returns'] or body.count('SPU_RET(ctx);') != spec['spu_returns']:
        raise ValueError('Unexpected exits')
    if re.search(r'spu_func_[0-9A-Fa-f]+\(ctx\)|SPU_(?:TAILCALL|IB_DISPATCH|RET_REG)|spu_(?:wrch|rdch|rchcnt|drain_)', body):
        raise ValueError('Leaf gained an external call or channel operation')
    if 'ctx->gpr' in re.sub(r'ctx->gpr\[(\d+)\]', 'REGISTER', body):
        raise ValueError('Unexpected dynamic register access')
    cached = spec.get('cache_registers', used)
    if len(set(cached)) != len(cached) or not set(cached) <= set(used):
        raise ValueError('Invalid cache register subset')
    kind = spec.get('local_type', 'u128')
    if kind == 'x86_vector':
        def assign(m: re.Match) -> str:
            return 'v_'+m[1]+' = spu__xl('+m[2]+');' if int(m[1]) in cached else m[0]
        local = re.sub(r'ctx->gpr\[(\d+)\]\s*=\s*([^;\n]+);', assign, body)
        local = re.sub(r'ctx->gpr\[(\d+)\]', lambda m: 'spu__xs(v_'+m[1]+')' if int(m[1]) in cached else m[0], local)
        initialize = '\n'.join(f'    __m128i v_{n} = spu__xl(ctx->gpr[{n}]);' for n in cached)
        publish = '\n'.join(f'    ctx->gpr[{n}] = spu__xs(v_{n});' for n in written if n in cached)+'\n'
    elif kind == 'u128':
        local = re.sub(r'ctx->gpr\[(\d+)\]', lambda m: 'r_'+m[1] if int(m[1]) in cached else m[0], body)
        initialize = '\n'.join(f'    u128 r_{n} = ctx->gpr[{n}];' for n in cached)
        publish = '\n'.join(f'    ctx->gpr[{n}] = r_{n};' for n in written if n in cached)+'\n'
    else:
        raise ValueError('Unknown register representation')
    local = local.replace('return;', publish+'    return;')
    local = local.replace('SPU_RET(ctx);', publish+'    SPU_RET(ctx);')
    reference = original.replace(declaration, 'void dsign_geometry_leaf_reference(spu_context* ctx) {', 1)
    optimized = 'void dsign_geometry_leaf_local(spu_context* ctx) {\n'+initialize+'\n'+local+publish+'}\n'
    wrapper = (declaration+'\n    const int snapshot = dsign_geometry_leaf_capture(ctx, '+spec['entry']+');\n'
               '    if (snapshot) {\n'
               '        if (dsign_geometry_leaf_enabled()) dsign_geometry_leaf_local(ctx);\n'
               '        else dsign_geometry_leaf_reference(ctx);\n'
               '        dsign_geometry_leaf_capture_finish(ctx, '+spec['entry']+'); return;\n    }\n'
               '    if (dsign_geometry_leaf_enabled()) dsign_geometry_leaf_local(ctx);\n'
               '    else dsign_geometry_leaf_reference(ctx);\n}\n')
    generated = text[:begin]+reference+'\n'+optimized+'\n'+wrapper+text[end:]
    cached_callers = []
    for capture in spec.get('capture_functions', []):
        signature = 'void '+capture['function']+'(spu_context* ctx) {'
        at = text.index(signature); stop = text.index('\nvoid ', at+len(signature))
        body_capture = text[at:stop]
        if sha(body_capture.encode()) != capture['function_sha256']:
            raise ValueError('Capture-only function differs from the verified original')
        captured_name = 'dsign_geometry_capture_'+format(int(capture['entry'],0),'08X')+'_reference'
        captured_body = body_capture.replace(signature, 'void '+captured_name+'(spu_context* ctx) {', 1)
        cached_body = ''
        invocation = captured_name+'(ctx);'
        if capture.get('cache_vector_registers'):
            cached_name = captured_name.replace('_reference', '_cached')
            cached_body, info = cache_caller(body_capture, signature, cached_name)
            cached_callers.append(dict(entry=capture['entry'], **info))
            invocation = ('const int use_cached = dsign_geometry_caller_enabled();\n'
                          '    static SPU_THREAD_LOCAL int reported = -1;\n'
                          '    if (reported != use_cached) { reported = use_cached;\n'
                          '        fprintf(stderr, "[ignition] geometry caller cache=%d pc='+capture['entry']+'\\n", use_cached); }\n'
                          '    if (use_cached) '+cached_name+'(ctx);\n'
                          '    else '+captured_name+'(ctx);')
        instrumented = (signature+'\n    const int snapshot = dsign_geometry_leaf_capture(ctx, '+capture['entry']+');\n'
                        '    (void)dsign_geometry_leaf_enabled(); /* poll shared SIMD mode even on paths without 8318 */\n'
                        '    '+invocation+'\n'
                        '    if (snapshot) dsign_geometry_leaf_capture_finish(ctx, '+capture['entry']+');\n}\n')
        if generated.count(body_capture) != 1:
            raise ValueError('Capture-only function boundary is not unique')
        generated = generated.replace(body_capture,captured_body+'\n'+cached_body+'\n'+instrumented,1)
    generated = generated.replace('#include "../../runtime/spu/spu_helpers.h"', '#include "spu_helpers.h"\n#include "geometry_leaf_capture.h"', 1)
    generated = '/* PROJECT GEOMETRY LEAF EXPERIMENT; generated copy, original unchanged. */\n'+generated
    if kind == 'x86_vector':
        generated = generated.replace('#include "geometry_leaf_capture.h"', '#include "geometry_leaf_capture.h"\n#if !SPU_X86\n#error "Geometry vector locals require x86 SIMD SPU helpers"\n#endif', 1)
    target = output/'spu_recomp.c'
    if target.exists() and 'PROJECT GEOMETRY LEAF EXPERIMENT' not in target.read_text(encoding='utf-8'):
        raise FileExistsError('Refusing to replace a different module')
    output.mkdir(parents=True, exist_ok=True)
    target.write_text(generated, encoding='utf-8')
    target_header = header.read_text(encoding='utf-8').replace('"../../runtime/spu/spu_context.h"', '"spu_context.h"')
    (output/'spu_recomp.h').write_text(target_header, encoding='utf-8')
    report = {'manifest':spec, 'generated_sha256':sha(target.read_bytes()), 'used_registers':used,'cached_registers':cached,
              'written_registers':written, 'default':'original reference path', 'original_files_modified':False,
              'leaf_external_calls_or_channels':False, 'architectural_exits_published':spec['explicit_returns']+spec['spu_returns'],
              'cached_callers': cached_callers}
    (output/'generation-report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({k:report[k] for k in ('generated_sha256','original_files_modified','architectural_exits_published')}))
    return report

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    generate(args.source, args.manifest, args.out)
