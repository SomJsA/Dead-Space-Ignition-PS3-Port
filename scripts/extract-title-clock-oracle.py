"""Freeze the exact clock HLE body for its standalone state oracle."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args()
source=ROOT/'tools/ps3recomp/runtime/ppu/ppu_sysprx.cpp'
raw=source.read_bytes()
signature=b'static void sys_time_get_system_time(ppu_context* ctx)'
if raw.count(signature)!=1:raise ValueError('Clock HLE function boundary ambiguous')
start=raw.index(signature);end=raw.index(b'\n}',start)+2
body=raw[start:end]+b'\n'
if b'ctx->gpr[3] = guest_clock_now_ns() / 1000ull;' not in body:raise ValueError('Original result expression differs')
with (args.output/'title-clock-function.h').open('xb') as f:f.write(body)
report=dict(source_sha256=hashlib.sha256(raw).hexdigest(),function_sha256=hashlib.sha256(body).hexdigest(),
            source=str(source),start_byte=start,end_byte=end,limitation='Exact function body, not whole sysprx registration/module integration')
with (args.output/'function-source.json').open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
