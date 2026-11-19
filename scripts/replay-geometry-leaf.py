"""Compare a captured native geometry leaf with its generated register copy."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--capture', type=Path, required=True)
parser.add_argument('--generated', type=Path, required=True)
parser.add_argument('--out', type=Path, required=True)
parser.add_argument('--rounds', type=int, default=1000)
args = parser.parse_args()
if os.name == 'nt':
    parser.error('Use WSL/POSIX for this CPU-only replay')
root = Path(__file__).resolve().parent.parent
prefix = args.capture.resolve(); generated = args.generated.resolve()
meta = json.loads(prefix.with_suffix('.json').read_text())
local, regs = prefix.with_suffix('.ls.bin'), prefix.with_suffix('.gpr.bin')
assert meta['image'] == 202 and meta['entry'] == 0x8318 and not meta['guest_state_modified']
assert local.stat().st_size == 262144 and regs.stat().st_size == 2048
payload = json.loads((root/'port/ds-ignition/geometry-extra-entries.json').read_text())
assert hashlib.sha256(local.read_bytes()[0x4000:0x4000+56320]).hexdigest() == payload['payload_sha256']
generation = json.loads((generated/'generation-report.json').read_text())
assert hashlib.sha256((generated/'spu_recomp.c').read_bytes()).hexdigest() == generation['generated_sha256']
out = args.out.resolve(); out.mkdir(parents=True, exist_ok=False)
sdk = root/'tools/ps3recomp'; spu = sdk/'runtime/spu'
units = ['spu_channels', 'spu_drain', 'spu_lockstep', 'spu_coherency', 'spu_workload',
         'spurs_policy', 'spurs_job', 'spu_tsp_weak', 'spu_vm_pagemap', 'spurs_policy_blob_weak', 'spu_interp']
binary = out/'replay'
command = [os.environ.get('CC', 'cc'), '-std=gnu17', '-O2', '-UNDEBUG', '-mavx512f', '-mavx512vl',
           '-DSPU_AVX512_RZ=1', '-ffp-contract=off', '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections',
           '-I'+str(sdk/'include'), '-I'+str(spu), '-I'+str(spu/'tests'), '-I'+str(sdk/'runtime/platform'),
           '-I'+str(root/'port/ds-ignition'), str(root/'scripts/fixtures/replay-geometry-leaf.c'),
           str(generated/'spu_recomp.c'), *[str(spu/(u+'.c')) for u in units],
           str(sdk/'runtime/platform/guest_clock.c'), str(sdk/'runtime/platform/win32_compat.c'),
           '-pthread', '-lm', '-o', str(binary)]
(out/'compile-command.json').write_text(json.dumps(command, indent=2))
subprocess.run(command, check=True)
env = {k:v for k,v in os.environ.items() if not k.startswith(('SPU_', 'SPURS_', 'DSIGN_', 'YDKJ_', 'LBP_', 'GH3_'))}
env['DSIGN_GEOMETRY_LEAF'] = '1'
run = subprocess.run([str(binary), str(local), str(regs), str(meta['pc']), str(meta['status']),
                      str(meta['host_depth']), str(meta['int_enable']), str(meta['event_status']), str(meta['event_mask']),
                      str(args.rounds), str(out/'timing.json')], capture_output=True, text=True, env=env, timeout=30)
(out/'stdout.log').write_text(run.stdout); (out/'stderr.log').write_text(run.stderr)
if run.returncode or '[spu-dma] SKIP ' in run.stderr:
    raise RuntimeError('Leaf mismatch or external memory access; inspect replay logs')
cases = [json.loads(line) for line in run.stdout.splitlines() if line.startswith('{')]
assert len(cases) == 5 and all(not c['register_byte_differences'] and not c['local_store_byte_differences'] for c in cases)
report = {'capture':str(prefix), 'capture_metadata':meta, 'cases':cases,
          'local_store_sha256':hashlib.sha256(local.read_bytes()).hexdigest(),
          'registers_sha256':hashlib.sha256(regs.read_bytes()).hexdigest(), 'generation':generation,
          'timing':json.loads((out/'timing.json').read_text()),
          'scope':'Native leaf input, all 128 registers/full 256KB LS and return/control/trampoline compared. CPU replay timings exclude input reset; not gameplay FPS.'}
(out/'report.json').write_text(json.dumps(report, indent=2))
print(json.dumps({'cases':cases,'timing':report['timing']}))
