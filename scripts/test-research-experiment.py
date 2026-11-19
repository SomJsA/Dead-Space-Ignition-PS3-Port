"""Black-box checks for experiment logging, failure preservation and freezing."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
RECORDER = ROOT / "scripts/research-experiment.py"


class RecorderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.name = "recorder-selftest-" + uuid.uuid4().hex[:12]
        cls.inputs = ROOT / "artifacts" / (cls.name + "-inputs")
        cls.inputs.mkdir()
        cls.source = cls.inputs / "mutable-source.c"
        cls.source.write_text("initial source\n")
        cls.bundle = ROOT / "artifacts/performance-research" / cls.name
        result = cls.invoke("begin", cls.name, "--hypothesis", "Recorder preserves raw failures without A/B",
                            "--source", str(cls.source))
        if result.returncode:
            raise RuntimeError(result.stderr)

    @staticmethod
    def invoke(*args):
        return subprocess.run([sys.executable, str(RECORDER), *args], cwd=ROOT,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")

    def run_record(self, name, code, *extra, kind="correctness"):
        result = self.invoke("run", self.name, "--label", name, "--kind", kind, "--",
                             sys.executable, "-c", code, *extra)
        folder = self.bundle / "runs" / name
        return result, folder, json.loads((folder / "result.json").read_text(encoding="utf-8"))

    def test_raw_bytes_and_nonzero_exit_are_preserved(self):
        literal = '$(do-not-execute) `literal` & spaces'
        code = "import sys;sys.stdout.buffer.write(b'out\\x00\\xff'+sys.argv[1].encode());sys.stderr.buffer.write(b'err\\x00\\xfe');sys.exit(7)"
        process, folder, result = self.run_record("failed-command", code, literal)
        self.assertEqual(process.returncode, 7, process.stderr)
        self.assertEqual((folder / "stdout.log").read_bytes(), b"out\x00\xff" + literal.encode())
        self.assertEqual((folder / "stderr.log").read_bytes(), b"err\x00\xfe")
        self.assertEqual(result["state"], "command_failed")
        self.assertFalse(result["performance_validated"])
        self.assertEqual(result["logs"]["stdout.log"]["sha256"], hashlib.sha256((folder / "stdout.log").read_bytes()).hexdigest())

    def test_success_never_promotes_unmeasured_performance(self):
        process, folder, result = self.run_record("correctness-only", "print('oracle PASS')")
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(result["state"], "correctness_passed_performance_pending")
        self.assertFalse(result["performance_validated"])
        self.assertEqual(result["host"]["idle_screen"], "insufficient")
        self.assertTrue((folder / "source-before/project-tracked-diff.txt").exists())
        self.assertTrue((folder / "source-after/sdk-tracked-diff.txt").exists())

    def test_frozen_files_do_not_follow_later_rebuilds(self):
        exe = self.inputs / "identity.exe"
        pdb = exe.with_suffix(".pdb")
        exe.write_bytes(b"old executable identity fixture")
        pdb.write_bytes(b"old PDB identity fixture")
        process = self.invoke("freeze", self.name, "--role", "candidate", "--executable", str(exe))
        self.assertEqual(process.returncode, 0, process.stderr)
        identity = json.loads((self.bundle / "candidate/identity.json").read_text(encoding="utf-8"))
        frozen = ROOT / identity["files"]["executable"]["frozen"]
        exe.write_bytes(b"new build")
        self.assertEqual(frozen.read_bytes(), b"old executable identity fixture")
        self.assertEqual(hashlib.sha256(frozen.read_bytes()).hexdigest(), identity["files"]["executable"]["sha256"])
        self.assertTrue(identity["pdb_present"])

    def test_reusing_run_label_preserves_prior_results(self):
        process, folder, _ = self.run_record("no-overwrite", "print('first evidence')")
        self.assertEqual(process.returncode, 0, process.stderr)
        before = (folder / "result.json").read_bytes()
        process = self.invoke("run", self.name, "--label", "no-overwrite", "--kind", "analysis", "--",
                              sys.executable, "-c", "raise RuntimeError('must not run')")
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual((folder / "result.json").read_bytes(), before)

    def test_missing_program_is_also_recorded(self):
        process = self.invoke("run", self.name, "--label", "launch-failure", "--kind", "analysis", "--",
                              str(self.inputs / "does-not-exist.exe"))
        self.assertEqual(process.returncode, 127, process.stderr)
        result = json.loads((self.bundle / "runs/launch-failure/result.json").read_text(encoding="utf-8"))
        self.assertEqual(result["state"], "command_failed")
        self.assertIn("launch_error", result["host"])

    def test_changing_source_during_a_command_is_flagged(self):
        code = "from pathlib import Path;import sys;Path(sys.argv[1]).write_text('changed while running\\n')"
        process, _, result = self.run_record("source-drift", code, str(self.source))
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertTrue(result["selected_source_changed_during_command"])
        self.assertEqual(result["state"], "source_changed_during_command")


if __name__ == "__main__":
    unittest.main(verbosity=2)
