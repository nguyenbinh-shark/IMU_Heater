"""Refresh draft values from the saved summary; never run simulations or tune.

Run from anywhere: python -X utf8 paper/generated/refresh_macros.py
The summary and tuning JSON can be written by another session. A mismatch is
recorded, never silently represented as a validated final result.
"""
from pathlib import Path
import datetime
import hashlib
import json
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
values = json.loads((HERE / "macro_values.json").read_text(encoding="utf-8"))
source = ROOT / "sim/results/summary.md"
summary = source.read_text(encoding="utf-8")
params_path = ROOT / "sim/results/tuned_params.json"
params = json.loads(params_path.read_text(encoding="utf-8"))
meta = params["meta"]
for name, result in params["controllers"].items():
    expected_dimension = 2 if name.startswith("PI") else 7
    if len(result["params"]) != expected_dimension or result["evals"] != meta["evals_each"]:
        raise ValueError("Incomplete/incompatible tuning snapshot: " + name)
if meta["evals_each"] != meta["population"] * (meta["maxiter"] + 1):
    raise ValueError("Tuning metadata is inconsistent with the declared evaluation budget")
for macro, field in (("NumTuneSeed", "seed"), ("NumTunePopulation", "population"),
                     ("NumTuneGenerations", "maxiter"), ("NumTuneEvals", "evals_each")):
    values[macro] = str(meta[field])
# Human-readable source strings and tables remain available in the snapshot.
snap = HERE.parent / "notes/snapshot"
snap.mkdir(parents=True, exist_ok=True)
for p in (source, params_path):
    (snap / p.name).write_bytes(p.read_bytes())
rows = []
mode = None
for line in summary.splitlines():
    if line.startswith("## Monte Carlo:"):
        mode = "mc"
    elif line.startswith("## Controller update"):
        mode = None
    elif line.startswith("### "):
        mode = line[4:].strip()
    elif line.startswith("| "):
        cells = [x.strip() for x in line.strip().strip("|").split("|")]
        if cells[0] in ("PI", "PI+FF", "Fuzzy", "Fuzzy+FF", "HAC", "HAC+FF", "Vendor"):
            rows.append((mode, cells))
for mode, cells in rows:
    tag = cells[0].replace("+FF", "FF")
    if mode == "mc" and len(cells) >= 10:
        fields = ["Settled", "Settle", "Ready", "ReadyTime", "Rms", "RmsPninetyfive", "DistPninetyfive", "YawMean", "YawPninetyfive", "Utv"]
        for field, value in zip(fields, cells[1:]):
            values["SimMc" + tag + field] = value.replace("%", r"\%")
    elif mode == "cold_start_25" and len(cells) >= 9:
        fields = ["Settle", "Overshoot", "Mean", "Rms", "Dist", "Energy", "Ready", "Yaw", "Utv"]
        for field, value in zip(fields, cells[1:]):
            values["SimNom" + tag + field] = value if value != "—" else r"\textemdash{}"
values["SimSnapshotEvals"] = str(meta["evals_each"])
values["SimSnapshotGenerations"] = str(meta["maxiter"])
values["SimSnapshotFuzzyParams"] = str(len(params["controllers"]["Fuzzy"]["params"]))
values["SimSnapshotHacParams"] = str(len(params["controllers"]["HAC"]["params"]))
values["SimSnapshotDate"] = datetime.datetime.fromtimestamp(source.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
table = [r"\begin{table}[tb]", r"\centering\small",
         r"\caption{Preliminary tuned controller parameters from the saved seven-parameter snapshot. PI uses $K_p$ and $T_i$; rule controllers use $K_e$, $K_d$, $K_u$, input/output shape parameters, and input/output asymmetry. All optimized configurations receive the same evaluation budget.}",
         r"\label{tab:tuned}", r"\begin{tabular}{@{}lrrrrrrr@{}}", r"\toprule",
         r"Controller & $K_p$ & $T_i$ & & & & & \\"]
for name in ("PI", "PI+FF", "Fuzzy", "Fuzzy+FF", "HAC", "HAC+FF"):
    if name == "Fuzzy":
        table.extend([r"\midrule", r"Controller & $K_e$ & $K_d$ & $K_u$ & $\gamma_{in}$ & $\gamma_{out}$ & $\theta_{in}$ & $\theta_{out}$ \\"])
    elif name == "HAC":
        table.extend([r"\midrule", r"Controller & $K_e$ & $K_d$ & $K_u$ & $\alpha_{in}$ & $\alpha_{out}$ & $\theta_{in}$ & $\theta_{out}$ \\"])
    pars = params["controllers"][name]["params"]
    count_log = 2 if name.startswith("PI") else 3
    fields = ["Kp", "Ti"] if name.startswith("PI") else ["Ke", "Kd", "Ku", "ShapeIn", "ShapeOut", "ThetaIn", "ThetaOut"]
    cells = []
    for i, (field, value) in enumerate(zip(fields, pars)):
        key = "Tuned" + name.replace("+FF", "FF") + field
        values[key] = f"{10**value if i < count_log else value:.4g}"
        cells.append("\\" + key)
    cells += [""] * (7-len(cells))
    table.append(name + " & " + " & ".join(cells) + r" \\")
table.extend([r"\bottomrule", r"\end{tabular}",
              r"\par\smallskip\footnotesize $K_p$ and $K_e$: K$^{-1}$; $T_i$: s; $K_d$: s/K; all other parameters dimensionless. FF denotes voltage compensation during feedback. Rounded values are for reporting; implementation uses full precision from the saved JSON.",
              r"\end{table}"])
(HERE / "tab_tuned.tex").write_text("\n".join(table) + "\n", encoding="utf-8")
header = "% Generated by refresh_macros.py. Source values are preliminary.\n"
header += "% Fixed measurements: macro_values.json; simulation: notes/snapshot/summary.md\n"
(HERE / "macros.tex").write_text(header + "".join("\\newcommand{\\" + k + "}{" + str(v) + "}\n" for k, v in values.items()), encoding="utf-8")
provenance_sources = [source, params_path]
for name in ("docs/01_phan_cung.md", "docs/02_giao_thuc_uart.md",
             "docs/03_quy_trinh_thi_nghiem.md", "sim/controllers.py", "sim/plant.py", "sim/sim.py",
             "data/identified/20261022_231653/report.md",
             "data/heat/20261022_195804/metrics.json"):
    provenance_sources.append(ROOT / name)
figure_dirs = [ROOT / "sim/results/paper", ROOT / "sim/results/figures",
               ROOT / "data/identified/20261022_231653"]
for section in (HERE.parent / "sections").glob("*.tex"):
    for name in re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", section.read_text(encoding="utf-8")):
        matches = [d / name for d in figure_dirs if (d / name).is_file()]
        if matches:
            provenance_sources.append(matches[0])
manifest = {
    "refreshed_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "sources": {str(p.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest() for p in provenance_sources if "sim/results" in str(p.relative_to(ROOT)).replace("\\", "/") or p.name.startswith("fig")},
    "context_sources": {str(p.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest() for p in provenance_sources if "sim/results" not in str(p.relative_to(ROOT)).replace("\\", "/") and not p.name.startswith("fig")},
    "simulation_evals": meta["evals_each"],
    "simulation_controller_dimensions": {k: len(v["params"]) for k,v in params["controllers"].items()},
    "status": "Preliminary snapshot. Check source timestamps and evaluation provenance before publication.",
}
(HERE / "provenance.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
print("Generated", len(values), "macros; snapshot budget", meta["evals_each"])
