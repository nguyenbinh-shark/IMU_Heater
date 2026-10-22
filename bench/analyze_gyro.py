"""E4 analysis: gyro bias vs temperature (TCO), Allan deviation heated vs
unheated, and yaw drift for different calibration-gate rules.

    python analyze_gyro.py ../data/<E4 session> --out ../data/<E4 session>/gyro

Expects the run ids of plans/E4_gyro.json: tco_staircase, static_heated,
static_unheated.
"""
import argparse
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from data import load_run, run_dirs, sp_events
from metrics import ready_time

AXES = ("gx", "gy", "gz")
COLORS = {"gx": "#2a78d6", "gy": "#eb6834", "gz": "#1baf7a"}
CAL_S = 3.0
# (label, band, n, spread): spread None is the in-band-only rule; 0.125 K adds the settled check
GATES = [("±0.5 K × 5", 0.5, 5, None), ("±0.5 K × 10, settled", 0.5, 10, 0.125),
         ("±0.25 K × 5", 0.25, 5, None), ("±0.125 K × 10", 0.125, 10, None)]


def tco(run, out):
    g, c = run["G"], run["C"]
    steps = sp_events(run) + [(run["meta"]["run"]["duration_s"], None)]
    rows = []
    for (t0, sp), (t1, _) in zip(steps[:-1], steps[1:]):
        a = t0 + 0.5 * (t1 - t0)          # second half of each plateau
        gs, cs = g[(g["t"] >= a) & (g["t"] < t1)], c[(c["t"] >= a) & (c["t"] < t1)]
        rows.append({"sp": sp, "T": float(cs["temp"].mean()),
                     **{ax: float(gs[ax + "_dps"].mean()) for ax in AXES}})
    T = np.array([r["T"] for r in rows])
    res = {"plateaus": rows}
    fig, ax = plt.subplots(figsize=(6, 4))
    for axn in AXES:
        b = np.array([r[axn] for r in rows])
        slope, icpt = np.polyfit(T, b, 1)
        res[f"tco_{axn}_dps_per_K"] = float(slope)
        ax.plot(T, b - b.mean(), "o", color=COLORS[axn], ms=6)
        ax.plot(T, slope * T + icpt - b.mean(), color=COLORS[axn], lw=1.5,
                label=f"{axn}: {slope * 1000:.2f} mdps/K")
    ax.set_xlabel("IMU temperature (°C)")
    ax.set_ylabel("gyro bias − mean (°/s)")
    ax.legend(frameon=False, fontsize=9)
    ax.grid(True, color="#e4e3df", lw=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "tco.png"), dpi=150, facecolor="#fcfcfb")
    plt.close(fig)
    return res


def adev(x, rate, n_tau=40):
    """Overlapping Allan deviation of rate samples x (deg/s) at sample rate `rate`."""
    theta = np.cumsum(x) / rate
    n = len(theta)
    ms = np.unique(np.logspace(0, np.log10(n // 3), n_tau).astype(int))
    tau, dev = [], []
    for m in ms:
        d = theta[2 * m:] - 2 * theta[m:-m] + theta[:-2 * m]
        tau.append(m / rate)
        dev.append(np.sqrt(np.sum(d ** 2) / (2 * (m / rate) ** 2 * len(d))))
    return np.array(tau), np.array(dev)


def allan(runs, out):
    res = {}
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    styles = {"static_heated": "-", "static_unheated": "--"}
    for run in runs:
        g = run["G"][run["G"]["t"] >= 600]   # skip warm-up
        rate = 1.0 / np.median(np.diff(g["t"]))
        for axn in AXES:
            tau, dv = adev(g[axn + "_dps"].to_numpy(), rate)
            k1 = np.argmin(np.abs(tau - 1.0))
            res[f"{run['id']}_{axn}"] = {"arw_deg_per_sqrt_h": float(dv[k1] * 60.0),
                                         "bias_instability_deg_per_h": float(dv.min() / 0.664 * 3600.0),
                                         "tau_min_s": float(tau[np.argmin(dv)])}
            ax.loglog(tau, dv * 3600.0, styles.get(run["id"], "-"), color=COLORS[axn], lw=1.4,
                      label=f"{axn} {run['id'].replace('static_', '')}")
    ax.set_xlabel("τ (s)")
    ax.set_ylabel("Allan deviation (°/h)")
    ax.legend(frameon=False, fontsize=8, ncol=2)
    ax.grid(True, which="both", color="#e4e3df", lw=0.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "allan.png"), dpi=150, facecolor="#fcfcfb")
    plt.close(fig)
    return res


def gate_study(run, horizons=(600.0, 1800.0)):
    """Yaw drift after a 3 s bias calibration started at each gate's ready time.
    For the unheated run the calibration starts at t = 60 s, like a cold boot."""
    g, c, sp = run["G"], run["C"], run["sp"]
    tg, gz = g["t"].to_numpy(), g["gz_dps"].to_numpy()
    dt = np.diff(tg, prepend=tg[0])
    rules = GATES if run["meta"]["mode"] == "CTRL" else [("boot + 60 s", None, None, None)]
    res = []
    after = c["t"] >= 0
    for label, band, n, spread in rules:
        ready = 60.0
        if band is not None:
            ready = ready_time(c["t"][after], c["temp"][after], sp, band, n, spread)
        row = {"run": run["id"], "gate": label, "ready_s": ready}
        if not np.isnan(ready):
            cal = (tg >= ready) & (tg < ready + CAL_S)
            bias = gz[cal].mean()
            for h in horizons:
                w = (tg >= ready + CAL_S) & (tg < ready + CAL_S + h)
                row[f"yaw_{int(h)}s_deg"] = float(np.abs(np.cumsum((gz[w] - bias) * dt[w])).max()) if w.any() else np.nan
        res.append(row)
    return res


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--out")
    args = ap.parse_args()
    runs = {r["id"]: r for r in (load_run(d) for d in run_dirs(args.paths))}
    out = args.out or os.path.join(args.paths[0], "gyro")
    os.makedirs(out, exist_ok=True)
    report = {}
    if "tco_staircase" in runs:
        report["tco"] = tco(runs["tco_staircase"], out)
    static = [runs[k] for k in ("static_heated", "static_unheated") if k in runs]
    if static:
        report["allan"] = allan(static, out)
        report["gates"] = [row for r in static for row in gate_study(r)]
    with open(os.path.join(out, "gyro_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    if "tco" in report:
        print("TCO (deg/s per K):", {k: round(v, 5) for k, v in report["tco"].items() if k.startswith("tco_")})
    for k, v in report.get("allan", {}).items():
        print(f"Allan {k:24s} ARW {v['arw_deg_per_sqrt_h']:.3f} °/√h  BI {v['bias_instability_deg_per_h']:.2f} °/h")
    for row in report.get("gates", []):
        print("Gate", row)
    print("wrote", out)


if __name__ == "__main__":
    main()
