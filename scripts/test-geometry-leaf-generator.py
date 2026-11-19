"""Guard the generated-leaf experiment against drift and accidental overwrites."""
from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
loader = importlib.util.spec_from_file_location('leaf_generator', Path(__file__).with_name('generate-geometry-leaf.py'))
generator = importlib.util.module_from_spec(loader); loader.loader.exec_module(generator)

class LeafGenerationTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory(prefix='ignition-leaf-generator-')
        self.base = Path(self.work.name)
        self.source = self.base/'seed/spu_recomp.c'; self.source.parent.mkdir()
        original = ROOT/'port/ds-ignition/spu/lifted/spujob_21C3442AD039099A_56320/spu_recomp.c'
        shutil.copyfile(original, self.source); shutil.copyfile(original.with_suffix('.h'), self.source.with_suffix('.h'))
        self.manifest = self.base/'manifest.json'
        self.manifest.write_bytes((ROOT/'port/ds-ignition/geometry-leaf-registers.json').read_bytes())

    def tearDown(self):
        self.work.cleanup()

    def run_generator(self, output):
        with redirect_stdout(io.StringIO()):
            return generator.generate(self.source, self.manifest, output)

    def test_valid_vector_copy_leaves_both_original_files_unchanged(self):
        before = [p.read_bytes() for p in (self.source, self.source.with_suffix('.h'))]
        report = self.run_generator(self.base/'generated')
        self.assertEqual(before, [p.read_bytes() for p in (self.source, self.source.with_suffix('.h'))])
        self.assertEqual(report['cached_registers'], list(range(2,80)))
        self.assertEqual(report['architectural_exits_published'], 6)
        self.assertEqual(report['generated_sha256'], hashlib.sha256((self.base/'generated/spu_recomp.c').read_bytes()).hexdigest())

    def test_native_source_or_header_drift_is_rejected_before_output(self):
        for path in (self.source, self.source.with_suffix('.h')):
            original = path.read_bytes(); path.write_bytes(original+b'\n/* drift */')
            with self.assertRaises(ValueError): self.run_generator(self.base/'bad')
            self.assertFalse((self.base/'bad').exists()); path.write_bytes(original)

    def test_original_module_and_unrelated_output_cannot_be_overwritten(self):
        with self.assertRaises(FileExistsError): self.run_generator(self.source.parent)
        output = self.base/'other'; output.mkdir(); target=output/'spu_recomp.c'; target.write_text('unrelated code')
        with self.assertRaises(FileExistsError): self.run_generator(output)
        self.assertEqual(target.read_text(), 'unrelated code')

    def test_duplicate_or_nonexistent_cached_registers_are_rejected(self):
        spec=json.loads(self.manifest.read_text())
        for registers in ([26,26],[0],[128]):
            changed=dict(spec,cache_registers=registers); self.manifest.write_text(json.dumps(changed))
            with self.assertRaises(ValueError): self.run_generator(self.base/'bad-registers')

if __name__ == '__main__':
    unittest.main()
