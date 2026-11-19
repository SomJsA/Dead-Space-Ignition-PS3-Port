"""Audit E0384 before the original PUT store and bind actual native HLE registration."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import capstone

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdb-files',type=Path,action='append',required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(exist_ok=False)
    checksum_sets=[]
    for path in args.pdb_files:
        checksums={}
        for line in path.read_text(encoding='utf-8',errors='replace').splitlines():
            match=re.fullmatch(r'- \(MD5: ([0-9A-F]{32})\) (.+)',line)
            if match:checksums[match[2].replace('\\','/').lower()]=match[1].lower()
        checksum_sets.append(checksums)
    paths=[ROOT/'port/ds-ignition/recompiled/ppu_recomp_000.cpp',
           ROOT/'port/ds-ignition/build-vertex-compute-game-avx2-20261113/ppu_hle_nids.cpp',
           ROOT/'tools/ps3recomp/libs/video/cellGcmSys.c',ROOT/'port/ds-ignition/main.cpp']
    sources={}
    for path in paths:
        raw=path.read_bytes();md5=hashlib.md5(raw).hexdigest()
        assert all(checks[str(path).replace('\\','/').lower()]==md5 for checks in checksum_sets),'Compiled source mismatch: '+str(path)
        sources[str(path.relative_to(ROOT))]=dict(md5=md5,sha256=sha(path))
    ppu=paths[0].read_bytes()
    for name in ('000E0350','00210268','002103C8'):
        start=ppu.index(('void func_'+name+'(ppu_context* ctx) {').encode());end=ppu.index(b'\nvoid func_',start+1)
        (args.out/('func_'+name+'.cpp')).write_bytes(ppu[start:end])
    assert b'ps3_hle_call(0xA547ADDEu, ctx)' in (args.out/'func_00210268.cpp').read_bytes()
    assert b'ps3_hle_call(0x21AC3697u, ctx)' in (args.out/'func_002103C8.cpp').read_bytes()
    registration=paths[1].read_text(encoding='utf-8')
    entries=[]
    for nid,name in (('A547ADDE','cellGcmGetControlRegister'),('21AC3697','cellGcmAddressToOffset')):
        line=next(line for line in registration.splitlines() if 'ps3_hle_register(0x'+nid+'u' in line)
        assert '"'+name+'"' in line and '(void*)'+name in line
        entries.append(line.strip())
    (args.out/'actual-hle-registration.txt').write_text('\n'.join(entries)+'\n')
    data=(ROOT/'game/work/NPUB30269/EBOOT.ELF').read_bytes()
    assert data[:6]==b'\x7fELF\x02\x02'
    phoff=struct.unpack_from('>Q',data,32)[0];size,count=struct.unpack_from('>HH',data,54)
    assert size==56
    segments=[struct.unpack_from('>IIQQQQQQ',data,phoff+i*size) for i in range(count)]
    start,end=0xe0350,0xe03a8
    matches=[p for p in segments if p[0]==1 and p[1]&1 and p[3]<=start and end<=p[3]+p[5]]
    assert len(matches)==1
    p=matches[0];raw=data[p[2]+start-p[3]:p[2]+end-p[3]]
    (args.out/'func_000E0350.ppc64be.bin').write_bytes(raw)
    cs=capstone.Cs(capstone.CS_ARCH_PPC,capstone.CS_MODE_64|capstone.CS_MODE_BIG_ENDIAN)
    decoded=list(cs.disasm(raw,start));assert len(decoded)==22 and all(i.size==4 for i in decoded)
    expected={0xe0364:('mr','r29, r3'),0xe0368:('bl','0x210268'),0xe0370:('mr','r28, r3'),
              0xe0374:('sync',''),0xe0378:('lwz','r3, 8(r29)'),0xe037c:('addi','r4, r1, 0x70'),
              0xe0380:('bl','0x2103c8'),0xe0384:('ld','r2, 0x28(r1)'),0xe0388:('lwz','r0, 0x70(r1)'),
              0xe038c:('ld','r29, 0x88(r1)'),0xe0390:('stw','r0, 0(r28)'),0xe0398:('ld','r28, 0x80(r1)'),0xe03a4:('blr','')}
    actual={i.address:(i.mnemonic,i.op_str) for i in decoded}
    assert all(actual[address]==pair for address,pair in expected.items())
    (args.out/'func_000E0350.disassembly.txt').write_text(''.join(f'{i.address:08X}: {i.bytes.hex()} {i.mnemonic} {i.op_str}\n' for i in decoded))
    result=dict(state='actual_compiled_flush_path_and_original_put_store_verified',sources=sources,
                pdb_dumps={str(p):sha(p) for p in args.pdb_files},original_eboot_sha256=hashlib.sha256(data).hexdigest(),
                original_bytes_sha256=hashlib.sha256(raw).hexdigest(),original_instructions=22,original_assertions=len(expected),
                hle_registration=entries,ready_lr='0xe0384',put_store='0xe0390',
                generated_ppu_changed=False,performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
                limitation='The observer is inside AddressToOffset before returning to E0384; callbacks/trampolines/host scheduling may delay the later PUT store. It records readiness, not exact publication.')
    (args.out/'report.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(dict(original_instructions=22,original_assertions=len(expected),compiled_sources=len(sources),pdb_builds=len(checksum_sets))))


if __name__=='__main__':main()
