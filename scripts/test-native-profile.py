"""Regression checks against fresh profiles produced by the actual game."""
import hashlib
import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("native_defaults", Path(__file__).with_name("initialize-native-profile.py"))
defaults = importlib.util.module_from_spec(spec)
spec.loader.exec_module(defaults)


class NativeDefaults(unittest.TestCase):
    def test_matches_game_saved_defaults(self):
        self.assertEqual(hashlib.sha256(defaults.default_profile()).hexdigest(),
                         "3f0f301818c76f28b630040978b52c22d0fad0f78e8456ac14b6d5e83c4815cf")
        self.assertEqual(hashlib.sha256(defaults.default_sfo()).hexdigest(),
                         "37463915e0e79b7affd6f06fec841a5f601aee1ec7f3e590ef9eca6032e07211")

    def test_native_checksums_and_subtitles(self):
        data = defaults.default_profile()
        total, version, payload, size = struct.unpack_from(">4I", data)
        self.assertEqual((len(data), version, size, data[23]), (2048, 19, 500, 1))
        self.assertEqual(sum(struct.unpack_from(">125I", data, 16)) & 0xffffffff, payload)
        self.assertEqual(sum(struct.unpack_from(">128I", data, 4)) & 0xffffffff, total)

    def test_initializes_empty_folder_and_preserves_user_save(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            destination = root / defaults.SAVE
            destination.mkdir(parents=True)
            self.assertTrue(defaults.initialize(root)["initialized"])
            profile = destination / "PROFILE.DAT"
            profile.write_bytes(b"existing user progress and settings")
            self.assertFalse(defaults.initialize(root)["initialized"])
            self.assertEqual(profile.read_bytes(), b"existing user progress and settings")

    def test_preserves_partial_save(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            destination = root / defaults.SAVE
            destination.mkdir(parents=True)
            (destination / "PARAM.SFO").write_bytes(b"partial native write")
            self.assertFalse(defaults.initialize(root)["initialized"])
            self.assertEqual(list(p.name for p in destination.iterdir()), ["PARAM.SFO"])


if __name__ == "__main__":
    unittest.main()
