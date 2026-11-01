"""Read-only audit of the 12 runs already published in paper_v2's saved snapshot.

Do not read temperature outcomes from additional/ongoing E3a runs.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "bench"), str(ROOT / "sim")]
from data import load_run
from analyze_runs import run_metrics

spec = importlib.util.spec_from_file_location("paper_v2_generator", ROOT / "paper_v2/analysis/make_all.py")
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)
session = ROOT / "data/20261023_134657_E3a_4fam_noFF_24V"
saved = pd.read_csv(ROOT / "paper_v2/generated/runs_used.csv")
runs, diffs, checks = {}, [], []
for _, row in saved.iterrows():
    raw = load_run(str(session / row["dir"]))
    runs[row["dir"]] = raw
    recomputed = run_metrics(raw, 47.1)
    for key, expected in row.items():
        if key in recomputed and isinstance(expected, (float, int)) and pd.notna(expected):
            actual = recomputed[key]
            if not np.isclose(actual, expected, rtol=1e-10, atol=1e-10, equal_nan=True):
                diffs.append([row["dir"], key, expected, actual])
    assert raw["meta"]["status"] == "ok"
    assert raw["meta"]["precondition_met"] == row["pre"]
    assert raw["id"] == row["id"]
    checks.append({"dir": row["dir"], "samples": recomputed["ctrl_n"],
                   "max_gap_s": recomputed["c_max_gap_s"]})
tr = gen.traces(saved, runs, np.arange(0, 900, .5))
main = gen.table_main(saved)
paired, _ = gen.table_paired(saved)
dwt, med, mx = gen.table_dwt(tr)
tables = {name: text.strip() == (ROOT / "paper_v2/generated" / name).read_text(encoding="utf-8").strip()
          for name, text in [("tab_main.tex", main), ("tab_paired.tex", paired), ("tab_dwt.tex", dwt)]}
provenance = json.loads((session / "session.json").read_text())
hashes = {}
for key, file in [("plan_sha256", "bench/plans/E3a_4fam_noFF_24V.json"),
                  ("tuned_sha256", "sim/results/pure_pi4h_fc/tuned_params.json"),
                  ("elf_sha256", "firmware/build/imu_heater_rig.elf")]:
    digest = hashlib.sha256((ROOT / file).read_bytes()).hexdigest()
    hashes[key] = {"sha256": digest, "matches_session": digest == provenance["provenance"][key]}
report = {"audited_saved_runs": len(saved), "blocks": sorted(saved.block.unique().tolist()),
          "raw_metric_mismatches": diffs, "tables_match": tables, "hashes": hashes,
          "prefailed_runs_retained": int((~saved.pre).sum()), "runs": checks,
          "dwt_median_us": med, "dwt_max_us": mx,
          "has_raw_hash_manifest": "sha256" in (ROOT / "paper_v2/generated/provenance.json").read_text(),
          "scope": "Only the previously saved twelve-run snapshot was recalculated."}
(ROOT / "tmp/paper_v2_data_audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
