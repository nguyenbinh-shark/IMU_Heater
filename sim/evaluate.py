"""Evaluate tuned controllers on every scenario (nominal plant) and under
Monte Carlo plant uncertainty; write CSV tables, summary.md and figures.

    python evaluate.py              # needs results/tuned_params.json from tune.py
    python evaluate.py --mc 50      # more Monte Carlo plants
    python evaluate.py --plant ../data/identified/identified_params.json
"""
import argparse
import csv
import json
import os
import time
from multiprocessing import Pool

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from controllers import TUNABLE, VendorBaseline
from plant import load_plant, perturb
from scenarios import scenario_sets
from sim import SETPOINT, Boost, metrics, simulate

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
FIG = os.path.join(RES, "figures")

# Colour follows the controller in every panel; the vendor baseline is a neutral reference.
COLORS = {"Vendor": "#8a8984", "PI": "#2a78d6", "Fuzzy": "#eb6834", "HAC": "#1baf7a",
          "Fuzzypure": "#c4387a", "HACpure": "#7b52c4", "FuzzypurePI": "#b8860b", "HACpurePI": "#3a9fbf",
          "FuzzypurePI15": "#8a6a00", "HACpurePI15": "#0f6e8f",
          "HACpurePI4H": "#5a2a8f", "FuzzypurePI4H": "#a0522d"}
METRIC_KEYS = ["settle_s", "overshoot_K", "ss_mean_K", "ss_rms_K", "dist_max_K",
               "dist_rms_K", "energy_Wh", "ready_s", "yaw_drift_deg", "u_tv_per_min"]


def load_configs():
    """Configs plus the fast start the tuning used (None without one). The
    vendor baseline always runs as shipped, without the fast start."""
    with open(os.path.join(RES, "tuned_params.json"), encoding="utf-8") as f:
        doc = json.load(f)
    tuned = doc["controllers"]
    configs = [("Vendor", "Vendor", None, False)]
    for name in TUNABLE:
        for ff in (False, True):
            key = name + ("+FF" if ff else "")
            configs.append((key, name, tuned[key]["params"], ff))
    b = doc["meta"].get("boost")
    return configs, (Boost(**b) if b else None)


def os_deadband():
    """Overshoot deadband of the tuning cost (tune.py --os-deadband)."""
    with open(os.path.join(RES, "tuned_params.json"), encoding="utf-8") as f:
        return json.load(f)["meta"].get("os_deadband", 0.0)


def make(base, params):
    return VendorBaseline() if base == "Vendor" else TUNABLE[base](params)


def run(base, params, scen, plant, ff, boost, phase=0.0):
    return simulate(make(base, params), scen, plant, ff, phase=phase,
                    boost=None if base == "Vendor" else boost)


def mc_job(args):
    seed, configs, spread, base, scenarios, boost = args
    rng = np.random.default_rng(seed)
    plant = perturb(base, rng, spread)
    phase = rng.uniform(0, 1.28)
    rows = []
    for scen in scenarios:
        for key, base, params, ff in configs:
            m = metrics(run(base, params, scen, plant, ff, boost, phase), scen)
            rows.append({"seed": seed, "scenario": scen.name, "config": key, **m})
    return rows


