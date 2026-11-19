"""Bind renderer delta -> fixed-step accumulator to original PPC and current PDB."""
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
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--pdb-files',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args();args.out.mkdir(exist_ok=False)
    image=ROOT/'game/work/NPUB30269/EBOOT.ELF';data=image.read_bytes()
    assert data[:6]==b'\x7fELF\x02\x02' and struct.unpack_from('>H',data,18)[0]==21
    phoff=struct.unpack_from('>Q',data,32)[0];phsize,count=struct.unpack_from('>HH',data,54);assert phsize==56
    segments=[struct.unpack_from('>IIQQQQQQ',data,phoff+i*phsize) for i in range(count)]

    def read(address,length):
        found=[s for s in segments if s[0]==1 and s[3]<=address and address+length<=s[3]+s[5]];assert len(found)==1
        s=found[0];offset=s[2]+address-s[3];return data[offset:offset+length]

    decoder=capstone.Cs(capstone.CS_ARCH_PPC,capstone.CS_MODE_64|capstone.CS_MODE_BIG_ENDIAN)
    ranges={'clock_global_accessor':(0x40cd0,0x40cdc),'step_accumulator':(0x36064,0x36174),
            'update_entry':(0x3eb68,0x3ebf4),'main_loop':(0x40b94,0x40c7c),
            'set_step_rate':(0x36174,0x361e8),'init_60':(0x408b4,0x408c0)}
    decoded={};parts={}
    for name,(begin,end) in ranges.items():
        raw=read(begin,end-begin);instructions=list(decoder.disasm(raw,begin));assert len(instructions)*4==len(raw)
        decoded.update({i.address:(i.mnemonic,i.op_str) for i in instructions})
        (args.out/(name+'.ppc64be.bin')).write_bytes(raw)
        (args.out/(name+'.txt')).write_text(''.join(f'{i.address:08X}: {i.bytes.hex()}  {i.mnemonic} {i.op_str}\n' for i in instructions))
        parts[name]=dict(start=begin,end=end,instructions=len(instructions),sha256=hashlib.sha256(raw).hexdigest())
    expected={0x40cd0:('lwz','r9, -0x7500(r2)'),0x40cd4:('lwz','r3, 0(r9)'),0x40cd8:('blr',''),
              0x36098:('bl','0x40cd0'),0x360a0:('lwz','r0, 8(r3)'),
              0x3ebb4:('bctrl',''),0x3ebe4:('bl','0x36064'),
              0x36164:('lwz','r9, 0x18(r10)'),0x36168:('slwi','r0, r9, 1'),
              0x3616c:('add','r0, r0, r9'),0x36170:('b','0x36120')}
    expected.update({0x360c4:('fdivs','f31, f30, f31'),0x360d0:('fadds','f12, f13, f12'),
                     0x360d4:('fdivs','f13, f13, f30'),0x360d8:('fmuls','f0, f12, f11'),
                     0x360dc:('stfs','f13, 0x30(r10)'),0x360e0:('fdivs','f11, f31, f11'),
                     0x360e4:('fdivs','f0, f0, f31'),0x360e8:('fctiwz','f0, f0'),
                     0x360f8:('stw','r11, 0(r31)'),0x3610c:('fmuls','f0, f0, f11'),
                     0x36110:('fsubs','f12, f12, f0'),0x36114:('stfs','f12, 0x34(r10)'),
                     0x36120:('cmplw','cr7, r0, r11'),0x36128:('stw','r0, 0(r31)'),
                     0x361a0:('stw','r3, 0x18(r10)'),0x361a4:('stw','r3, 8(r8)'),
                     0x408b4:('li','r3, 0x3c'),0x408b8:('bl','0x36174')})
    for address,pair in expected.items():assert decoded[address]==pair,(hex(address),decoded[address],pair)
    checksums={}
    for line in args.pdb_files.read_text(encoding='utf-8',errors='replace').splitlines():
        match=re.fullmatch(r'- \(MD5: ([0-9A-F]{32})\) (.+)',line)
        if match:checksums[match[2].replace('\\','/').lower()]=match[1].lower()
    selected={'00040CD0','00036064','0003EB68','00040B94','00013880','00040CDC','00036174','000407E4'};sources={};functions={}
    for path in sorted((ROOT/'port/ds-ignition/recompiled').glob('ppu_recomp_*.cpp')):
        raw=path.read_bytes();bodies={}
        for name in selected:
            token=('void func_'+name+'(ppu_context* ctx) {').encode();begin=raw.find(token)
            if begin<0:continue
            end=raw.find(b'\nvoid func_',begin+1);body=raw[begin:end if end>=0 else len(raw)]
            bodies[name]=body
        if not bodies:continue
        md5=hashlib.md5(raw).hexdigest();assert checksums[str(path).replace('\\','/').lower()]==md5
        sources[str(path.relative_to(ROOT))]=dict(sha256=sha(path),compiled_md5=md5)
        for name,body in bodies.items():
            assert name not in functions
            (args.out/('func_'+name+'.cpp')).write_bytes(body)
            functions[name]=dict(source=str(path.relative_to(ROOT)),sha256=hashlib.sha256(body).hexdigest())
    assert set(functions)==selected
    toc=0x283d98;bindings=[]
    for name,delta,length in (('clock-global',-0x7500,4),('step-config',-0x7798,0x18),('time-state',-0x779c,0x38)):
        slot=toc+delta;address=struct.unpack('>I',read(slot,4))[0]
        bindings.append(dict(name=name,toc_slot=slot,address=address,bytes=length))
    assert [b['address'] for b in bindings]==[0x2c89a0,0x28c63c,0x2c7580]
    config=read(0x28c63c,0x18);(args.out/'initial-step-config.bin').write_bytes(config)
    assert struct.unpack_from('>I',config,8)[0]==50 and struct.unpack_from('>f',config,12)[0]==1.0 and struct.unpack_from('>I',config,16)[0]==4
    assert struct.unpack('>f',read(toc-0x7790,4))[0]==1000.0
    plan=dict(kind='original-PPC-bound read-only title delta consumer plan',original_eboot_sha256=sha(image),bindings=bindings,
              constant_slot=toc-0x7790,constant_bits=struct.unpack('>I',read(toc-0x7790,4))[0],guest_writes=False)
    (args.out/'live-plan.json').write_text(json.dumps(plan,indent=2))
    report=dict(state='original_delta_accumulator_and_live_read_plan_bound',original_eboot_sha256=sha(image),parts=parts,
                fixed_assertions=[dict(address=hex(a),mnemonic=m,operands=o) for a,(m,o) in expected.items()],
                sources=sources,functions=functions,pdb_dump_sha256=sha(args.pdb_files),plan_sha256=sha(args.out/'live-plan.json'),
                initial_step_frequency=50,initial_scale=1.0,initial_max_steps=4,
                performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
                limitations=['Initial ELF data is not a live gameplay setting; run the read-only plan before inferring actual frequency.',
                             'Direct update entry is decoded; virtual call target needs runtime object/vtable identity.',
                             'Physical generated C definitions can contain other entry blocks after returns; original PPC ranges are authoritative.',
                             'A fixed-step accumulator is not proof of every physics/input/animation consumer or unique rendered content.'])
    (args.out/'report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(dict(instructions=sum(p['instructions'] for p in parts.values()),assertions=len(expected),initial_hz=50,bindings=bindings)))


if __name__=='__main__':main()
