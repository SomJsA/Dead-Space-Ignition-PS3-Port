"""Check prototype isolation and the default reference invocation."""
from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent.parent
loader=importlib.util.spec_from_file_location('rz_prototype',Path(__file__).with_name('prototype-geometry-rz-leaf.py'))
prototype=importlib.util.module_from_spec(loader);loader.loader.exec_module(prototype)
SOURCE=ROOT/'port/ds-ignition/spu/lifted/spujob_21C3442AD039099A_56320/spu_recomp.c'
MANIFEST=ROOT/'port/ds-ignition/geometry-leaf-registers.json'

class PrototypeTests(unittest.TestCase):
    def test_isolated_copy_preserves_reference_and_default(self):
        originals=[SOURCE.read_bytes(),SOURCE.with_suffix('.h').read_bytes()]
        with tempfile.TemporaryDirectory() as work,redirect_stdout(io.StringIO()):
            out=Path(work)/'generated'
            result=prototype.prototype(SOURCE,MANIFEST,out)
            text=(out/'spu_recomp.c').read_text()
            self.assertIn('#else\n#define DSIGN_RZ_LEAF_INVOKE dsign_geometry_leaf_reference\n#endif',text)
            self.assertEqual(text.count('DSIGN_RZ_LEAF_INVOKE(ctx);'),2)
            self.assertEqual(result['rz_leaf_prototype']['float_replacements'],dict(fa=0,fs=0,fm=10,fma=28,fms=0,fnms=1))
            self.assertEqual(result['generated_sha256'],hashlib.sha256((out/'spu_recomp.c').read_bytes()).hexdigest())
            # The original generator's full reference body must survive byte-for-byte in text.
            native=SOURCE.read_text();sig='void '+result['manifest']['function']+'(spu_context* ctx) {'
            i=native.index(sig);end=native.index('\nvoid ',i+len(sig))
            reference=native[i:end].replace(sig,'void dsign_geometry_leaf_reference(spu_context* ctx) {',1)
            self.assertEqual(text.count(reference),1)
            before=(out/'spu_recomp.c').read_bytes()
            with self.assertRaises(FileExistsError):prototype.prototype(SOURCE,MANIFEST,out)
            self.assertEqual((out/'spu_recomp.c').read_bytes(),before)
        self.assertEqual(originals,[SOURCE.read_bytes(),SOURCE.with_suffix('.h').read_bytes()])

    def test_cmake_regeneration_is_identical_and_preserves_modified_output(self):
        with tempfile.TemporaryDirectory() as work,redirect_stdout(io.StringIO()):
            out=Path(work)/'generated'
            prototype.prototype(SOURCE,MANIFEST,out)
            before=(out/'spu_recomp.c').read_bytes()
            prototype.prototype(SOURCE,MANIFEST,out,regenerate=True)
            self.assertEqual((out/'spu_recomp.c').read_bytes(),before)
            changed=before+b'\n/* preserve local edit */\n'
            (out/'spu_recomp.c').write_bytes(changed)
            with self.assertRaises(ValueError):prototype.prototype(SOURCE,MANIFEST,out,regenerate=True)
            self.assertEqual((out/'spu_recomp.c').read_bytes(),changed)

if __name__=='__main__':unittest.main()
