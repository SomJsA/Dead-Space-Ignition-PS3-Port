"""Differentially replay a native geometry snapshot against its extra lift.

Run under the POSIX compiler environment (WSL on Windows). No game process,
controller, renderer or external guest memory is involved.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--capture", type=Path, required=True, help="prefix of .ls.bin/.gpr.bin/.json")
parser.add_argument("--generated", type=Path, required=True)
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()
if os.name == "nt":
    parser.error("Use WSL/POSIX to run this CPU-only replay")
prefix = args.capture.resolve()
meta = json.loads(prefix.with_suffix(".json").read_text())
local = prefix.with_suffix(".ls.bin")
regs = prefix.with_suffix(".gpr.bin")
assert meta["image"] == 202 and meta["pc"] == 0xBC0C and meta["r0"] == 0xD1CC
assert local.stat().st_size == 262144 and regs.stat().st_size == 2048
manifest = json.loads((root / "port/ds-ignition/geometry-extra-entries.json").read_text())
assert hashlib.sha256(local.read_bytes()[0x4000:0x4000+56320]).hexdigest() == manifest["payload_sha256"]
output = args.out.resolve()
output.mkdir(parents=True, exist_ok=True)
sdk = root / "tools/ps3recomp"
spu = sdk / "runtime/spu"
units = ['spu_channels', 'spu_drain', 'spu_lockstep', 'spu_coherency', 'spu_workload',
         'spurs_policy', 'spurs_job', 'spu_tsp_weak', 'spu_vm_pagemap', 'spurs_policy_blob_weak', 'spu_interp']
binary = output / "replay"
command = [os.environ.get("CC", "cc"), '-std=gnu17', '-O2', '-mavx2', '-mfma', '-ffp-contract=off',
           '-UNDEBUG', '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections',
           '-I'+str(sdk/'include'), '-I'+str(spu), '-I'+str(spu/'tests'), '-I'+str(sdk/'runtime/platform'),
           str(root/'scripts/fixtures/replay-geometry-entry.c'), str(args.generated.resolve()/'spu_recomp.c'),
           *[str(spu/(unit+'.c')) for unit in units],
           str(sdk/'runtime/platform/guest_clock.c'), str(sdk/'runtime/platform/win32_compat.c'),
           '-pthread', '-lm', '-o', str(binary)]
(output/'build-argv.json').write_text(json.dumps(command, indent=2))
build = subprocess.run(command, capture_output=True, text=True, timeout=120)
(output/'build.stdout').write_text(build.stdout)
(output/'build.stderr').write_text(build.stderr)
if build.returncode:
    raise RuntimeError('Replay build failed; inspect build.stderr')
environment = {k:v for k,v in os.environ.items() if not k.startswith(('SPU_', 'SPURS_', 'YDKJ_', 'GH3_', 'LBP_'))}
results = []
for pc in (0xBC0C, 0xBC44):
    run = subprocess.run([str(binary), str(local), str(regs), hex(meta['pc']), hex(pc), hex(meta['r0'])],
                         env=environment, capture_output=True, text=True, timeout=10)
    (output/(f'{pc:x}.stdout')).write_text(run.stdout)
    (output/(f'{pc:x}.stderr')).write_text(run.stderr)
    if run.returncode:
        raise RuntimeError(f'Replay mismatch or failure at {pc:x}; inspect per-entry logs')
    results.append(json.loads(run.stdout))
report = {'capture':str(prefix), 'ls_sha256':hashlib.sha256(local.read_bytes()).hexdigest(),
          'gpr_sha256':hashlib.sha256(regs.read_bytes()).hexdigest(), 'entries':results,
          'scope':'Captured BC0C and derived BC44 state; all 128 registers and full 256KB LS compared'}
(output/'report.json').write_text(json.dumps(report, indent=2))
print(json.dumps(report))
