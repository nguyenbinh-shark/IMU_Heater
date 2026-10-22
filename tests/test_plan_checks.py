"""run_plan.py preflight checks for the real board: open-loop duty against the
60 degC trip, and controller parameters still tuned on the assumed plant."""
import glob
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bench"))
import run_plan  # noqa: E402


def open_run(duty):
    return {"id": f"open_{duty}", "mode": "OPEN", "duration_s": 60, "events": [[5, f"DUTY {duty}"]]}


class PlanCheckTests(unittest.TestCase):
    def test_shipped_open_loop_plans_pass(self):
        for path in glob.glob(os.path.join(ROOT, "bench", "plans", "*.json")):
            with self.subTest(plan=os.path.basename(path)), open(path, encoding="utf-8") as f:
                run_plan.check_open_loop(json.load(f))

    def test_duty_near_trip_is_refused(self):
        run_plan.check_open_loop({"runs": [open_run(0.02)]})   # ~53 degC
        for duty in (0.025, 0.035, 0.05):
            with self.subTest(duty=duty), self.assertRaisesRegex(SystemExit, f"open_{duty}"):
                run_plan.check_open_loop({"runs": [open_run(0.01), open_run(duty)]})

    def check_tuning_with(self, meta, plan, allow=False):
        with tempfile.TemporaryDirectory() as temp:
            path = os.path.join(temp, "tuned_params.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"meta": meta, "controllers": {}}, f)
            with patch.object(run_plan, "TUNED", path):
                run_plan.check_tuning(plan, allow)

    def test_assumed_tuning_is_refused_unless_allowed(self):
        plan = {"runs": [{"id": "PI+FF", "mode": "CTRL", "tuned": "PI+FF"}]}
        for meta in ({}, {"plant_source": "assumed defaults"}):
            with self.subTest(meta=meta), self.assertRaisesRegex(SystemExit, "ASSUMED"):
                self.check_tuning_with(meta, plan)
        self.check_tuning_with({}, plan, allow=True)
        self.check_tuning_with({"plant_source": "../data/identified/identified_params.json"}, plan)
        self.check_tuning_with({}, {"runs": [open_run(0.01)]})


if __name__ == "__main__":
    unittest.main()
