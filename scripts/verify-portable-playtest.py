"""Extract, relocate, verify and hidden-smoke the delivered ZIP on PowerShell 5.1."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]
SHELL=Path('C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe')


def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    out=args.out.resolve();assert out.is_relative_to(ROOT/'artifacts') and not out.exists();out.mkdir()
    relocated=out/'中文 路径 & spaces';relocated.mkdir()
    with zipfile.ZipFile(args.archive) as z:
        for entry in z.infolist():assert (relocated/entry.filename).resolve().is_relative_to(relocated)
        z.extractall(relocated)  # Each member's CRC is checked while extracting.
    folders=[p for p in relocated.iterdir() if p.is_dir()];assert len(folders)==1;package=folders[0]
    m=load(package/'package-manifest.json')
    for relative,record in m['files'].items():
        path=package/relative
        assert path.resolve().is_relative_to(package) and path.is_file() and not path.is_symlink()
        assert path.stat().st_size==record['bytes'] and sha(path)==record['sha256'],relative
    env=os.environ.copy();forbidden=out/'forbidden-inherited-lineage.jsonl'
    env.update(RSX_FRAME_LINEAGE_PATH=str(forbidden),RSX_FRAME_LINEAGE_RUN_ID='must-not-inherit',RSX_VERTEX_COMPUTE='1',
               D3D12_WINDOW_WIDTH='7680',D3D12_WINDOW_HEIGHT='4320',PS3_HDD0_ROOT='Z:/invalid-old-project',
               DSIGN_MEM_TRIGGER=str(out/'forbidden-trigger.txt'),SPU_FLOAT_RZ='0',D3D12_VERTEX_SIMD='0')

    def run(label,extra,timeout):
        command=[str(SHELL),'-NoProfile','-ExecutionPolicy','Bypass','-File',str(package/'Start-Game.ps1'),*extra]
        (out/(label+'-command.json')).write_text(json.dumps(command,ensure_ascii=False,indent=2),encoding='utf-8')
        result=subprocess.run(command,cwd=out,env=env,capture_output=True,timeout=timeout)
        (out/(label+'.stdout.log')).write_bytes(result.stdout);(out/(label+'.stderr.log')).write_bytes(result.stderr)
        assert result.returncode==0,(label,result.returncode)
        return result

    result=run('check',['-CheckOnly'],60);prepared=None
    for encoding in ('utf-8-sig','mbcs','utf-16'):
        try:prepared=json.loads(result.stdout.decode(encoding));break
        except (ValueError,UnicodeError):pass
    assert prepared and prepared['internal_resolution']==[3840,2160] and prepared['window']==[1280,720] and prepared['speed']==1
    assert not prepared['frame_lineage_enabled'] and not prepared['vertex_compute_enabled']
    assert prepared['environment']['RSX_VERTEX_COMPUTE']=='0'
    assert prepared['environment']['D3D12_VERTEX_SIMD']=='1' and prepared['environment']['SPU_FLOAT_RZ']=='1'
    for key,value in prepared['environment'].items():
        if key.endswith(('_ROOT','_FILE','DISK_CACHE')):assert Path(value).is_relative_to(package),(key,value)
    experiment_prepared=None
    experiment=run('check-gpu-experiment',['-CheckOnly','-VertexComputeExperiment'],60)
    for encoding in ('utf-8-sig','mbcs','utf-16'):
        try:experiment_prepared=json.loads(experiment.stdout.decode(encoding));break
        except (ValueError,UnicodeError):pass
    assert experiment_prepared['vertex_compute_enabled'] and experiment_prepared['environment']['RSX_VERTEX_COMPUTE']=='1'
    run('smoke',['-SmokeTest'],100)
    logs=package/'Logs';exits=list(logs.glob('*.exit.json'));assert len(exits)==1;exit_record=load(exits[0])
    assert exit_record['smoke_test_stopped_owned_process'] and exit_record['elapsed_seconds']>=25
    stderr=next(logs.glob('*.stderr.log')).read_text(encoding='utf-8',errors='replace')
    stdout=next(logs.glob('*.stdout.log')).read_text(encoding='utf-8',errors='replace')
    combined=stdout+'\n'+stderr
    assert '[VP-FETCH] startup_requested=1 actual=1' in combined
    assert 'backend init OK' in combined
    # Boot can remain in the movie/menu without initializing the vertex producer.
    # Require the child's explicit opt-out, and reject any observed opt-in.
    assert '[VTX-COMPUTE] enabled=1' not in combined
    assert '0xC0000005' not in combined and '0xc0000005' not in combined
    assert not forbidden.exists(),'Inherited frame-lineage diagnostic leaked into portable game'
    assert list(logs.glob('*.timeline.jsonl'))
    settings=load(next(logs.glob('*.settings.json')));assert settings['smoke_test'] and settings['environment']['D3D12_WINDOW_HIDDEN']=='1'
    run('export',['-ExportLogs'],60);exports=list((package/'Reports').glob('*.zip'));assert len(exports)==1
    with zipfile.ZipFile(exports[0]) as z:assert z.testzip() is None and len(z.namelist())>=6
    # Only this extracted copy's mutable save/cache/log folders may change.
    for relative,record in m['files'].items():assert sha(package/relative)==record['sha256'],'Immutable file changed: '+relative
    for entry in load(ROOT/'artifacts/merged-performance-preserved-identities-20261112.json'):assert sha(ROOT/entry['path'])==entry['sha256']
    report=dict(state='portable_zip_crc_hash_relocation_and_hidden_boot_passed',archive=str(args.archive.resolve()),archive_sha256=sha(args.archive),
                relocated_package=str(package),immutable_files_verified=len(m['files']),executable_sha256=m['executable_sha256'],
                windows_powershell_51_used=True,unicode_spaces_ampersand_path=True,inherited_controls_isolated=True,
                window=[1280,720],internal_resolution_setting=[3840,2160],speed_setting=1,simd_startup_actual=1,
                hidden_boot_only=True,gameplay_evidence='Existing exact-r19 native 4K1x HC/TR/SO regressions; no new visible play session.',
                log_export_verified=True,originals_preserved=True,performance_validated=False,unique_game_frames_proven=False)
    assert settings['environment']['RSX_VERTEX_COMPUTE']=='0' and not settings['vertex_compute_enabled']
    report.update(default_compute_environment='0',gpu_experiment_environment='1',
                  runtime_vertex_producer_initialized='[VTX-COMPUTE] enabled=0' in combined)
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(state=report['state'],files=report['immutable_files_verified'],hidden_boot_only=True)))


if __name__=='__main__':main()
