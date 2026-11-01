"""Embargo/block and manuscript integration checks; no experiment data or SWD."""
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "paper/generated"))
import complete_e3a as completion
import refresh_e3a as refresh


class CompletionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.session = Path(self.temporary.name)
        (self.session / "session.json").write_text(json.dumps({"plan": {"repeats": 5}}))

    def add_meta(self, cfg, block, attempt="", status="ok", precondition=True):
        path = self.session / f"{block:02d}_{cfg}_r{block}{attempt}"
        path.mkdir(exist_ok=True)
        (path / "meta.json").write_text(json.dumps({
            "run": {"id": cfg}, "status": status, "precondition_met": precondition,
        }))

    def fill(self):
        for cfg, _, _ in refresh.FAMILIES:
            for block in range(5):
                self.add_meta(cfg, block)

    def test_incomplete_session_does_not_read_telemetry_or_calculate_endpoints(self):
        self.add_meta("PI", 0)
        with patch.object(sys, "argv", ["refresh_e3a.py", str(self.session)]), \
                patch.object(refresh, "load_run") as load, \
                patch.object(refresh, "run_metrics") as metrics:
            with self.assertRaisesRegex(ValueError, "metadata incomplete"):
                refresh.main()
            load.assert_not_called()
            metrics.assert_not_called()

    def test_five_distinct_blocks_are_required(self):
        self.fill()
        self.assertEqual(refresh.completed_blocks(self.session), 5)
        self.add_meta("PI", 0, "_a2")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            refresh.completed_blocks(self.session)

    def test_failed_attempt_retained_and_false_precondition_not_excluded(self):
        self.fill()
        self.add_meta("PI", 0, "_a2", "host error")
        self.add_meta("HACpure", 1, precondition=False)
        self.assertEqual(refresh.completed_blocks(self.session), 5)
        self.assertEqual(refresh.exclusion({"status": "ok", "c_max_gap_s": 2.0}), "")
        self.assertTrue(refresh.exclusion({"status": "ok", "c_max_gap_s": 2.01}))

    def test_thermal_telemetry_remains_unread_if_a_block_is_missing(self):
        self.fill()
        for path in self.session.glob("*_PI_r4/meta.json"):
            meta = json.loads(path.read_text())
            meta["status"] = "host error"
            path.write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError, "missing"):
            refresh.completed_blocks(self.session)

    def test_integration_preserves_e4_and_leaves_e3b_e3c_pending(self):
        original = (ROOT / "paper/sections/06_results.tex").read_text(encoding="utf-8")
        revised = completion.integrate_text(original)
        self.assertIn(r"\input{generated/tab_e3a_paired}", revised)
        self.assertIn(r"\input{generated/e3a_macros}", revised)
        self.assertNotIn(r"\label{tab:hardwarepending}", revised)
        self.assertIn(r"E3b remains \TBD{unmeasured}", revised)
        self.assertIn(r"\TBD{Unmeasured: matched onboard and host runs.}", revised)
        e4 = original[original.rfind(r"\begin{figure}[htbp]"):]
        self.assertTrue(revised.endswith(e4))
        self.assertFalse(re.search(r"(?<![\w/])\d+\.\d+", revised))
        with self.assertRaisesRegex(ValueError, "already integrated"):
            completion.integrate_text(revised)

    def test_todo_keeps_other_experiments_open(self):
        revised = completion.update_todo((ROOT / "paper/TODO.md").read_text(encoding="utf-8"))
        self.assertIn("- [x] Run randomized repeated E3a", revised)
        self.assertIn("- [x] Measure actual C-controller updates", revised)
        for experiment in ("E3b", "E3c"):
            self.assertIn(f"- [ ] Run {experiment}", revised)
        self.assertIn("- [ ] Complete stationary E4", revised)

    def test_c_gap_is_checked_from_timestamps_before_temperature_analysis(self):
        self.add_meta("PI", 0)
        path = next(self.session.glob("*/meta.json"))
        meta = json.loads(path.read_text())
        meta["run"]["duration_s"] = 900
        path.write_text(json.dumps(meta))
        (path.parent / "C.csv").write_text("t_ms\n0\n1280\n4000\n")
        with self.assertRaisesRegex(ValueError, "C-line gap 2.72"):
            refresh.timestamp_quality_gate(self.session)
        (path.parent / "C.csv").write_text("t_ms\n0\n1280\n2560\n")
        refresh.timestamp_quality_gate(self.session)


if __name__ == "__main__":
    unittest.main()
