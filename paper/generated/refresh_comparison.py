"""Freeze four reviewed controller families; replay nominal results, never tune."""
from pathlib import Path
import datetime
import hashlib
import json
import shutil
import sys
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SOURCE = ROOT / "sim/results/pure_pi4h_fc"
SNAP = HERE.parent / "notes/snapshot"
sys.path.insert(0, str(ROOT / "sim"))
from controllers import TUNABLE
from plant import PlantParams
from scenarios import scenario_sets
from sim import cost, metrics, simulate

CONFIGS = {
    "PI": ("PI", "PI"), "PI+FF": ("PIFF", "PI+FF"),
    "HACpure": ("HACU", r"HAC-$u$"), "HACpure+FF": ("HACUFF", r"HAC-$u$+FF"),
    "HACpurePI4H": ("HACDU", r"HAC-$\Delta u$"),
    "HACpurePI4H+FF": ("HACDUFF", r"HAC-$\Delta u$+FF"),
    "FuzzypurePI4H": ("FCDU", r"FC-$\Delta u$"),
    "FuzzypurePI4H+FF": ("FCDUFF", r"FC-$\Delta u$+FF"),
}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def fmt(x):
    return r"\textemdash{}" if not np.isfinite(x) else f"{x:.3g}"

def table(path, caption, label, columns, rows, note=""):
    lines = [r"\begin{table}[htbp]", r"\centering\small", r"\caption{" + caption + "}",
             r"\label{" + label + "}", r"\begin{tabular}{@{}l" + "r" * (len(columns)-1) + "@{}}",
             r"\toprule", " & ".join(columns) + r" \\", r"\midrule"]
    lines.extend(" & ".join(row) + r" \\" for row in rows)
    lines += [r"\bottomrule", r"\end{tabular}"]
    if note:
        lines += [r"\par\smallskip\parbox{\linewidth}{\footnotesize " + note + "}"]
    path.write_text("\n".join(lines + [r"\end{table}", ""]), encoding="utf-8")

