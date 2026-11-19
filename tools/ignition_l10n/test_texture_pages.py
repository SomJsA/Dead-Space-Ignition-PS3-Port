"""Encoded-page edits must not corrupt atlas metadata or adjacent payloads."""
import json
from pathlib import Path
import struct
import tempfile
import unittest

try:
    from .formats import Bundle, build_fonts, build_images, make_chunk
    from .texture_pages import export_pages, import_pages, read_bundle
except ImportError:
    from formats import Bundle, build_fonts, build_images, make_chunk
    from texture_pages import export_pages, import_pages, read_bundle


def fixture(path: Path, raw=False, overlap=False):
    textures = []
    pixels = b''
    for fmt in (0xc6, 0xc7, 0xc8, 0xc7):
        gcm = bytes((fmt, 1, 2, 0)) + bytes.fromhex('0000aae4')
        gcm += struct.pack('>HHHHII', 4, 4, 1, 0, 0, 0)
        textures.append({'offset': len(pixels), 'gcm': gcm})
        pixels += bytes([len(textures)]) * (8 if fmt == 0xc6 else 16)
    if overlap:
        textures[1]['offset'] = 0
    frames = [{'key': 101 + i, 'texture': i,
               'points': struct.pack('>8f', 0, 0, 3, 0, 0, 3, 3, 3)} for i in range(4)]
    ptex, image_relo = build_images(b'', frames, textures)
    seed = make_chunk(b'FONT', bytes(12))
    desc = struct.pack('>I', 0x12345678) + bytes(28)
    font, font_relo = build_fonts(seed, [{'descriptor': desc, 'glyphs': [(104, 65, *([0] * 9))], 'kerning': b''}])
    ptex += font + make_chunk(b'TEXT', b'native text metadata\0')
    relo = image_relo + font_relo
    if raw:
        path.write_bytes(ptex)
        path.with_suffix('.rel').write_bytes(relo)
        path.with_suffix('.gpu').write_bytes(pixels)
    else:
        header = [0] * 18
        for index in (0, 3, 6, 9):
            header[index] = 72
        encoded = Bundle(b'', tuple(header), b'', b'', b'').encode(ptex, relo, pixels)
        path.write_bytes(encoded)


class TexturePageImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.native = self.root / 'native'
        self.native.mkdir()
        self.source = self.native / 'screen_en.stz'
        fixture(self.source)

    def export(self):
        return export_pages(self.source, self.root / 'dds')

    def test_all_three_formats_noop_is_byte_identical_and_font_page_is_excluded(self):
        exported = self.export()
        self.assertEqual([p['fourcc'] for p in exported['pages']], ['DXT1', 'DXT3', 'DXT5'])
        report = import_pages(self.root / 'dds/manifest.json', self.root / 'out')
        self.assertEqual(report['changed_texture_indices'], [])
        self.assertEqual(Path(report['output']).read_bytes(), self.source.read_bytes())

    def test_edit_changes_only_selected_encoded_page_and_all_metadata_survives(self):
        self.export()
        dds = self.root / 'dds/page-001.dds'
        data = bytearray(dds.read_bytes())
        data[128 + 7] ^= 0x40
        dds.write_bytes(data)
        before = read_bundle(self.source)
        report = import_pages(self.root / 'dds/manifest.json', self.root / 'out')
        after = read_bundle(Path(report['output']))
        self.assertEqual(report['changed_texture_indices'], [1])
        self.assertEqual((before.ptex, before.relo), (after.ptex, after.relo))
        self.assertEqual([i for i, (a, b) in enumerate(zip(before.texture, after.texture)) if a != b], [15])
        self.assertFalse(report['pixel_translation_performed'])

    def test_wrong_dds_shape_format_mips_caps_and_length_are_rejected_before_output(self):
        self.export()
        dds = self.root / 'dds/page-000.dds'
        original = dds.read_bytes()
        for word, value in ((3, 8), (20, int.from_bytes(b'DXT5', 'little')), (6, 2), (27, 0x200)):
            with self.subTest(word=word):
                data = bytearray(original)
                struct.pack_into('<I', data, 4 + 4 * word, value)
                dds.write_bytes(data)
                with self.assertRaises(ValueError):
                    import_pages(self.root / 'dds/manifest.json', self.root / 'out')
                self.assertFalse((self.root / 'out').exists())
        for data in (original[:-1], original + b'\0'):
            dds.write_bytes(data)
            with self.assertRaises(ValueError):
                import_pages(self.root / 'dds/manifest.json', self.root / 'out')

    def test_manifest_identity_and_native_source_drift_are_rejected(self):
        self.export()
        manifest = self.root / 'dds/manifest.json'
        original = manifest.read_text(encoding='utf-8')
        info = json.loads(original)
        info['pages'][0]['frame_keys'] = ['00000000']
        manifest.write_text(json.dumps(info), encoding='utf-8')
        with self.assertRaises(ValueError):
            import_pages(manifest, self.root / 'out')
        manifest.write_text(original, encoding='utf-8')
        self.source.write_bytes(self.source.read_bytes() + b'\0')
        with self.assertRaises(ValueError):
            import_pages(manifest, self.root / 'out')

    def test_font_page_and_overlapping_native_page_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Font atlas'):
            export_pages(self.source, self.root / 'font', [3])
        other = self.native / 'overlap_en.stz'
        fixture(other, overlap=True)
        with self.assertRaisesRegex(ValueError, 'overlap'):
            export_pages(other, self.root / 'overlap', [0])

    def test_raw_companions_roundtrip_and_gpu_drift_are_detected(self):
        source = self.native / 'paassets.dat'
        fixture(source, raw=True)
        export_pages(source, self.root / 'raw-dds')
        report = import_pages(self.root / 'raw-dds/manifest.json', self.root / 'raw-out')
        for ext in ('.dat', '.rel', '.gpu'):
            self.assertEqual(source.with_suffix(ext).read_bytes(), Path(report['output']).with_suffix(ext).read_bytes())
        source.with_suffix('.gpu').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'companion'):
            import_pages(self.root / 'raw-dds/manifest.json', self.root / 'bad-out')

    def test_existing_evidence_and_source_directories_are_preserved(self):
        self.export()
        with self.assertRaises(FileExistsError):
            self.export()
        with self.assertRaises(ValueError):
            export_pages(self.source, self.native / 'new-dds')
        import_pages(self.root / 'dds/manifest.json', self.root / 'out')
        with self.assertRaises(FileExistsError):
            import_pages(self.root / 'dds/manifest.json', self.root / 'out')


if __name__ == '__main__':
    unittest.main()
