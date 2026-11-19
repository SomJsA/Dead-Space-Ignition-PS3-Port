"""Check clock/identity guards and analytical CPU accounting, without a game."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("thread_timeline", Path(__file__).with_name("analyze-thread-timeline.py"))
timeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(timeline)


class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ignition-timeline-")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.measure = self.folder / "measure.json"
        self.thread = self.folder / "thread.json"
        self.csv = self.folder / "samples.csv"
        identity = {"pid": 123, "stamp": "clock-fixture", "executable_sha256": "fixture"}
        self.measure.write_text(json.dumps({"clock_start_ticks": 500, "clock_frequency": 1000,
                                           "session": identity, "samples": [
                                               {"elapsed": t, "presents": 30, "speed": 1}
                                               for t in (.5, 1.5, 2.5)]}), encoding="utf-8")
        self.thread_data = {"session": identity, "sampling": {
            "tid": 456, "timestamp_frequency": 1000, "timeline_file": str(self.csv),
            "samples": 7, "cpu_time_query_failures": 0}}
        self.write_thread()
        # This thread earns one quarter of a CPU second per wall second.
        # Its lifetime CPU counter starts at ten seconds, not zero.
        self.rows = [(tick, 100_000_000 + tick * 2500) for tick in range(0, 3001, 500)]
        self.write_csv()

    def write_thread(self):
        self.thread.write_text(json.dumps(self.thread_data), encoding="utf-8")

    def write_csv(self):
        self.csv.write_text("timestamp_ticks,thread_cpu_100ns,rva,external_caller_rva,module\n" +
                            "".join(f"{t},{cpu},0,10,ntdll.dll\n" for t, cpu in self.rows), encoding="utf-8")

    def test_cumulative_cpu_offset_and_common_clock(self):
        result = timeline.analyze(self.measure, [self.thread])
        self.assertEqual(len(result["bins"]), 3)
        for row in result["bins"]:
            self.assertAlmostEqual(row["threads"][0]["cpu_cores"], .25)
        self.assertTrue(result["bins"][0]["first_interval_partial"])
        self.assertFalse(result["bins"][1]["first_interval_partial"])

    def test_other_process_identity_is_rejected(self):
        self.thread_data["session"]["pid"] = 999
        self.write_thread()
        with self.assertRaisesRegex(ValueError, "identity"):
            timeline.analyze(self.measure, [self.thread])

    def test_cpu_only_scope_and_counters(self):
        self.thread_data["sampling"]["mode"] = "cpu-only-no-suspend"
        self.write_thread()
        result = timeline.analyze(self.measure, [self.thread])
        self.assertEqual(result["threads"][0]["mode"], "cpu-only-no-suspend")
        self.assertTrue(any("do not suspend" in line for line in result["limitations"]))
        for row in result["bins"]:
            self.assertAlmostEqual(row["threads"][0]["cpu_cores"], .25)

    def test_decreasing_cpu_counter_is_rejected(self):
        self.rows[-1] = (3000, 1)
        self.write_csv()
        with self.assertRaisesRegex(ValueError, "cumulative"):
            timeline.analyze(self.measure, [self.thread])

    def test_missing_late_coverage_is_unknown(self):
        self.rows = self.rows[:-1]
        self.thread_data["sampling"]["samples"] -= 1
        self.write_thread()
        self.write_csv()
        result = timeline.analyze(self.measure, [self.thread])
        self.assertIsNone(result["bins"][-1]["threads"][0]["cpu_cores"])


if __name__ == "__main__":
    unittest.main()
