"""Archive a stopped actual-game compute session, including raw logs and captures."""
from __future__ import annotations
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
from pathlib import Path
import re
import shutil
ROOT=Path(__file__).resolve().parents[1]

def load(p: Path):return json.loads(p.read_text(encoding='utf-8-sig'))
def digest(p: Path):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def renderer_debug_scope(flags: dict,stdout: str,clean: bool):
    expected='0' if clean else '1'
    if flags.get('D3D12_DBG')!=expected:raise ValueError('Renderer debug flag differs from requested mode')
    enabled='[D3D12] Debug layer enabled' in stdout
    disabled='[D3D12] Debug layer disabled' in stdout
    unavailable='[D3D12] Debug layer requested but unavailable' in stdout
    # IQ uses getenv presence, so the STRING '0' would still enable draining.
    iq=flags.get('D3D12_IQ') is not None
    if clean:
        if not disabled or enabled or unavailable or iq:raise ValueError('Clean runtime did not explicitly disable debug and info-queue request')
    elif not enabled or disabled or unavailable or not iq:
        raise ValueError('Requested debug/info-queue validation was not actually enabled')
    return dict(debug_device=enabled,info_queue_requested=iq,
        renderer_validation_scope='shader_error_word_without_debug_layer' if clean else 'debug_layer_and_shader_error_word')
