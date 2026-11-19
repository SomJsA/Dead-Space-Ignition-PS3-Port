"""Bind the observed caller to original PPC and the renderer's millisecond delta."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import re
import struct
import capstone

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--analysis', type=Path, required=True)
    parser.add_argument('--cohort', type=Path, required=True)
    parser.add_argument('--pdb-files', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    analysis = load(args.analysis/'report.json')
    request = load(args.cohort/'request.json')
    frozen = Path(request['frozen_provenance']['frozen_directory'])
    manifest = load(frozen/'manifest.json')
    check(analysis['executable_sha256'] == manifest['executable_sha256'] == sha(frozen/'DSIgnitionProbe.exe'), 'Observed executable differs')
    check(sha(frozen/'DSIgnitionProbe.pdb') == manifest['pdb_sha256'], 'Frozen PDB differs')
    check(analysis['zero_caller_observations'] == 0 and len(analysis['caller_sites']) == 1 and
          analysis['caller_sites'][0]['lr'] == '0x40d0c' and
          analysis['caller_sites'][0]['observations'] == analysis['getter_observations'], 'Actual measured caller differs')
    checksums = {}
    for line in args.pdb_files.read_text(encoding='utf-8', errors='replace').splitlines():
        match = re.fullmatch(r'- \(MD5: ([0-9A-F]{32})\) (.+)', line)
        if match:
            checksums[match[2].replace('\\', '/').lower()] = match[1].lower()
    prior = load(ROOT/'artifacts/title-flip-gates-20261113-01/report.json')
    sources = {}
    excerpt = None
    for relative, identity in prior['sources'].items():
        path = ROOT/relative
        if not relative.replace('\\', '/').startswith('port/ds-ignition/recompiled/ppu_recomp'):
            continue
        raw = path.read_bytes()
        check(sha(path) == identity['sha256'] and
              hashlib.md5(raw).hexdigest() == checksums[str(path).replace('\\', '/').lower()], 'Current native PDB/source mismatch')
        sources[relative] = identity
        if path.name == 'ppu_recomp_000.cpp':
            for name in ('00040CDC', '00013880'):
                begin = raw.index(('void func_'+name+'(ppu_context* ctx) {').encode())
                end = raw.index(b'\nvoid func_', begin+1)
                body = raw[begin:end]
                (args.out/('func_'+name+'.cpp')).write_bytes(body)
                if name == '00040CDC':
                    excerpt = body.decode('utf-8', errors='replace')
    check(len(sources) == 8 and excerpt is not None, 'Expected seven PPU chunks and header')
    for token in ('ctx->lr = 0x00040D0C; ps3_indirect_call(ctx)',
                  'vm_read32(ctx->gpr[9] + 0x14)', 'vm_read32(ctx->gpr[31] + 0xC)',
                  'vm_write32(ctx->gpr[31] + 0x8, ctx->gpr[0])',
                  'vm_write32(ctx->gpr[31] + 0xC, ctx->gpr[3])'):
        check(token in excerpt, 'Observed caller source shape differs')
    eboot = ROOT/'game/work/NPUB30269/EBOOT.ELF'
    data = eboot.read_bytes()
    check(data[:6] == b'\x7fELF\x02\x02', 'Expected ELF64 big endian')
    phoff = struct.unpack_from('>Q', data, 32)[0]
    phsize, count = struct.unpack_from('>HH', data, 54)
    check(phsize == 56, 'Program header format differs')
    segments = [struct.unpack_from('>IIQQQQQQ', data, phoff+i*phsize) for i in range(count)]
    start, end = 0x40cdc, 0x40d50
    segment = [s for s in segments if s[0] == 1 and s[1]&1 and s[3] <= start and end <= s[3]+s[5]]
    check(len(segment) == 1, 'Original function lacks one executable segment')
    segment = segment[0]
    offset = segment[2]+start-segment[3]
    ppc_raw = data[offset:offset+end-start]
    (args.out/'func_00040CDC.ppc64be.bin').write_bytes(ppc_raw)
    decoder = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_64|capstone.CS_MODE_BIG_ENDIAN)
    instructions = list(decoder.disasm(ppc_raw, start))
    check(len(instructions) == 29 and all(i.size == 4 for i in instructions), 'Incomplete PPC decode')
    decoded = {i.address: (i.mnemonic, i.op_str) for i in instructions}
    expected = {0x40cf4: ('lwz', 'r11, 0x14(r9)'), 0x40d08: ('bctrl', ''),
                0x40d10: ('lwz', 'r0, 0xc(r31)'), 0x40d14: ('cmpwi', 'cr7, r0, 0'),
                0x40d18: ('cmplw', 'cr6, r3, r0'), 0x40d1c: ('beq', 'cr7, 0x40d28'),
                0x40d20: ('subf', 'r0, r0, r3'), 0x40d24: ('bgt', 'cr6, 0x40d2c'),
                0x40d28: ('li', 'r0, 0'), 0x40d2c: ('stw', 'r0, 8(r31)'),
                0x40d34: ('stw', 'r3, 0xc(r31)'), 0x40d3c: ('li', 'r3, 1')}
    for address, pair in expected.items():
        check(decoded.get(address) == pair, 'Original delta instruction differs: '+hex(address))
    (args.out/'func_00040CDC.disassembly.txt').write_text(''.join(
        f'{i.address:08X}: {i.bytes.hex()}  {i.mnemonic} {i.op_str}\n' for i in instructions), encoding='utf-8')
    # The arithmetic check covers the unsigned comparison and the initial,
    # equal, backward and wrap cases. It is not a full-context replacement oracle.
    boundary = [0, 1, 2, 7, 8, 16, 17, 0x7ffffffe, 0x7fffffff,
                0x80000000, 0x80000001, 0xfffffffe, 0xffffffff]
    pairs = [(a, b) for a in boundary for b in boundary]
    rng = random.Random(0x40cdc)
    pairs += [(rng.getrandbits(32), rng.getrandbits(32)) for _ in range(65536)]
    records = hashlib.sha256()
    for previous, current in pairs:
        cr7eq = previous == 0
        cr6gt = current > previous
        ppc_delta = 0 if cr7eq else (current-previous)&0xffffffffffffffff
        if not cr7eq and not cr6gt:
            ppc_delta = 0
        ppc_stored = ppc_delta & 0xffffffff
        model = current-previous if previous != 0 and current > previous else 0
        check(ppc_stored == model, 'Delta arithmetic model differs')
        records.update(struct.pack('>III', previous, current, model))
    phases = []
    for phase in ('before', 'after'):
        folder = args.cohort/'title-clock-observations'/phase
        report = load(folder/'report.json')
        for index, obj in enumerate(report['objects']):
            table = (folder/f'object-{index}-vtable.bin').read_bytes()
            original_table = (ROOT/'artifacts/title-clock-interface-20261113-02/renderer-vtable.bin').read_bytes()
            check(table == original_table, 'Runtime renderer vtable differs from original')
            raw = (folder/f'object-{index}.bin').read_bytes()
            phases.append(dict(phase=phase, object=hex(obj['pointer']),
                               delta_ms=struct.unpack_from('>I', raw, 8)[0],
                               previous_ms=struct.unpack_from('>I', raw, 12)[0],
                               object_sha256=sha(folder/f'object-{index}.bin')))
    result = dict(state='actual_caller_and_millisecond_delta_path_verified',
                  executable_sha256=sha(frozen/'DSIgnitionProbe.exe'), pdb_sha256=sha(frozen/'DSIgnitionProbe.pdb'),
                  pdb_dump_sha256=sha(args.pdb_files), sources=sources,
                  live_analysis_sha256=sha(args.analysis/'report.json'), trace_sha256=analysis['trace_sha256'],
                  original_eboot_sha256=sha(eboot), original_bytes_sha256=hashlib.sha256(ppc_raw).hexdigest(),
                  decoded_instructions=len(instructions), original_assertions=len(expected),
                  measured_caller_lr='0x40d0c', measured_observations=analysis['getter_observations'],
                  recurrence='object[+8] = (previous != 0 && uint32(now_ms) > previous) ? uint32(now_ms)-previous : 0; object[+C] = uint32(now_ms)',
                  arithmetic_cases=len(pairs), arithmetic_record_sha256=records.hexdigest(), phase_fields=phases,
                  static_parent='renderer vtable +8 -> 0x13880 -> 0x40CDC; upstream callers not established by this trace',
                  performance_validated=False, unique_game_frames_proven=False, goal_complete=False,
                  limitations=['Only the observed renderer delta path is audited; not all physics, input or animation consumers.',
                               'The arithmetic check is not a full-context native replacement oracle.',
                               'Positive elapsed time and successful Present are not unique simulation update IDs.',
                               'No game clock, flip scheduling or wait semantics were changed.'])
    (args.out/'report.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(dict(original_instructions=len(instructions), original_assertions=len(expected),
                          arithmetic_cases=len(pairs), measured_observations=result['measured_observations'], phase_fields=phases)))


if __name__ == '__main__':
    main()
