"""Guard against accepting ambiguous/incorrect renderer validation scopes."""
import importlib.util
import json
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('archive_vertex',ROOT/'scripts/archive-vertex-compute-session.py')
archive=importlib.util.module_from_spec(spec);spec.loader.exec_module(archive)
ENABLED='[D3D12] Debug layer enabled\n'
DISABLED='[D3D12] Debug layer disabled\n'

class DebugScope(unittest.TestCase):
    def test_clean_positive(self):
        r=archive.renderer_debug_scope({'D3D12_DBG':'0','D3D12_IQ':None},DISABLED,True)
        self.assertFalse(r['debug_device']);self.assertFalse(r['info_queue_requested'])
    def test_debug_positive_from_frozen_r8(self):
        folder=ROOT/'artifacts/performance-research/vertex-fresh-game-hc-20261113-01/cohort/session'
        session=json.loads((folder/'session.json').read_text(encoding='utf-8-sig'))
        stdout=(folder/'session-files'/Path(session['stdout']).name).read_text(encoding='utf-8-sig',errors='replace')
        r=archive.renderer_debug_scope(session['flags'],stdout,False)
        self.assertTrue(r['debug_device']);self.assertTrue(r['info_queue_requested'])
    def test_iq_string_zero_is_not_disabled(self):
        with self.assertRaises(ValueError):archive.renderer_debug_scope({'D3D12_DBG':'0','D3D12_IQ':'0'},DISABLED,True)
    def test_clean_rejects_enabled_flag(self):
        with self.assertRaises(ValueError):archive.renderer_debug_scope({'D3D12_DBG':'1','D3D12_IQ':None},DISABLED,True)
    def test_clean_rejects_enabled_marker(self):
        with self.assertRaises(ValueError):archive.renderer_debug_scope({'D3D12_DBG':'0','D3D12_IQ':None},ENABLED,True)
    def test_missing_or_conflicting_markers(self):
        for text in ('',ENABLED+DISABLED):
            with self.assertRaises(ValueError):archive.renderer_debug_scope({'D3D12_DBG':'0','D3D12_IQ':None},text,True)
    def test_unavailable_debug_not_accepted(self):
        with self.assertRaises(ValueError):archive.renderer_debug_scope({'D3D12_DBG':'1','D3D12_IQ':'1'},'[D3D12] Debug layer requested but unavailable',False)
    def test_debug_requires_info_queue_request(self):
        with self.assertRaises(ValueError):archive.renderer_debug_scope({'D3D12_DBG':'1','D3D12_IQ':None},ENABLED,False)

if __name__=='__main__':unittest.main()
