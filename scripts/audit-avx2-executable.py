"""Stream the linked x64 executable's disassembly for AVX-512 candidates.

This is an instruction audit, not emulation of a processor without AVX-512.
Any candidates require review; the script does not silently waive CRT code.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('executable', type=Path)
parser.add_argument('--objdump', type=Path, default=Path('C:/Users/somjs/AppData/Local/Programs/LLVM/bin/llvm-objdump.exe'))
parser.add_argument('--out', type=Path, required=True)
args = parser.parse_args()
if args.out.exists():
    raise SystemExit('Existing ISA evidence is preserved')
args.out.parent.mkdir(parents=True, exist_ok=True)
instruction = re.compile(r'^\s*([0-9a-f]+):\s+((?:[0-9a-f]{2}\s+)+)(.*)$', re.I)
registers = re.compile(r'\b(?:zmm[0-9]+|k[0-7])\b', re.I)
count = 0
candidates = []
command = [str(args.objdump), '-d', '--x86-asm-syntax=intel', str(args.executable)]
with args.out.with_suffix('.stderr.log').open('x', encoding='utf-8') as errors:
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors, text=True, encoding='utf-8', errors='replace')
    for line in process.stdout:
        match = instruction.match(line)
        if not match:
            continue
        count += 1
        raw = match[2].split()
        assembly = match[3].strip()
        if raw[0].lower() == '62' or registers.search(assembly):
            candidates.append(dict(address=match[1], bytes=' '.join(raw), instruction=assembly))
    code = process.wait()
if code:
    raise SystemExit(f'Actual executable disassembly failed: {code}')
result = dict(kind='Linked x64 executable AVX-512 instruction candidate audit', executable=str(args.executable),
    executable_sha256=hashlib.sha256(args.executable.read_bytes()).hexdigest(), command=command,
    decoded_instructions=count, avx512_candidate_count=len(candidates), candidates=candidates,
    limitation='Linear disassembly checks executable sections for EVEX prefixes and ZMM/opmask operands. It is not a test on i3-12100 or proof that every runtime/DLL path is compatible.')
args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
print(json.dumps({k:result[k] for k in ['decoded_instructions','avx512_candidate_count','executable_sha256']}))
if candidates:
    raise SystemExit('AVX-512 candidates need explicit review before a compatibility claim')
