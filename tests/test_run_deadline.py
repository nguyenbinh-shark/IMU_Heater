"""Exercise wall-clock shutdown during both heating and idle preconditioning."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DeadlineTests(unittest.TestCase):
    def test_deadline_unwinds_heating_and_idle(self):
        for precondition in (False, True):
            with self.subTest(precondition=precondition), tempfile.TemporaryDirectory() as tmp:
                plan = {"name": "deadline", "runs": [{"id": "heat", "mode": "OPEN",
                        "duration_s": 1000, "events": [[0, "DUTY 0.01"]]}]}
                if precondition:
                    plan["precondition"] = {"cooldown": True, "tol_K": .3,
                        "slope_K_per_min": .05, "stable_window_s": 600, "max_wait_s": 3600}
                path = Path(tmp) / "plan.json"
                path.write_text(json.dumps(plan), encoding="utf-8")
                stop = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=4)).isoformat()
                result = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "bench/run_plan.py"),
                    str(path), "--fake", "--speed", "10", "--yes", "--room", "26",
                    "--out", tmp, "--stop-at", stop], capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("Scheduled deadline reached", result.stdout)
                shutdown = json.loads(result.stdout.split("FINAL_OFF ")[-1].strip())
                self.assertTrue(shutdown["verified_off"], shutdown)
                self.assertEqual(shutdown["state"]["duty_cnt"], 0)
                self.assertEqual(shutdown["state"]["fan_pm"], 0)
                metas = list(Path(tmp).glob("*/*/meta.json"))
                if not precondition:
                    self.assertEqual(len(metas), 1)
                    self.assertEqual(json.loads(metas[0].read_text())["status"],
                                     "interrupted (scheduled deadline)")


if __name__ == "__main__":
    unittest.main()