def stopped(pid: int):
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];k.OpenProcess.restype=wintypes.HANDLE
    k.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD];k.WaitForSingleObject.restype=wintypes.DWORD
    k.CloseHandle.argtypes=[wintypes.HANDLE]
    handle=k.OpenProcess(0x100000,False,pid)
    if not handle:
        if ctypes.get_last_error()==87:return
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if k.WaitForSingleObject(handle,0)!=0:raise ValueError('Session PID is still live; archive after stopping its owned game')
    finally:k.CloseHandle(handle)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profile',required=True)
    p.add_argument('--case',required=True,choices=('HardwareCrack','TraceRoute','SystemOverride'))
    p.add_argument('--mode',required=True,choices=('Validate','Takeover','FrameFallback','Control','Runtime','RuntimeClean','ControlClean'))
    p.add_argument('--incomplete-reason',default='')
    p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    out=a.out.resolve();out.relative_to(ROOT/'artifacts')
    s=load(ROOT/'artifacts/probe-current.json')
    if s['profile']!=a.profile:raise ValueError('Current session is not the requested profile')
    stopped(s['pid']);text=Path(s['stderr']).read_text(encoding='utf-8-sig',errors='replace')
    if digest(Path(s['executable']))!=s['executable_sha256']:raise ValueError('Session executable changed')
    if s['build_options'].get('PORT_RSX_VERTEX_COMPUTE') not in ('ON','True','1'):raise ValueError('Compute not compiled')
    runtime=a.mode in ('Runtime','RuntimeClean')
    control=a.mode in ('Control','ControlClean')
    clean=a.mode in ('RuntimeClean','ControlClean')
    debug_scope=renderer_debug_scope(s['flags'],Path(s['stdout']).read_text(encoding='utf-8-sig',errors='replace'),clean)
    if control:debug_scope['renderer_validation_scope']='legacy_cpu_without_debug_layer' if clean else 'legacy_cpu_with_debug_layer'
    if '[VTX-COMPUTE-ERROR]' in text or re.search(r'D3D12 (?:ERROR|CORRUPTION)|\[D3D12-IQ\]\[sev=[01] ',text):raise ValueError('Renderer reported a compute or D3D12 error; keep failed raw evidence')
    dimensions=re.search(r'\[NATIVE-RES\] guest=1280x720 output=(\d+)x(\d+) scale=(\d+)',text)
    if not dimensions or dimensions.groups()!=('3840','2160','3'):raise ValueError('Actual internal resolution differs from 4K')
    expected_asset={'HardwareCrack':'hack_1_5.crack','TraceRoute':'hack_1_4.hack','SystemOverride':'hack_1_2.tur'}[a.case]
    if s.get('observed_gameplay_asset')!=expected_asset:raise ValueError('Unexpected gameplay asset')
    speed=Path(s['speed']).read_text(encoding='utf-8-sig').strip()
    if float(speed)!=1:raise ValueError('Gameplay speed control is not 1x')
    rows=[]
    admission=[{k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',m.group(1))}
        for m in re.finditer(r'\[VTX-COMPUTE-ADMISSION\] (.*)',text)]
    sharing=[{k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',m.group(1))}
        for m in re.finditer(r'\[VTX-COMPUTE-SHARING\] (.*)',text)]
    run_profiles=[]
    for m in re.finditer(r'\[VTX-COMPUTE-RUN\] (.*)',text):
        row={k:float(v) if k.endswith('_ms') else int(v) for k,v in re.findall(r'(\w+)=([0-9.]+)',m.group(1))}
        if run_profiles and any(v<run_profiles[-1].get(k,0) for k,v in row.items()):raise ValueError('Run counters decreased')
        if row['avoided_table_clear_bytes']!=row['preflight_rejects']*2*16384*8:
            raise ValueError('Analytic avoided hash clearing count differs')
        run_profiles.append(row)
    for match in re.finditer(r'\[VTX-COMPUTE-STATS\] (.*)',text):
        row={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',match.group(1))}
        if rows and any(v<rows[-1].get(k,0) for k,v in row.items()):raise ValueError('Counters decreased')
        rows.append(row)
    if control:
        if '[VTX-COMPUTE] enabled=0' not in text or rows:raise ValueError('Control accidentally enabled compute')
    else:
        validate=0 if runtime else 1
        if not rows or not re.search(r'\[VTX-COMPUTE\] enabled=1 validate='+str(validate)+' ',text):raise ValueError('Requested compute mode did not execute')
        last=rows[-1]
        if a.mode=='FrameFallback':
            if not last['frame_fallbacks'] or last['dispatches'] or not last['cpu_draws']:raise ValueError('Forced CPU frame fallback did not execute')
        elif runtime:
            if not last['dispatches'] or not last['gpu_draws'] or last['checks'] or last['checked_jobs']:
                raise ValueError('Non-diagnostic runtime path did not execute, or still used full VB checks')
        elif not last['dispatches'] or not last['gpu_draws'] or not last['checks'] or not last['checked_jobs']:
            raise ValueError('Compute/graphics/whole-VB comparison did not execute')
        if not a.incomplete_reason and a.mode!='FrameFallback' and not last.get('graphics_gpu'):
            raise ValueError('Actual game GPU draw commands were not counted')
        if a.mode=='Takeover' and not last['takeovers']:raise ValueError('No continued-run takeover observed')
        if run_profiles and run_profiles[-1]['preflight_rejects']>last['batch_rejects']:
            raise ValueError('Preflight rejection was not counted as a batch rejection')
        if s['flags'].get('RSX_VERTEX_COMPUTE_PREPARE_MODE')=='planned':
            if not admission or not admission[-1]['planned_packets'] or admission[-1]['legacy_packets'] or \
                admission[-1]['staged_arena_bytes'] or admission[-1]['intermediate_copy_bytes']:
                raise ValueError('Planned capture mode unexpectedly used the staging arena')
        elif s['flags'].get('RSX_VERTEX_COMPUTE_PREPARE_MODE')=='shared':
            if not sharing or not sharing[-1]['packets'] or not sharing[-1]['committed_packets'] or not admission or \
                admission[-1]['planned_packets'] or admission[-1]['legacy_packets'] or admission[-1]['staged_arena_bytes'] or admission[-1]['intermediate_copy_bytes']:
                raise ValueError('Shared capture mode did not execute, or unexpectedly staged data')
            if sharing[-1]['max_group_bytes']>4*1024*1024:raise ValueError('Shared group exceeds safe snapshot bound')
    out.mkdir(exist_ok=False);files={}
    def copy(source: Path,destination: Path):
        source=source.resolve();source.relative_to(ROOT)
        destination.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,destination)
        sha=digest(source)
        if digest(destination)!=sha:raise ValueError('Archived evidence differs')
        files[str(destination.relative_to(out))]=dict(source=str(source.relative_to(ROOT)),sha256=sha,bytes=source.stat().st_size)
    for name in ('stdout','stderr','speed','pad','capture_trigger','process_manifest','launcher_stdout','launcher_stderr'):
        if s.get(name) and Path(s[name]).is_file():copy(Path(s[name]),out/'session-files'/Path(s[name]).name)
    copy(ROOT/'artifacts/probe-current.json',out/'session.json')
    for source_root,folder in ((Path(s['capture']),'captures'),(ROOT/'artifacts'/(a.profile+'-measurement'),'measurement')):
        if source_root.is_dir():
            for source in source_root.rglob('*'):
                if source.is_file():copy(source,out/folder/source.relative_to(source_root))
    # The aggregate measurement report references external native samples,
    # screenshots and per-thread CPU CSV/JSON files. Freeze these actual inputs,
    # rather than retaining only paths into mutable top-level artifacts.
    for source in (ROOT/'artifacts').glob(a.profile+'-measurement-*'):
        if source.is_file():copy(source,out/'measurement-inputs'/source.name)
    for suffix in ('-saves.jsonl','-saves.stderr.log'):
        source=ROOT/'artifacts'/(a.profile+suffix)
        if source.is_file():copy(source,out/'session-files'/source.name)
    report=dict(state='partial_diagnostic_session_no_gameplay_acceptance' if a.incomplete_reason else
        'actual_game_compute_disabled_control_clean_passed' if a.mode=='ControlClean' else
        'actual_game_compute_disabled_control_passed' if control else
        'actual_game_compute_runtime_clean_functional_passed' if a.mode=='RuntimeClean' else
        'actual_game_compute_runtime_functional_passed' if runtime else 'actual_game_compute_diagnostics_passed',
        gameplay_acceptance=not bool(a.incomplete_reason),incomplete_reason=a.incomplete_reason,profile=a.profile,case=a.case,mode=a.mode,
        session=s['stamp'],executable_sha256=s['executable_sha256'],asset=expected_asset,dimensions=[3840,2160],speed_control=speed,
        **debug_scope,compute_enabled=not control,vertex_diagnostic=(not runtime and not control),stats=rows,profiles=[{k:float(v) for k,v in re.findall(r'(\w+)=([0-9.]+)',m.group(1))}
            for m in re.finditer(r'\[VTX-COMPUTE-PROFILE\] (.*)',text)],
        admission=admission,run_profiles=run_profiles,sharing=sharing,
        files=files,performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
        limitations=['Experimental compute is disabled; original CPU vertex preparation executed.' if control else
            'This Runtime checks the shader error word; full VB diagnostics are disabled.' if runtime else
            'Whole-VB comparison proves owned packet CPU/GPU conversion, not general guest synchronization or actual game shader equivalence.',
            'D3D12 debug/info-queue validation is disabled.' if clean else 'D3D12 debug/info-queue validation is enabled.',
            'Host load, profiling, hidden presentation and unique-game-frame provenance still limit performance conclusions.'])
    with (out/'report.json').open('x',encoding='utf-8') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps(dict(profile=a.profile,mode=a.mode,stats=rows[-1] if rows else {},files=len(files),performance_validated=False)))
if __name__=='__main__':main()