def time_controllers(configs, calls=20000):
    rng = np.random.default_rng(0)
    ys = SETPOINT + rng.normal(0, 1.0, calls).round(3)
    out = {}
    for key, base, params, ff in configs:
        if ff:
            continue
        c = make(base, params)
        c.reset(SETPOINT)
        t0 = time.perf_counter()
        for y in ys:
            c.update(y, True)
        out[key] = (time.perf_counter() - t0) / calls * 1e6
    return out


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def plot_scenario(scen, traces):
    fig, axes = plt.subplots(3, 2, figsize=(11, 8.5), sharex=True, sharey="row",
                             gridspec_kw={"height_ratios": [1.2, 1.2, 0.8]})
    for col, ff in enumerate((False, True)):
        for key, tr in traces.items():
            base = key.replace("+FF", "")
            if ("+FF" in key) != ff:
                continue
            t_min = tr["t"] / 60.0
            kw = dict(color=COLORS[base], lw=1.6, label=base)
            axes[0, col].plot(t_min, tr["T"], **kw)
            axes[1, col].plot(t_min, tr["T"], **kw)
            axes[2, col].plot(t_min, tr["P"], **kw)
        axes[0, col].set_title("with battery FF" if ff else "without FF", fontsize=11)
        axes[1, col].set_ylim(SETPOINT - 1.5, SETPOINT + 1.0)
        for r in (0, 1):
            axes[r, col].axhline(SETPOINT, color="#52514e", lw=0.8, ls=":")
        axes[1, col].axhspan(SETPOINT - 0.5, SETPOINT + 0.5, color="#52514e", alpha=0.06, lw=0)
        if scen.disturbance is not None:
            for r in range(3):
                axes[r, col].axvline(scen.disturbance / 60.0, color="#52514e", lw=0.8, ls="--")
        axes[2, col].set_xlabel("time (min)")
    axes[0, 0].set_ylabel("IMU die temperature (°C)")
    axes[1, 0].set_ylabel("zoom: ±0.5 K band (°C)")
    axes[2, 0].set_ylabel("heater power (W)")
    for ax in axes.flat:
        ax.grid(True, color="#e4e3df", lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.tick_params(labelsize=9)
    axes[0, 0].legend(frameon=False, fontsize=9, loc="lower right")
    axes[0, 1].legend(frameon=False, fontsize=9, loc="lower right")
    fig.suptitle(f"Scenario: {scen.name}", fontsize=12)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, f"{scen.name}.png"), dpi=150, facecolor="#fcfcfb")
    plt.close(fig)


def fmt(v, nd=3):
    return "—" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.{nd}g}"


