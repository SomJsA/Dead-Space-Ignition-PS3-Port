"""Configure actual port targets and audit/compile their native module optimization."""
from __future__ import annotations
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
ROOT=Path(__file__).resolve().parents[1]

def win_argv(command: str) -> list[str]:
    shell=ctypes.WinDLL('shell32',use_last_error=True)
    shell.CommandLineToArgvW.argtypes=[ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_int)]
    shell.CommandLineToArgvW.restype=ctypes.POINTER(ctypes.c_wchar_p)
    count=ctypes.c_int();values=shell.CommandLineToArgvW(command,ctypes.byref(count))
    if not values:raise ctypes.WinError(ctypes.get_last_error())
    try:return [values[i] for i in range(count.value)]
    finally:
        kernel=ctypes.WinDLL('kernel32',use_last_error=True);kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree(values)

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('cmake','ninja','clang','out'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();output=args.out.resolve();output.relative_to(ROOT/'artifacts');output.mkdir(exist_ok=False)
    rows=[]
    for name,config,on,expected in (('debug-on','Debug',True,'-O3'),('debug-off','Debug',False,'-O0'),('relwithdebinfo-on','RelWithDebInfo',True,'-O3')):
        directory=output/name;directory.mkdir();build=directory/'build';commands=[]
        def run(label: str,argv: list[str],cwd=ROOT):
            commands.append(dict(label=label,argv=argv,cwd=str(cwd)))
            result=subprocess.run(argv,cwd=cwd,capture_output=True,check=False)
            (directory/(label+'.stdout.log')).write_bytes(result.stdout);(directory/(label+'.stderr.log')).write_bytes(result.stderr)
            if result.returncode:raise ValueError(f'{name}/{label} failed: {result.returncode}; inspect retained logs')
            return result
        run('configure',[str(args.cmake),'-S',str(ROOT/'port/ds-ignition'),'-B',str(build),'-G','Ninja',
            '-DCMAKE_C_COMPILER='+str(args.clang),'-DCMAKE_CXX_COMPILER='+str(args.clang),'-DCMAKE_MAKE_PROGRAM='+str(args.ninja),
            '-DCMAKE_BUILD_TYPE='+config,'-DPORT_PERF_O3='+('ON' if on else 'OFF'),'-DPORT_DYNAMIC_KERNEL=OFF','-DPORT_DYNAMIC_KERNEL_HOOK=OFF'])
        target='ps3recomp_sdk/CMakeFiles/ps3recomp_runtime.dir/libs/video/rsx_d3d12_vertex_compute.c.obj'
        result=run('commands',[str(args.ninja),'-C',str(build),'-t','commands',target])
        lines=[line for line in result.stdout.decode('utf-8').splitlines() if 'clang-cl.exe' in line and 'rsx_d3d12_vertex_compute.c' in line]
        if len(lines)!=1:raise ValueError('Expected one native module compiler command')
        compiler_argv=win_argv(lines[0]);probe=[compiler_argv[0],'-###',*compiler_argv[1:]]
        command=run('driver',probe,build)
        text=command.stderr.decode('utf-8',errors='replace')
        cc1=[shlex.split(line) for line in text.splitlines() if '"-cc1"' in line]
        if len(cc1)!=1:raise ValueError('Expected one real project cc1 command')
        level=[value for value in cc1[0] if re.fullmatch(r'-O[0123sz]',value)] or ['-O0']
        if level!=[expected] or 'argument unused during compilation: \'-O3\'' in text:
            raise ValueError('Requested project runtime optimization did not reach cc1')
        run('compile',[str(args.cmake),'--build',str(build),'--target',target,'--parallel','2'])
        obj=build/target
        if not obj.is_file():raise ValueError('Actual runtime native object missing')
        compiler_files=list((build/'CMakeFiles').glob('*/CMakeCCompiler.cmake'))
        if len(compiler_files)!=1 or 'set(CMAKE_C_COMPILER_FRONTEND_VARIANT "MSVC")' not in compiler_files[0].read_text(encoding='utf-8'):
            raise ValueError('Expected the clang-cl MSVC frontend')
        (directory/'commands.json').write_text(json.dumps(commands,indent=2)+'\n',encoding='utf-8')
        rows.append(dict(name=name,configuration=config,requested_o3=on,effective_optimization=level,compiler_argv=compiler_argv,
            cc1=cc1[0],object=str(obj),object_sha256=hashlib.sha256(obj.read_bytes()).hexdigest()))
    report=dict(cases=rows,performance_validated=False,game_executable_built=False,
        scope='Actual port CMake configuration and one native runtime object per configuration; no guest or executable link.')
    with (output/'report.json').open('x',encoding='utf-8') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps([dict(name=row['name'],effective=row['effective_optimization']) for row in rows]))

if __name__=='__main__':main()
