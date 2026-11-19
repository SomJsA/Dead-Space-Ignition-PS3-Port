"""Compile frozen scalar/legacy and selective fetch TUs using actual game flags."""
import argparse
from collections import Counter
import ctypes
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def windows_argv(command):
    argc=ctypes.c_int();split=ctypes.windll.shell32.CommandLineToArgvW
    split.argtypes=[ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_int)];split.restype=ctypes.POINTER(ctypes.c_wchar_p)
    pointer=split(command,ctypes.byref(argc))
    if not pointer:raise ctypes.WinError()
    argv=[pointer[i] for i in range(argc.value)]
    ctypes.windll.kernel32.LocalFree.argtypes=[ctypes.c_void_p];ctypes.windll.kernel32.LocalFree.restype=ctypes.c_void_p
    ctypes.windll.kernel32.LocalFree(ctypes.cast(pointer,ctypes.c_void_p));return argv


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--packed-normalized',action='store_true')
    args=parser.parse_args();out=args.out.resolve();out.mkdir(exist_ok=False)
    baseline=ROOT/'artifacts/vertex-compute-game-avx2-20261113-r17'
    manifest=json.loads((baseline/'manifest.json').read_text(encoding='utf-8-sig'))
    frozen=baseline/'source/tools/ps3recomp/libs/video/rsx_vertex_fetch.c'
    relative='tools/ps3recomp/libs/video/rsx_vertex_fetch.c'
    expected=next(value for key,value in manifest['selected_source_sha256'].items() if key.replace('\\','/')==relative)
    assert sha(frozen)==expected
    commands=ROOT/'artifacts/fifo-kick-native-build-20261113-01/ninja-commands.stdout.log'
    command=next(line for line in commands.read_text(encoding='utf-8').splitlines() if 'rsx_vertex_fetch.c.obj' in line and ' -c ' in line)
    argv=windows_argv(command)
    assert Path(argv[-1]).resolve()==ROOT/relative and not any('RSX_VERTEX_FETCH_SIMD=' in a for a in argv)
    common=[a for a in argv[:-1] if a not in ('-c','--') and not a.lower().startswith(('/fo','/fd','/showincludes','-clang:-md','-clang:-mt','-clang:-mf'))]
    legacy=out/'legacy-include';legacy.mkdir()
    header=ROOT/'artifacts/performance-research/selective-vertex-simd-20261113-01/source-initial/files/tools/ps3recomp/libs/video/rsx_vertex_simd.h'
    shutil.copyfile(header,legacy/'rsx_vertex_simd.h')
    shutil.copyfile(frozen,legacy/'frozen-r17-fetch.c')
    pdb_dump=ROOT/'artifacts/performance-research/fifo-submit-path-audit-20261113-01/runs/r17-pdb/stdout.log'
    checksums={}
    for line in pdb_dump.read_text(encoding='utf-8',errors='replace').splitlines():
        match=re.fullmatch(r'- \(MD5: ([0-9A-F]{32})\) (.+)',line)
        if match:checksums[match[2].replace('\\','/').lower()]=match[1].lower()
    shared_headers={}
    shared=out/'shared-headers';shared.mkdir()
    for name in ('rsx_vertex_fetch.h','rsx_vertex_formats.h','rsx_commands.h'):
        path=ROOT/'tools/ps3recomp/libs/video'/name
        compiled=checksums.get(str(path).replace('\\','/').lower())
        if compiled is not None:assert compiled==hashlib.md5(path.read_bytes()).hexdigest()
        initial=ROOT/'artifacts/performance-research/selective-vertex-simd-20261113-01/source-initial/files'/path.relative_to(ROOT)
        if initial.is_file():assert sha(initial)==sha(path)
        shutil.copyfile(path,shared/name)
        shared_headers[str(path.relative_to(ROOT))]=dict(sha256=sha(path),pdb_checksum_present=compiled is not None,
            initial_snapshot_matches=initial.is_file(),binding='PDB checksum' if compiled is not None else 'shared current header copied for both TUs; PDB has no checksum entry')
    # Keep frozen scalar bytes and old SIMD helper independent of current edits.
    shutil.copyfile(frozen,out/'frozen-r17-fetch.c')
    symbols=['rsx_rd_bef','rsx_rd_half_be','rsx_fetch_attrib','rsx_fetch_vertex_masked','rsx_vertex_prepare',
             'rsx_vertex_fetch_prepared','rsx_vertex_fetch_set_simd','rsx_vertex_fetch_get_simd']
    objects=[]

    def compile(label,source,extra):
        obj=out/(label+'.obj')
        c=common+extra+['/Fo'+str(obj),'/Fd'+str(out/(label+'.pdb')),'-c','--',str(source)]
        (out/(label+'-command.json')).write_text(json.dumps(c,indent=2))
        with (out/(label+'-driver.log')).open('wb') as f:subprocess.run(c[:1]+['-###']+c[1:],stdout=f,stderr=subprocess.STDOUT,check=True,cwd=out)
        with (out/(label+'-compile.log')).open('wb') as f:subprocess.run(c,stdout=f,stderr=subprocess.STDOUT,check=True,cwd=out)
        objects.append(obj)

    compile('reference',out/'frozen-r17-fetch.c',['-D'+s+'=reference_'+s for s in symbols])
    compile('legacy',legacy/'frozen-r17-fetch.c',['-I'+str(legacy),'-DRSX_VERTEX_FETCH_SIMD=1','/clang:-mssse3']+['-D'+s+'=legacy_'+s for s in symbols])
    compile('candidate',ROOT/relative,['-DRSX_VERTEX_FETCH_SIMD=1','/clang:-mssse3']+(['-DRSX_VERTEX_PACKED_SIMD=1'] if args.packed_normalized else []))
    compile('oracle',ROOT/'scripts/fixtures/test-selective-vertex-simd.c',['-DORACLE_PACKED_NORMALIZED=1'] if args.packed_normalized else [])
    exe=out/'selective-fetch.exe'
    link=[common[0],'/nologo',*[str(obj) for obj in objects],'/Fe'+str(exe),'/link','/DEBUG','/INCREMENTAL:NO','/PDB:'+str(out/'selective-fetch.pdb')]
    (out/'link-command.json').write_text(json.dumps(link,indent=2))
    with (out/'link.log').open('wb') as f:subprocess.run(link,stdout=f,stderr=subprocess.STDOUT,check=True,cwd=out)
    modes=[]
    for label,nofreq,typed,quick in (('normal',False,False,False),('nofreq',True,False,False),('typed-debug',False,True,True)):
        env=os.environ.copy()
        for key in ('VP_NOFREQ','VTX_TYPEDBG'):env.pop(key,None)
        if nofreq:env['VP_NOFREQ']='1'
        if typed:env['VTX_TYPEDBG']='1'
        with (out/(label+'.stdout.json')).open('wb') as stdout,(out/(label+'.stderr.log')).open('wb') as stderr:
            process=subprocess.run([str(exe),*(['--quick'] if quick else [])],stdout=stdout,stderr=stderr,env=env,check=False,cwd=out)
        if process.returncode:raise RuntimeError('Actual selective fetch oracle failed: '+label+' exit '+str(process.returncode))
        result=json.loads((out/(label+'.stdout.json')).read_text())
        assert result['legacy_alias_counterexample'] and result['mxcsr_environments']==16 and result['candidate_modes']==2
        if args.packed_normalized:assert result['precision_trap_cases']==9216 and result['protected_cases']==320 and result['normalized_mask_cases']==4096
        lines=(out/(label+'.stderr.log')).read_text().splitlines()
        if typed:
            counts=Counter(lines);assert counts and all(count==2 and line.startswith('[VTXTYPE]') for line,count in counts.items())
        else:assert not lines
        modes.append(dict(label=label,result=result,typed_debug_distinct_messages=len(set(lines))))
    result=dict(state='selective_fetch_matches_frozen_scalar_with_alias_and_fp_checks',modes=modes,
                packed_normalized=args.packed_normalized,
                frozen_scalar_sha256=sha(frozen),legacy_header_sha256=sha(header),candidate_source_sha256=sha(ROOT/relative),
                candidate_header_sha256=sha(ROOT/'tools/ps3recomp/libs/video/rsx_vertex_simd.h'),
                shared_headers=shared_headers,legacy_header_resolution='Adjacent frozen source/header directory; independent of current SIMD header',
                executable_sha256=sha(exe),actual_game_compile_command=command,
                compiler_option_scope='Actual r17 game flags; only output/dependency files redirected, APIs renamed, legacy/candidate SIMD macro enabled.',
                performance_validated=False,unique_game_frames_proven=False,goal_complete=False)
    (out/'report.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(dict(state=result['state'],modes=len(modes),full_state_cases=sum(m['result']['full_state_cases'] for m in modes),
                          dense_cases=sum(m['result']['dense_cases'] for m in modes),legacy_alias_counterexample=True)))


if __name__=='__main__':main()