def main():
    params = json.loads((SOURCE / "tuned_params.json").read_text(encoding="utf-8"))
    meta = params["meta"]
    assert meta["boost"] is None and meta["os_deadband"] == 0.0625
    assert meta["evals_each"] == meta["population"] * (meta["maxiter"] + 1)
    for cfg in CONFIGS:
        result = params["controllers"][cfg]
        dimension = 2 if cfg.startswith("PI") else 6 if cfg in ("HACpure", "HACpure+FF") else 9
        assert len(result["params"]) == dimension and result["evals"] == meta["evals_each"], cfg
    plant = PlantParams(**meta["plant"])
    train, test, scenarios = scenario_sets(meta["k_fan"])
    assert [s.name for s in train] == meta["train"]
    nominal = pd.read_csv(SOURCE / "metrics_nominal.csv")
    mc = pd.read_csv(SOURCE / "metrics_montecarlo.csv")
    nominal = nominal[nominal.config.isin(CONFIGS)].copy()
    mc = mc[mc.config.isin(CONFIGS)].copy()
    assert not nominal.duplicated(["scenario", "config"]).any()
    assert not mc.duplicated(["seed", "scenario", "config"]).any()
    assert len(nominal) == 8 * 7 and len(mc) == 8 * 7 * 30
    traces, replay_count = {}, 0
    for cfg in CONFIGS:
        total_cost = 0.0
        for scen in scenarios:
            tr = simulate(TUNABLE[cfg.replace("+FF", "")](params["controllers"][cfg]["params"]),
                          scen, plant, cfg.endswith("+FF"), boost=None)
            saved = nominal[(nominal.config == cfg) & (nominal.scenario == scen.name)].iloc[0]
            for metric, actual in metrics(tr, scen).items():
                if not np.isclose(actual, saved[metric], rtol=1e-8, atol=1e-9, equal_nan=True):
                    raise ValueError(f"Nominal replay mismatch: {cfg}/{scen.name}/{metric}")
            if scen.name in meta["train"]:
                total_cost += cost(tr, scen, os_deadband=meta["os_deadband"])
            traces[(cfg, scen.name)] = tr
            replay_count += 1
        assert np.isclose(total_cost, params["controllers"][cfg]["cost"], rtol=1e-8), cfg
    SNAP.mkdir(parents=True, exist_ok=True)
    for name in ("summary.md", "tuned_params.json", "metrics_nominal.csv", "metrics_montecarlo.csv"):
        shutil.copyfile(SOURCE / name, SNAP / name)
    nominal.to_csv(HERE / "selected_nominal.csv", index=False)
    mc.to_csv(HERE / "selected_montecarlo.csv", index=False)
    values = json.loads((HERE / "macro_values.json").read_text(encoding="utf-8"))
    values.update({"NumRuleLabels": "11", "NumOsDeadband": str(meta["os_deadband"]),
                   "ModelSensorDelay": f"{plant.sensor_delay:.3g}",
                   "NumErrorMin": "-5", "NumErrorMax": "15", "NumRateMin": "-3",
                   "NumRateMax": "1", "NumThetaE": "0.25", "NumThetaD": "0.75",
                   "NumThetaU": "0.5", "NumNominalCases": str(replay_count),
                   "NumMcCases": "210", "NumMcTrainCases": "90", "NumMcTestCases": "120"})
    for macro, field in (("NumTuneSeed", "seed"), ("NumTunePopulation", "population"),
                         ("NumTuneGenerations", "maxiter"), ("NumTuneEvals", "evals_each")):
        values[macro] = str(meta[field])
    rows = []
    for cfg, (tag, label) in CONFIGS.items():
        row = nominal[(nominal.config == cfg) & (nominal.scenario == "cold_start_25")].iloc[0]
        fields = {"Settle": "settle_s", "Overshoot": "overshoot_K", "Rms": "ss_rms_K",
                  "Ready": "ready_s", "Utv": "u_tv_per_min"}
        for suffix, field in fields.items():
            values["SimNom" + tag + suffix] = fmt(row[field])
        rows.append([label] + ["\\SimNom" + tag + suffix for suffix in fields])
    table(HERE / "tab_nominal.tex", "Nominal cold-start simulation without fast startup. All states initially equal ambient temperature; all commands start from zero.",
          "tab:nominal", ["Controller", "Settling (s)", "Overshoot (K)", "RMS (K)", "Ready (s)", "$A_u$"], rows)
    for subset, frame in (("Pooled", mc), ("Train", mc[mc.scenario.isin(meta["train"])]),
                          ("Test", mc[~mc.scenario.isin(meta["train"])])):
        rows = []
        for cfg, (tag, label) in CONFIGS.items():
            group = frame[frame.config == cfg]
            assert len(group) == {"Pooled": 210, "Train": 90, "Test": 120}[subset]
            fields = {"Settled": f"{group.settle_s.notna().mean()*100:.1f}\\%",
                      "Ready": f"{group.ready_s.notna().mean()*100:.1f}\\%",
                      "ReadyTime": fmt(group.ready_s.median()), "Rms": fmt(group.ss_rms_K.mean()),
                      "RmsPninetyfive": fmt(group.ss_rms_K.quantile(.95)),
                      "DistPninetyfive": fmt(group.dist_max_K.quantile(.95)),
                      "Utv": fmt(group.u_tv_per_min.mean())}
            for suffix, value in fields.items():
                values["Sim" + subset + tag + suffix] = value
            columns = ["Settled", "Ready", "ReadyTime", "Rms", "Utv"]
            rows.append([label] + ["\\Sim" + subset + tag + suffix for suffix in columns])
        table(HERE / ("tab_mc_" + subset.lower() + ".tex"),
              subset + " Monte Carlo results: " + {"Pooled": "210", "Train": "90", "Test": "120"}[subset] + " plant--scenario cases per configuration. Failures remain in the denominator.",
              "tab:mc" + subset.lower(), ["Controller", "Settled", "Ready", "Ready (s)", "Mean RMS (K)", "Mean $A_u$"], rows,
              "Readiness time is the median among successful cases. RMS uses true simulated die temperature. All perturbed cases contribute to RMS and command activity.")
    rows = []
    for cfg, (_, label) in CONFIGS.items():
        pars = params["controllers"][cfg]["params"]
        transformed = [10**x for x in pars] if cfg.startswith("PI") else pars
        chunks = [", ".join(f"{x:.4g}" for x in transformed[i:i+3]) for i in range(0, len(pars), 3)]
        rows.append([label, str(len(pars)), r"\shortstack[l]{" + r"\\".join(chunks) + "}", f"{params['controllers'][cfg]['cost']:.4g}"])
    lines = [r"\begin{table}[htbp]\centering\small",
             r"\caption{Frozen tuning parameters. PI lists $(K_p,T_i)$; HAC-$u$ lists $(\theta_e,\alpha_e,\theta_d,\alpha_d,\theta_u,\alpha_u)$. Incremental HAC and FC list $(a,\rho_n,\rho_p)$ on successive lines for $e$, $\dot e$, and $\Delta u$.}",
             r"\label{tab:tuned}\begin{tabular}{@{}lcl r@{}}\toprule",
             r"Controller & Dimension & Parameter values & Training cost (K)\\\midrule"]
    lines += [" & ".join(row) + r" \\" for row in rows]
    lines += [r"\bottomrule\end{tabular}", r"\par\smallskip\footnotesize Rounded values are for reporting. The archived JSON retains full precision; each configuration received \NumTuneEvals{} cost evaluations.", r"\end{table}"]
    (HERE / "tab_tuned.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (HERE / "macros.tex").write_text("% Generated from reviewed four-family snapshot.\n" + "".join(
        "\\newcommand{\\" + key + "}{" + str(value) + "}\n" for key, value in values.items()), encoding="utf-8")
    import paper_figures
    paper_figures.draw(params, traces, HERE)
    context = [ROOT / "sim" / name for name in ("controllers.py", "plant.py", "sim.py", "scenarios.py", "tune.py", "evaluate.py")]
    context += [ROOT / "data/identified/20261022_231653/identified_params.json", ROOT / "data/heat/20261022_195804/metrics.json"]
    artifacts = list(SOURCE.glob("*.csv")) + [SOURCE / "tuned_params.json", SOURCE / "summary.md"]
    artifacts += [p for p in SNAP.iterdir() if p.suffix in (".csv", ".json", ".md")]
    artifacts += list(HERE.glob("*.pdf")) + list(HERE.glob("selected_*.csv"))
    artifacts += list(HERE.glob("*.tex"))
    # Include identification figures actually used by the manuscript.
    artifacts += [ROOT / "data/identified/20261022_231653/fig3_validation.pdf"]
    manifest = {"refreshed_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "sources": {str(p.relative_to(ROOT)).replace("\\", "/"): digest(p) for p in artifacts},
                "context_sources": {str(p.relative_to(ROOT)).replace("\\", "/"): digest(p) for p in context},
                "selected_configurations": CONFIGS, "simulation_evals": meta["evals_each"],
                "simulation_controller_dimensions": {k: len(params["controllers"][k]["params"]) for k in CONFIGS},
                "nominal_replay": {"cases": replay_count, "all_metrics_match": True, "training_costs_match": True},
                "montecarlo": {"plants": 30, "scenarios": 7, "rows_per_configuration": 210, "recomputed_from_saved_csv": True},
                "status": "Preliminary identified-plant simulation; hardware comparison remains pending."}
    (HERE / "provenance.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Frozen {len(CONFIGS)} configurations; {replay_count} nominal replays and all training costs match saved results.")

if __name__ == "__main__":
    main()
