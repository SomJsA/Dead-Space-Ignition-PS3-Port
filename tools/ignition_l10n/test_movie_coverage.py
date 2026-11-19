"""Timing edits must never change artwork, cross movies, or supersede approved data."""
from copy import deepcopy
import json
from pathlib import Path
import struct
import tempfile
import unittest

from .extend_movie_cue_coverage import extend, sha


class MovieCoverageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'source'
        self.source.mkdir()
        self.manifest = self.source / 'manifest.json'
        self.evidence = self.root / 'evidence.json'
        self.output = self.root / 'extended'

    def fixture(self, two=False):
        count = 2 if two else 1
        data = bytearray(64 + count * 64)
        cues, ranges = [], []
        for i in range(count):
            offset = (len(data) + 63) & ~63
            data.extend(bytes(offset - len(data)))
            rgba = bytes([10 + i, 20, 30, 255])
            data.extend(rgba)
            first, end = (20, 30) if i == 0 else (35, 45)
            signature = [1280, 720, 100, 24, 1, 1000]
            struct.pack_into('<16I', data, 64 + i * 64, *signature, first, end, 20, 20, 1, 1, offset, 4, 1, 0)
            cues.append(dict(id=f'VIDEO:fixture:{i}', header_signature=signature, first=first, end=end,
                             tile_width=1, tile_height=1, rgba_sha256=sha(rgba), translation='test'))
            ranges.append(dict(cue_id=cues[-1]['id'], draft=[first, end], positive_extent=[first-2, end+2],
                               audited_band=[10, 60], timing_approved=False))
        struct.pack_into('<8s6I', data, 0, b'IGCUE001', len(data), count, 64, 64, 64 + count * 64, 1)
        data[32:64] = bytes.fromhex('9b912b568c105e18b51b22199d4e37a61e9859ef7f903e47fee4c28082c4c140')
        (self.source / 'movie-cues.bin').write_bytes(data)
        original = dict(bytes=len(data), binary_sha256=sha(data), cues=cues,
                        timing_approved=False, native_visual_acceptance=False)
        self.manifest.write_text(json.dumps(original), encoding='utf-8')
        evidence = dict(cue_manifest_sha256=sha(self.manifest.read_bytes()), ranges=ranges)
        self.write_evidence(evidence)
        return original, evidence, bytes(data)

    def write_evidence(self, evidence):
        self.evidence.write_text(json.dumps(evidence), encoding='utf-8')

    def reject(self, evidence):
        self.write_evidence(evidence)
        with self.assertRaises(ValueError):
            extend(self.manifest, self.evidence, self.output)
        self.assertFalse(self.output.exists())

    def test_extension_changes_only_first_end_words_and_preserves_pixels(self):
        _, _, before = self.fixture()
        result = extend(self.manifest, self.evidence, self.output)
        after = (self.output / 'movie-cues.bin').read_bytes()
        self.assertEqual(struct.unpack_from('<2I', after, 88), (18, 32))
        self.assertEqual(before[:88], after[:88])
        self.assertEqual(before[96:], after[96:])
        self.assertTrue(result['glyph_pixels_byte_identical'])
        self.assertFalse(result['timing_approved'])
        self.assertFalse(result['native_visual_acceptance'])
        self.assertEqual((self.source / 'movie-cues.bin').read_bytes(), before)

    def test_unknown_duplicate_missing_cues_rejected(self):
        _, evidence, _ = self.fixture()
        for rows in ([], evidence['ranges'] * 2, [dict(evidence['ranges'][0], cue_id='other')]):
            with self.subTest(rows=rows):
                self.reject(dict(evidence, ranges=rows))

    def test_other_manifest_or_timing_epoch_rejected(self):
        _, evidence, _ = self.fixture()
        self.reject(dict(evidence, cue_manifest_sha256='0' * 64))
        changed = deepcopy(evidence)
        changed['ranges'][0]['draft'] = [21, 30]
        self.reject(changed)

    def test_out_of_movie_or_noninteger_extents_rejected(self):
        _, evidence, _ = self.fixture()
        for extent in ([-1, 32], [18, 101], [True, 32], [18, 32.5], [33, 32]):
            changed = deepcopy(evidence)
            changed['ranges'][0]['positive_extent'] = extent
            self.reject(changed)

    def test_extension_cannot_hide_another_cue(self):
        _, evidence, _ = self.fixture(two=True)
        evidence['ranges'][0]['positive_extent'] = [18, 40]
        self.reject(evidence)

    def test_approved_data_cannot_be_overridden(self):
        original, evidence, _ = self.fixture()
        original['timing_approved'] = True
        self.manifest.write_text(json.dumps(original), encoding='utf-8')
        evidence['cue_manifest_sha256'] = sha(self.manifest.read_bytes())
        self.reject(evidence)

    def test_baseline_corruption_rejected(self):
        _, evidence, data = self.fixture()
        changed = bytearray(data)
        changed[-1] ^= 1
        (self.source / 'movie-cues.bin').write_bytes(changed)
        self.reject(evidence)

    def test_existing_output_is_preserved(self):
        self.fixture()
        self.output.mkdir()
        sentinel = self.output / 'user-edit.txt'
        sentinel.write_text('keep', encoding='utf-8')
        with self.assertRaises(FileExistsError):
            extend(self.manifest, self.evidence, self.output)
        self.assertEqual(sentinel.read_text(encoding='utf-8'), 'keep')


if __name__ == '__main__':
    unittest.main()
