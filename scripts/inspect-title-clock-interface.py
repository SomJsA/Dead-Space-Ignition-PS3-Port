"""Resolve original renderer vtable and prove its integer clock units."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import re
import struct

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def check(ok,why):
    if not ok:raise ValueError(why)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(exist_ok=False)
    eboot=ROOT/'game/work/NPUB30269/EBOOT.ELF';data=eboot.read_bytes()
    check(data[:6]==b'\x7fELF\x02\x02','Expected original ELF64 BE')
    phoff=struct.unpack_from('>Q',data,32)[0];size,count=struct.unpack_from('>HH',data,54)
    check(size==56,'Unexpected program header format')
    segments=[struct.unpack_from('>IIQQQQQQ',data,phoff+i*size) for i in range(count)]

    def read(address,length):
        found=[p for p in segments if p[0]==1 and p[3]<=address and address+length<=p[3]+p[5]]
        check(len(found)==1,'Static bytes not file-backed: '+hex(address))
        p=found[0];offset=p[2]+address-p[3];return data[offset:offset+length]

    def read32(address):return struct.unpack('>I',read(address,4))[0]

    toc=0x283d98;slot=toc-0x7ef4;table=read32(slot)
    entries=[]
    for offset in range(0,0x60,4):
        descriptor=read32(table+offset)
        code,code_toc=read32(descriptor),read32(descriptor+4)
        check(code_toc==toc,'Unexpected descriptor TOC')
        entries.append(dict(offset=offset,descriptor=descriptor,code=code,toc=code_toc,
                            descriptor_bytes=read(descriptor,8).hex()))
    by_offset={e['offset']:e['code'] for e in entries}
    check(by_offset[0x10]==0x13d48 and by_offset[0x44]==0x13f60 and by_offset[0x14]==0x12ebc,'Renderer interface differs')
    (args.out/'renderer-vtable.bin').write_bytes(read(table,0x60))
    bound=ROOT/'artifacts/title-time-paths-20261113-02'
    getter=bound/'functions/func_00012EBC.cpp'
    code=getter.read_text(encoding='utf-8',errors='replace')
    for token in ('func_00212368(ctx)','0x20C4','0x9BA5','0xE353','0xF7CF','ppc_mulhd','ctx->gpr[3], 7','ctx->gpr[3] - ctx->gpr[9]','ppc_rldicl(ctx->gpr[3], 0, 32)'):
        check(token in code,'Clock getter changed: '+token)
    stub=bound/'functions/func_00212368.cpp'
    check('ps3_hle_call(0x8461E528u, ctx)' in stub.read_text(),'Clock import differs')
    # Bind the host implementation and common clock to r10's embedded debug
    # checksums, not to comments or a similarly named current function.
    dump=ROOT/'artifacts/performance-research/title-flip-gates-20261113-01/runs/pdb-files/stdout.log'
    compiled={}
    for line in dump.read_text(encoding='utf-8',errors='replace').splitlines():
        m=re.fullmatch(r'- \(MD5: ([0-9A-F]{32})\) (.+)',line)
        if m:compiled[m[2].replace('\\','/').lower()]=m[1].lower()
    host_sources={}
    for relative in ('tools/ps3recomp/runtime/ppu/ppu_sysprx.cpp','tools/ps3recomp/runtime/platform/guest_clock.c'):
        path=ROOT/relative;raw=path.read_bytes();md5=hashlib.md5(raw).hexdigest()
        check(compiled.get(str(path).replace('\\','/').lower())==md5,'Compiled clock implementation differs')
        host_sources[relative]=dict(md5=md5,sha256=hashlib.sha256(raw).hexdigest())
    sysprx=(ROOT/'tools/ps3recomp/runtime/ppu/ppu_sysprx.cpp').read_text(encoding='utf-8',errors='replace')
    check('ctx->gpr[3] = guest_clock_now_ns() / 1000ull;' in sysprx,'Clock provider changed')
    # The signed reciprocal division is exact throughout int64, including
    # negative magnitudes. For D=1000, M=ceil(2^71/D), excess=D*M-2^71.
    # max(|x|)*excess < 2^71 ensures the excess cannot cross a 1/D gap.
    divisor=1000;shift=71;magic=0x20c49ba5e353f7cf;excess=divisor*magic-(1<<shift)
    check(magic==((1<<shift)+divisor-1)//divisor and 0<excess and (1<<63)*excess<(1<<shift),'Reciprocal proof bounds fail')
    rng=random.Random(0x14130)
    inputs=[-(1<<63),(1<<63)-1,-1,0,1]
    for magnitude in (1000,1<<31,1<<32,1<<53,(1<<63)-1000):
        for delta in range(-3,4):
            for sign in (-1,1):
                x=sign*(magnitude+delta)
                if -(1<<63)<=x<(1<<63):inputs.append(x)
    inputs.extend(rng.randrange(-(1<<63),1<<63) for _ in range(131072))
    with (args.out/'clock-division-cases.bin').open('wb') as stream:
        for x in inputs:
            high=(x*magic)>>64
            value=(high>>7)-(-1 if x<0 else 0)
            expected=(abs(x)//divisor)*(-1 if x<0 else 1)
            check(value==expected,'Clock unit conversion differs')
            stream.write(struct.pack('<qqI',x,value,value&0xffffffff))
    result=dict(state='static_renderer_clock_interface_and_microseconds_to_ms_proven',
        eboot_sha256=hashlib.sha256(data).hexdigest(),toc_slot=slot,vtable=table,entries=entries,
        getter_sha256=sha(getter),clock_stub_sha256=sha(stub),bound_time_report_sha256=sha(bound/'report.json'),
        host_compiled_sources=host_sources,
        returned_clock='signed microseconds / 1000 truncated toward zero, then low uint32 milliseconds',
        reciprocal_proof=dict(divisor=divisor,magic=magic,shift=shift,excess=excess,
                              max_magnitude_times_excess=(1<<63)*excess,denominator=1<<shift,all_int64_bound=True),
        integer_cases=len(inputs),case_record_format='<qqI: signed input us, signed quotient ms, low32 output',
        case_records_sha256=sha(args.out/'clock-division-cases.bin'),
        performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
        limitations=['Static base-class vtable; runtime object identity and all virtual callers are not established.',
            'Wall-time clock provider does not prove all gameplay physics/animation/input integrate time correctly above 60Hz.',
            'Integer return-unit proof is not a full PPU state/callback equivalence proof or a performance optimization.'])
    (args.out/'report.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(dict(renderer_vtable=hex(table),clock_method=hex(by_offset[0x14]),
                         integer_cases=len(inputs),all_int64_unit_proof=True)))


if __name__=='__main__':main()