def summarize(nominal, mc_rows, timing, configs, n_mc, spread, sets, plant_src, boost):
    train, test, scenarios = sets
    keys = [c[0] for c in configs]
    caveat = ("Plant parameters are ASSUMED placeholders until identified on the board "
              "(see README.md). Treat the numbers as a method check, not as results to publish."
              if plant_src is None else f"Plant parameters identified on the board: `{plant_src}`.")
    lines = ["# IMU heater simulation results", "", caveat, "",
             f"Tuning scenarios: {', '.join(s.name for s in train)}. "
             f"Test-only scenarios: {', '.join(s.name for s in test)}.", "",
             (f"PI / Fuzzy / HAC start with the firmware fast start (gain {boost.gain:.3g} K per unit u, "
              f"tau {boost.tau:.3g} s, margin {boost.margin:g} K, hold {boost.settle:g} s); Vendor runs as shipped."
              if boost else "No fast start: every controller starts from u = 0."), "",
             "Calibration gate: 10 readings (12.8 s) within ±0.5 K of the setpoint and within 0.125 K of each other.", "",
             f"Tuning cost: normalised ITAE + overshoot counted above setpoint + {os_deadband():g} K.", ""]
    cols = ["settle_s", "overshoot_K", "ss_mean_K", "ss_rms_K", "dist_max_K", "energy_Wh",
            "ready_s", "yaw_drift_deg", "u_tv_per_min"]
    lines += ["## Nominal plant", ""]
    for scen in scenarios:
        lines += [f"### {scen.name}", "", "| config | " + " | ".join(cols) + " |",
                  "|---" * (len(cols) + 1) + "|"]
        for k in keys:
            m = nominal[(scen.name, k)]
            lines.append(f"| {k} | " + " | ".join(fmt(m[c]) for c in cols) + " |")
        lines.append("")

    lines += [f"## Monte Carlo: {n_mc} plants, every parameter ±{int(spread * 100)} %, random sensor phase", "",
              "Pooled over all scenarios. `settled` = share of runs that entered and stayed in ±0.5 K; "
              "`ready` = share that passed the calibration gate. Yaw drift is averaged only over the runs "
              "(plant, scenario) where every config has a value, so no config skips the hard cases.", "",
              "| config | settled | settle_s median | ready | ready_s median | ss_rms_K mean | ss_rms_K p95 | "
              "dist_max_K p95 | yaw_drift_deg mean | yaw_drift_deg p95 | u_tv_per_min mean |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    yaw = {}
    for x in mc_rows:
        yaw.setdefault((x["seed"], x["scenario"]), {})[x["config"]] = x["yaw_drift_deg"]
    common = {run for run, v in yaw.items() if all(not np.isnan(v.get(k, np.nan)) for k in keys)}
    for k in keys:
        r = [x for x in mc_rows if x["config"] == k]
        a = {c: np.array([x[c] for x in r], float) for c in METRIC_KEYS}
        settled = np.mean(~np.isnan(a["settle_s"]))
        ready = np.mean(~np.isnan(a["ready_s"]))
        y = np.array([x["yaw_drift_deg"] for x in r if (x["seed"], x["scenario"]) in common], float)
        lines.append(
            f"| {k} | {settled:.0%} | {fmt(np.nanmedian(a['settle_s']))} | {ready:.0%} | "
            f"{fmt(np.nanmedian(a['ready_s']))} | {fmt(np.nanmean(a['ss_rms_K']))} | "
            f"{fmt(np.nanpercentile(a['ss_rms_K'], 95))} | {fmt(np.nanpercentile(a['dist_max_K'], 95))} | "
            f"{fmt(y.mean() if y.size else np.nan)} | {fmt(np.percentile(y, 95) if y.size else np.nan)} | "
            f"{fmt(np.nanmean(a['u_tv_per_min']))} |")
    lines += ["", f"Yaw drift over {len(common)} of {len(yaw)} (plant, scenario) runs."]
    lines += ["", "## Controller update cost (Python, indicative only)", "",
              "Python timings do not transfer to the STM32; measure the C port with the DWT cycle counter.", "",
              "| controller | µs per update |", "|---|---|"]
    lines += [f"| {k} | {v:.1f} |" for k, v in timing.items()]
    with open(os.path.join(RES, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    global RES, FIG
    ap = argparse.ArgumentParser()
    ap.add_argument("--mc", type=int, default=30)
    ap.add_argument("--spread", type=float, default=0.2)
    ap.add_argument("--plant", help="identified_params.json from bench/identify.py")
    ap.add_argument("--results", default=RES, help="directory with tuned_params.json; outputs go there too")
    args = ap.parse_args()
    RES, FIG = args.results, os.path.join(args.results, "figures")
    os.makedirs(FIG, exist_ok=True)
    configs, boost = load_configs()
    plant, k_fan = load_plant(args.plant)
    sets = scenario_sets(k_fan)
    scenarios = sets[2]

    nominal, rows = {}, []
    for scen in scenarios:
        traces = {}
        for key, base, params, ff in configs:
            tr = run(base, params, scen, plant, ff, boost)
            traces[key] = tr
            m = metrics(tr, scen)
            nominal[(scen.name, key)] = m
            rows.append({"scenario": scen.name, "config": key, **m})
        plot_scenario(scen, traces)
    write_csv(os.path.join(RES, "metrics_nominal.csv"), rows)

    with Pool() as pool:
        mc_rows = [r for chunk in pool.map(mc_job, [(s, configs, args.spread, plant, scenarios, boost)
                                                  for s in range(args.mc)])
                   for r in chunk]
    write_csv(os.path.join(RES, "metrics_montecarlo.csv"), mc_rows)

    timing = time_controllers(configs)
    summarize(nominal, mc_rows, timing, configs, args.mc, args.spread, sets, args.plant, boost)
    print("wrote", os.path.join(RES, "summary.md"))


if __name__ == "__main__":
    main()
