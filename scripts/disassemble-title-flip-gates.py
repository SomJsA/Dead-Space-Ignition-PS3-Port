"""Independently check the original PPC64 polling instructions with Capstone."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import capstone

ROOT = Path(__file__).resolve().parents[1]


def check(ok, why):
    if not ok:
        raise ValueError(why)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    eboot = ROOT/'game/work/NPUB30269/EBOOT.ELF'
    data = eboot.read_bytes()
    check(data[:6] == b'\x7fELF\x02\x02' and struct.unpack_from('>H', data, 18)[0] == 21, 'Expected big-endian ELF64 PowerPC')
    phoff = struct.unpack_from('>Q', data, 32)[0]
    phsize, phcount = struct.unpack_from('>HH', data, 54)
    check(phsize == 56, 'Unexpected ELF64 program header size')
    segments = [struct.unpack_from('>IIQQQQQQ', data, phoff+i*phsize) for i in range(phcount)]
    start, end = 0x13f60, 0x141b4
    matches = [s for s in segments if s[0] == 1 and s[1] & 1 and s[3] <= start and end <= s[3]+s[5]]
    check(len(matches) == 1, 'Polling function is not in one executable file-backed segment')
    segment = matches[0];offset = segment[2]+start-segment[3]
    raw = data[offset:offset+end-start]
    (args.out/'func_00013F60.ppc64be.bin').write_bytes(raw)
    decoder = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_64|capstone.CS_MODE_BIG_ENDIAN)
    instructions = list(decoder.disasm(raw, start))
    check(len(instructions)*4 == end-start and all(i.size == 4 for i in instructions), 'Incomplete independent decode')
    decoded = {i.address: (i.mnemonic, i.op_str) for i in instructions}
    expected = {
        0x13fb4: ('lbz', 'r9, 0xe0(r30)'), 0x13fc0: ('cmpwi', 'cr7, r9, 0'),
        0x13fc8: ('beq', 'cr7, 0x14130'), 0x13fcc: ('bl', '0x210328'),
        0x13fd4: ('li', 'r0, 0'), 0x13fdc: ('stb', 'r0, 0xe0(r30)'),
        0x1412c: ('sc', ''), 0x14130: ('bl', '0x210308'),
        0x14138: ('li', 'r11, 0x8d'), 0x1413c: ('cmpwi', 'cr7, r3, 0'),
        0x14140: ('li', 'r3, 0x1e'), 0x14144: ('bne', 'cr7, 0x1412c'),
        0x14148: ('b', '0x13fe0'),
    }
    for address, pair in expected.items():
        check(decoded.get(address) == pair, f'Unexpected original instruction at {address:x}: {decoded.get(address)}')
    text = ''.join(f'{i.address:08X}: {i.bytes.hex()}  {i.mnemonic} {i.op_str}\n' for i in instructions)
    (args.out/'func_00013F60.disassembly.txt').write_text(text, encoding='utf-8')
    result = dict(original_eboot_sha256=hashlib.sha256(data).hexdigest(), source=str(eboot),
        original_bytes_sha256=hashlib.sha256(raw).hexdigest(), elf_file_offset=offset,
        function_start=start, function_end=end, decoded_instructions=len(instructions),
        capstone_version=capstone.__version__, assertions=[dict(address=hex(a),mnemonic=m,operands=o) for a,(m,o) in expected.items()],
        performance_validated=False, unique_game_frames_proven=False, goal_complete=False,
        limitation='Original polling loop verified; no proof that skipping it preserves title timing or frame identity.')
    (args.out/'report.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(dict(original_instructions=len(instructions),polling_assertions=len(expected),eboot_sha256=result['original_eboot_sha256'])))


if __name__ == '__main__':
    main()
