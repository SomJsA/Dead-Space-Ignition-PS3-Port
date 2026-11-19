"""Regression coverage for false-positive 4K/120 research acceptance."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("target", ROOT / "scripts/evaluate-120hz-target.py")
target = importlib.util.module_from_spec(spec)
spec.loader.exec_module(target)


class AcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Preserve fixtures and all results inside artifacts; no recursive cleanup.
        cls.folder = Path(tempfile.mkdtemp(prefix="target-evaluation-", dir=ROOT / "artifacts"))
        cls.exe = cls.folder / "fixture.exe"
        cls.pdb = cls.folder / "fixture.pdb"
        cls.exe.write_bytes(b"synthetic identity fixture, not an executable")
        cls.pdb.write_bytes(b"synthetic PDB identity fixture")
        cls.log = cls.folder / "native.stderr.log"
        cls.log.write_text("[NATIVE-RES] guest=1280x720 output=3840x2160 scale=3 window=1280x720 mode=windowed geometry_rasterization=1\n")

    def scene(self):
        return {
            "seconds": 60,
            "session": {"max_fps": 120, "executable": str(self.exe),
                        "executable_sha256": hashlib.sha256(self.exe.read_bytes()).hexdigest(),
                        "pdb_sha256": hashlib.sha256(self.pdb.read_bytes()).hexdigest(),
                        "stderr": str(self.log), "observed_gameplay_asset": "hack_1_5.crack"},
            "frame_gap_samples": [{"gap_ms": 1000 / 120, "native_qpc_seconds": 500 + i / 120, "speed": 1}
                                  for i in range(7200)],
        }

    def test_consistent_present_cadence_is_not_unique_frame_proof(self):
        result = target.evaluate(self.scene(), 60)
        self.assertIn(result["level"], ("ready", "strict"))
        self.assertFalse(result["unique_game_frames_proven"])
        self.assertFalse(result["goal_complete"])

    def test_720p_with_4k_environment_label_is_rejected(self):
        log = self.folder / "720p.stderr.log"
        log.write_text("[NATIVE-RES] guest=1280x720 output=1280x720 scale=1 geometry_rasterization=1\n")
        scene = self.scene()
        scene["session"].update(stderr=str(log), flags={"D3D12_IGNITION_SCALE": "3"})
        result = target.evaluate(scene, 60)
        self.assertEqual(result["level"], "fail")
        self.assertFalse(result["checks"]["native_4k_verified"])

    def test_missing_render_log_does_not_assume_4k(self):
        scene = self.scene()
        scene["session"]["stderr"] = str(self.folder / "absent.log")
        self.assertEqual(target.evaluate(scene, 60)["level"], "fail")

    def test_mismatched_binary_or_pdb_is_rejected(self):
        for key in ("executable_sha256", "pdb_sha256"):
            scene = self.scene()
            scene["session"][key] = "0" * 64
            self.assertFalse(target.evaluate(scene, 60)["checks"]["binary_and_pdb_identity"])

    def test_requested_sixty_seconds_with_ten_seconds_of_data_is_rejected(self):
        scene = self.scene()
        scene["frame_gap_samples"] = scene["frame_gap_samples"][:1200]
        self.assertFalse(target.evaluate(scene, 60)["checks"]["duration"])

    def test_missing_or_fractional_speed_does_not_round_to_one(self):
        for speed in (None, 1.5, "1", True):
            scene = self.scene()
            scene["frame_gap_samples"][100]["speed"] = speed
            self.assertFalse(target.evaluate(scene, 60)["checks"]["guest_1x"])

    def test_timestamp_and_gap_disagreement_is_rejected(self):
        scene = self.scene()
        for row in scene["frame_gap_samples"]:
            row["native_qpc_seconds"] *= 2
        self.assertFalse(target.evaluate(scene, 60)["checks"]["duration_consistent"])

    def test_invalid_intervals_and_timestamps_fail_closed(self):
        for field, value in (("gap_ms", 0), ("gap_ms", float("nan")), ("native_qpc_seconds", float("inf"))):
            scene = self.scene()
            scene["frame_gap_samples"][100][field] = value
            with self.assertRaises(ValueError):
                target.evaluate(scene, 60)
        scene = self.scene()
        scene["frame_gap_samples"][100]["native_qpc_seconds"] = scene["frame_gap_samples"][99]["native_qpc_seconds"]
        with self.assertRaises(ValueError):
            target.evaluate(scene, 60)


if __name__ == "__main__":
    unittest.main(verbosity=2)
