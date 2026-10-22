"""End-to-end check of the bench scripts against bench/fake_rig.py:
run_plan.py executes a short plan, then analyze_runs.py reads it back.

    python tests/test_bench_fake.py      (or: pytest tests)
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = os.path.join(ROOT, "bench")

PLAN = {
    "name": "T_smoke", "expect_vbat": 24.0, "repeats": 1,
    "precondition": {"cooldown": True, "tol_K": 0.3, "slope_K_per_min": 0.05,
                     "stable_window_s": 60, "max_wait_s": 1800, "settle_after_fan_s": 30},
    "runs": [
        {"id": "open", "mode": "OPEN", "duration_s": 300, "events": [[10, "DUTY 0.03"]]},
        {"id": "HAC+FF", "mode": "CTRL", "tuned": "HAC+FF", "sp": 40.0, "duration_s": 700,
         "events": [[500, "FAN 0.6"], [600, "FAN 0"]]},
        {"id": "HAC+FF_pc", "mode": "EXT", "tuned": "HAC+FF", "sp": 40.0, "duration_s": 300},
    ],
}


def test_plan_runs_and_analyzes():
    with tempfile.TemporaryDirectory() as tmp:
        plan_path = os.path.join(tmp, "plan.json")
        with open(plan_path, "w", encoding="utf-8") as f:
            json.dump(PLAN, f)
        subprocess.run([sys.executable, "run_plan.py", plan_path, "--fake", "--speed", "1000",
                        "--yes", "--out", tmp], cwd=BENCH, check=True, timeout=600)
        session = [d for d in os.listdir(tmp) if d.endswith("_FAKE")][0]
        sdir = os.path.join(tmp, session)
        runs = sorted(d for d in os.listdir(sdir) if os.path.isdir(os.path.join(sdir, d)))
        assert len(runs) == 3, runs
        for r in runs:
            with open(os.path.join(sdir, r, "meta.json"), encoding="utf-8") as f:
                assert json.load(f)["status"] == "ok", r
        subprocess.run([sys.executable, "analyze_runs.py", sdir, "--r-heater", "28.8"],
                       cwd=BENCH, check=True, timeout=120)
        import pandas as pd
        df = pd.read_csv(os.path.join(sdir, "runs_metrics.csv"))
        hac = df[df["id"] == "HAC+FF"].iloc[0]
        assert hac["settle_s"] < 200 and abs(hac["ss_mean_K"]) < 0.1, hac.to_dict()
        pc = df[df["id"] == "HAC+FF_pc"].iloc[0]
        assert pc["settle_s"] < 200, pc.to_dict()


if __name__ == "__main__":
    test_plan_runs_and_analyzes()
    print("OK: fake-rig plan ran and analyzed")
