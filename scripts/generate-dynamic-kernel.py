"""Lift one hash-locked live SPU body with explicit boundary controls."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def extract_function(source: str, name: str) -> str:
    """Extract one generated C function, preserving its body verbatim."""
    marker = f'void {name}(spu_context* ctx) '
    start = source.find(marker)
    if start < 0:
        raise ValueError(f'Generated function is missing: {name}')
    brace = source.find('{', start)
    if brace < 0:
        raise ValueError(f'Generated function has no body: {name}')
    depth = 0
    for at in range(brace, len(source)):
        if source[at] == '{':
            depth += 1
        elif source[at] == '}':
            depth -= 1
            if depth == 0:
                return source[start:at + 1]
    raise ValueError(f'Generated function is unterminated: {name}')


def generate(snapshot: Path, manifest: Path, sdk_tools: Path, out: Path) -> dict:
    spec = json.loads(manifest.read_text(encoding='utf-8'))
    raw = snapshot.read_bytes()
    entry, end = int(spec['entry'], 0), int(spec['end'], 0)
    code_start = int(spec.get('code_start', spec['entry']), 0)
    secondary = int(spec['secondary_entry'], 0) if spec.get('secondary_entry') else None
    native_extra_entries = {int(pc, 0) for pc in spec.get('native_extra_entries', [])}
    native_stub_entries = {int(pc, 0) for pc in spec.get('native_stub_entries', [])}
    native_fast_copy_entries = {int(pc, 0) for pc in spec.get('native_fast_copy_entries', [])}
    if len(raw) != 262144 or sha(raw) != spec['snapshot_sha256']:
        raise ValueError('Snapshot differs from the verified native LS')
    code = raw[code_start:end]
    if (code_start & 3 or entry & 3 or end & 3 or not 0 <= code_start <= entry < end <= len(raw) or
            (secondary is not None and (secondary & 3 or not code_start <= secondary < end)) or
            any(pc & 3 or not code_start <= pc < end for pc in native_extra_entries) or
            any(pc & 3 or not code_start <= pc < end for pc in native_stub_entries) or
            sha(code) != spec['code_sha256']):
        raise ValueError('Dynamic kernel code differs from the manifest')
    interpreted_targets = {int(pc, 0) for pc in spec.get('interpreted_call_targets', [])}
    if (native_extra_entries | native_stub_entries) & interpreted_targets:
        raise ValueError('A target cannot be both native and interpreted')
    if native_extra_entries & native_stub_entries:
        raise ValueError('A target cannot be both a native entry and native stub')
    if not native_fast_copy_entries <= native_extra_entries:
        raise ValueError('Fast-copy entries must also be native extra entries')
    target = out / 'spu_recomp.c'
    if target.exists() and 'DSIGN_GUARDED_DYNAMIC_KERNEL' not in target.read_text(encoding='utf-8'):
        raise FileExistsError('Existing generated source is preserved')
    out.mkdir(parents=True, exist_ok=True)
    payload = out / 'kernel.bin'
    payload.write_bytes(code)
    command = [sys.executable, str(sdk_tools / 'spu_lifter.py'), str(payload),
               '--base', hex(code_start), '--symbol-prefix', spec['symbol_prefix'],
               '--output', str(out), '--report', str(out / 'lifter-report.json')]
    extra = []
    if code_start != entry:
        extra.append(entry)
    if secondary is not None and secondary != entry and secondary not in extra:
        extra.append(secondary)
    for pc in sorted(native_extra_entries):
        if pc != entry and pc != secondary and pc not in extra:
            extra.append(pc)
    if extra:
        command += ['--extra-funcs', ','.join(hex(pc) for pc in extra)]
    result = subprocess.run(command, capture_output=True, text=True)
    (out / 'generation.log').write_text(result.stdout + result.stderr, encoding='utf-8')
    if result.returncode:
        raise RuntimeError('Kernel lift failed; inspect generation.log')
    report = json.loads((out / 'lifter-report.json').read_text(encoding='utf-8'))
    if report['unsupported']:
        raise ValueError('Kernel lift contains unsupported instructions')
    # PIC brsl r126,next only reads the current PC; the other callee is outside
    # this module and must stay on the live interpreter path.
    external = {pc for pc in report['call_targets'] if not code_start <= pc < end}
    if external != {int(pc, 0) for pc in spec['external_call_targets']}:
        raise ValueError('Unexpected external call boundary')
    if any(pc & 3 or not 0 <= pc < len(raw) for pc in interpreted_targets):
        raise ValueError('Invalid interpreted call target')
    generated = target.read_text(encoding='utf-8').replace(
        '#include "../../runtime/spu/spu_helpers.h"', '#include "spu_helpers.h"')
    generated = generated.replace('#include "spu_helpers.h"',
                                  '#include "spu_helpers.h"\n#include "spu_interp.h"')
    # The generic indirect stub assumes a registered image owns this address.
    # This live overlay has no registered high-address functions. Interpret
    # from its actual bytes with the enclosing call's explicit return point;
    # ordinary drain handling still owns any early transfer to lifted code.
    # Some call targets are inside the guarded byte range but deliberately
    # remain interpreter-owned: channel/DMA boundaries and split-composition
    # candidates need the explicit return boundary without registering the
    # target as a native function.  The lifter emits the same one-line
    # trampoline stub for these targets, so reuse the proven external rewrite.
    for pc in sorted(external | interpreted_targets):
        old = (f'    ctx->pc = 0x{pc:X}u; '
               'g_spu_trampoline_fn = spu_indirect_branch; return;')
        new = (f'    const uint32_t ret = ctx->gpr[0]._u32[0] & SPU_LS_MASK;\n'
               f'    const uint32_t next = spu_interp_run_until(ctx, 0x{pc:X}u, ret);\n'
               '    if (next != ret) g_spu_trampoline_fn = spu_indirect_branch;\n'
               '    return;')
        if generated.count(old) != 1:
            raise ValueError(f'External interpreter stub changed at {pc:X}')
        generated = generated.replace(old, new)
    # Keep the containing function's original range intact for a fall-through
    # target, but replace the separately emitted interpreted stub with the
    # exact native body.  This is different from --extra-funcs: splitting a
    # large function at a tail target changes its host control-flow contract.
    for pc in sorted(native_stub_entries):
        if pc not in report['call_targets']:
            raise ValueError(f'Native stub target is not a generated call target: {pc:X}')
        with tempfile.TemporaryDirectory(prefix='dsign-native-stub-') as td:
            stub_out = Path(td)
            stub_report = stub_out / 'lifter-report.json'
            stub_command = [sys.executable, str(sdk_tools / 'spu_lifter.py'), str(payload),
                            '--base', hex(code_start), '--symbol-prefix', spec['symbol_prefix'],
                            '--output', str(stub_out), '--report', str(stub_report)]
            stub_extra = list(extra)
            if pc not in stub_extra:
                stub_extra.append(pc)
            if stub_extra:
                stub_command += ['--extra-funcs', ','.join(hex(x) for x in stub_extra)]
            stub_result = subprocess.run(stub_command, capture_output=True, text=True)
            if stub_result.returncode:
                raise RuntimeError(f'Native stub lift failed at {pc:X}')
            stub_source = (stub_out / 'spu_recomp.c').read_text(encoding='utf-8')
        name = f'{spec["symbol_prefix"]}spu_func_{pc:08X}'
        native_body = extract_function(stub_source, name)
        old_body = extract_function(generated, name)
        if generated.count(old_body) != 1:
            raise ValueError(f'Native stub replacement is ambiguous at {pc:X}')
        generated = generated.replace(old_body, native_body)
    # A verified byte-copy leaf may have a very hot aligned bulk case. Keep
    # the generated SPU body as the fallback for wrapped, overlapping or
    # unaligned ranges, but short-circuit the common non-overlapping in-range
    # copy with one host memmove. The dynamic-kernel hook already proves the
    # exact immutable LS byte range and disabled LS diagnostics before calling
    # this function.
    for pc in sorted(native_fast_copy_entries):
        name = f'{spec["symbol_prefix"]}spu_func_{pc:08X}'
        marker = f'void {name}(spu_context* ctx) {{\n'
        if generated.count(marker) != 1:
            raise ValueError(f'Fast-copy entry is not a unique generated function: {pc:X}')
        injection = (
            '        {\n'
            '            const uint32_t dsign_fast_n = ctx->gpr[5]._u32[0];\n'
            '            const uint32_t dsign_fast_src = ctx->gpr[4]._u32[0] & SPU_LS_MASK;\n'
            '            const uint32_t dsign_fast_dst = ctx->gpr[3]._u32[0] & SPU_LS_MASK;\n'
            '            ctx->gpr[13] = spu_ori(ctx->gpr[5], 0);\n'
            '            ctx->gpr[15] = spu_ori(ctx->gpr[3], 0);\n'
            '            ctx->gpr[14] = spu_shlqbyi(ctx->gpr[4], 0);\n'
            '            const int dsign_fast_in_range =\n'
            '                dsign_fast_n <= SPU_LS_SIZE &&\n'
            '                dsign_fast_src + dsign_fast_n <= SPU_LS_SIZE &&\n'
            '                dsign_fast_dst + dsign_fast_n <= SPU_LS_SIZE;\n'
            '            const int dsign_fast_nonoverlap =\n'
            '                dsign_fast_dst + dsign_fast_n <= dsign_fast_src ||\n'
            '                dsign_fast_src + dsign_fast_n <= dsign_fast_dst;\n'
            '            if (dsign_fast_n == 0 ||\n'
            '                (((dsign_fast_src | dsign_fast_dst | dsign_fast_n) & 15u) == 0 &&\n'
            '                 dsign_fast_in_range && dsign_fast_nonoverlap)) {\n'
            '                if (dsign_fast_n) {\n'
            '                    const u128 dsign_fast_src_reg = ctx->gpr[14];\n'
            '                    const u128 dsign_fast_dst_reg = ctx->gpr[15];\n'
            '                    ctx->gpr[2] = spu_ls_read128(ctx,\n'
            '                        dsign_fast_src + dsign_fast_n - 16u);\n'
            '                    ctx->gpr[4] = spu_ai(dsign_fast_src_reg,\n'
            '                                        (int32_t)dsign_fast_n);\n'
            '                    ctx->gpr[6] = spu_andi(dsign_fast_src_reg, 15);\n'
            '                    ctx->gpr[7] = spu_ai(dsign_fast_dst_reg,\n'
            '                                        (int32_t)dsign_fast_n);\n'
            '                    ctx->gpr[8] = spu_andi(dsign_fast_dst_reg, 15);\n'
            '                    ctx->gpr[13] = spu_zero();\n'
            '                    memmove(ctx->ls + dsign_fast_dst, ctx->ls + dsign_fast_src,\n'
            '                            dsign_fast_n);\n'
            '                }\n'
            '                ctx->gpr[3] = spu_ori(ctx->gpr[15], 0);\n'
            '                SPU_RET(ctx);\n'
            '            }\n'
            '        }\n'
        )
        generated = generated.replace(marker, marker + injection, 1)
    generated = '/* DSIGN_GUARDED_DYNAMIC_KERNEL: never register this table globally. */\n' + generated
    target.write_text(generated, encoding='utf-8', newline='\n')
    lines = ['/* Exact live-code guard; generated from the manifest snapshot. */',
             '#ifndef DSIGN_DYNAMIC_KERNEL_BYTES_H', '#define DSIGN_DYNAMIC_KERNEL_BYTES_H',
             '#include <stdint.h>', f'#define DSIGN_KERNEL_ENTRY 0x{entry:X}u',
             f'#define DSIGN_KERNEL_ENTRY_FN dsign_dynamic_kernel_spu_func_{entry:08X}',
             ]
    if secondary is not None:
        lines += [f'#define DSIGN_KERNEL_SECONDARY_ENTRY 0x{secondary:X}u',
                  f'#define DSIGN_KERNEL_SECONDARY_ENTRY_FN dsign_dynamic_kernel_spu_func_{secondary:08X}']
    lines += [
             f'#define DSIGN_KERNEL_CODE_START 0x{code_start:X}u',
             f'#define DSIGN_KERNEL_END 0x{end:X}u',
             f'#define DSIGN_KERNEL_IMAGE {spec["image"]}',
             'static const uint8_t dsign_kernel_expected_code[] = {']
    for at in range(0, len(code), 16):
        lines.append('    ' + ','.join(f'0x{v:02X}' for v in code[at:at + 16]) + ',')
    lines += ['};', '#endif', '']
    (out / 'dynamic_kernel_bytes.h').write_text('\n'.join(lines), encoding='ascii')
    summary = dict(spec, generated_sha256=sha(target.read_bytes()),
                   byte_guard_sha256=sha((out / 'dynamic_kernel_bytes.h').read_bytes()),
                   code_bytes=len(code), no_global_registration=True,
                   external_calls='live interpreter with explicit return boundary',
                   native_extra_entries=[f'0x{pc:X}' for pc in sorted(native_extra_entries)],
                   native_stub_entries=[f'0x{pc:X}' for pc in sorted(native_stub_entries)],
                   native_fast_copy_entries=[f'0x{pc:X}' for pc in sorted(native_fast_copy_entries)],
                   interpreted_call_targets=[f'0x{pc:X}' for pc in sorted(interpreted_targets)],
                   command=command)
    (out / 'generation-report.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    return summary


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--snapshot', type=Path, required=True)
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--sdk-tools', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    result = generate(a.snapshot, a.manifest, a.sdk_tools, a.out)
    print(json.dumps({k: result[k] for k in ['entry', 'end', 'code_bytes', 'generated_sha256']}))
