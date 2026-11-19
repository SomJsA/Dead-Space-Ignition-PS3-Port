"""Replay a native LS/GPR through actual cached/uncached SPU interpretation."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--capture', type=Path, required=True)
parser.add_argument('--out', type=Path, required=True)
args = parser.parse_args()
if os.name == 'nt':
    parser.error('Use WSL/POSIX for this CPU-only replay')
root = Path(__file__).resolve().parent.parent
capture = args.capture.resolve()
meta = json.loads(capture.with_suffix('.json').read_text())
local, regs = capture.with_suffix('.ls.bin'), capture.with_suffix('.gpr.bin')
assert local.stat().st_size == 262144 and regs.stat().st_size == 2048
out = args.out.resolve()
out.mkdir(parents=True, exist_ok=False)
sdk = root/'tools/ps3recomp'
spu = sdk/'runtime/spu'
units = ['spu_channels', 'spu_drain', 'spu_lockstep', 'spu_coherency', 'spu_workload',
         'spurs_policy', 'spurs_job', 'spu_tsp_weak', 'spu_vm_pagemap', 'spurs_policy_blob_weak', 'spu_interp']
binary = out/'replay'
subprocess.run([os.environ.get('CC', 'cc'), '-std=gnu17', '-O2', '-UNDEBUG', '-mavx2', '-mfma', '-ffp-contract=off',
                '-I'+str(sdk/'include'), '-I'+str(spu), '-I'+str(spu/'tests'), '-I'+str(sdk/'runtime/platform'),
                str(root/'scripts/fixtures/replay-interpreter-cache.c'), *[str(spu/(u+'.c')) for u in units],
                str(sdk/'runtime/platform/guest_clock.c'), str(sdk/'runtime/platform/win32_compat.c'),
                '-pthread', '-lm', '-o', str(binary)], check=True)
env = {k:v for k,v in os.environ.items() if not k.startswith(('SPU_', 'SPURS_', 'YDKJ_', 'LBP_', 'GH3_'))}
env['SPU_STEPCAP'] = '100000000'
results = []
skipped_dma = []
for mode in ('0', '1'):
    prefix = out/('cache-'+mode)
    env['SPU_INTERP_DECODE_CACHE'] = mode
    run = subprocess.run([str(binary), str(local), str(regs), hex(meta['pc']), hex(meta['r0']), str(prefix), str(prefix)+'.json'],
                         check=True, timeout=30, env=env, capture_output=True, text=True)
    (out/('cache-'+mode+'.stderr.log')).write_text(run.stderr)
    skipped_dma.append([line for line in run.stderr.splitlines() if '[spu-dma] SKIP ' in line])
    results.append(json.loads(prefix.with_suffix('.json').read_text()))
for suffix in ('.ls.bin', '.gpr.bin'):
    assert (out/('cache-0'+suffix)).read_bytes() == (out/('cache-1'+suffix)).read_bytes(), suffix
assert results[0]['steps'] == results[1]['steps']
assert skipped_dma[0] == skipped_dma[1]
report = {'capture':str(capture), 'ls_sha256':hashlib.sha256(local.read_bytes()).hexdigest(),
          'gpr_sha256':hashlib.sha256(regs.read_bytes()).hexdigest(), 'results':results,
          'full_ls_and_128_registers_equal':True,
          'identical_skipped_dma_operations':len(skipped_dma[0]),
          'native_inputs_complete':not skipped_dma[0],
          'scope':'Decode equivalence with LS/GPR snapshot only; external guest memory was not captured. Timings exclude skipped DMA and are not native gameplay FPS'}
(out/'report.json').write_text(json.dumps(report, indent=2))
print(json.dumps(report))
