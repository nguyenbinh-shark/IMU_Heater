"""Paper figures for the controller study (IEEE style, paper_style.py).

fig_ablation.pdf   (2 columns) every +FF variant on four axes: calibration-ready time,
                   steady RMS error, actuator activity (Monte Carlo, 30 plants x 7
                   scenarios) and the steady offset at 15 degC ambient (nominal)
fig_cost.pdf       (1 column) computation per update against labels per variable,
                   from sim/results/ctrl_cost.md (python tests/bench_ctrl_cost.py)
fig_responses.pdf  (2 columns) start-up and airflow disturbance, temperature and u

    python fig_paper.py [--results results/pure_pi4h] [--out results/paper]
"""
import argparse
import csv
import json
import os
import re

import numpy as np

import paper_style as S
from controllers import TUNABLE
from plant import load_plant
from scenarios import scenario_sets
from sim import SETPOINT, simulate

import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PLANT = os.path.join(HERE, "..", "data", "identified", "20261022_231653", "identified_params.json")

# (config, label, group) top to bottom; all with battery feed-forward
VARIANTS = [
    ("PI+FF", "PI", "linear"),
    ("HAC+FF", "HAC, scaling gains", "scaling gains, 7 labels"),
    ("Fuzzy+FF", "FC, scaling gains", "scaling gains, 7 labels"),
    ("HACpure+FF", "HAC, positional", "gain-free, positional"),
    ("Fuzzypure+FF", "FC, positional", "gain-free, positional"),
    ("HACpurePI+FF", "HAC, incr., 7 labels", "gain-free, incremental"),
    ("FuzzypurePI+FF", "FC, incr., 7 labels", "gain-free, incremental"),
    ("HACpurePI15+FF", "HAC, incr., 15 labels", "gain-free, incremental"),
    ("FuzzypurePI15+FF", "FC, incr., 15 labels", "gain-free, incremental"),
    ("HACpurePI4H+FF", "HAC, incr., 4 hedges", "gain-free, incremental"),
    ("FuzzypurePI4H+FF", "FC, incr., 4-hedge centres", "gain-free, incremental"),
]
HAC_C, FC_C, PI_C = S.STYLE["HAC"]["color"], S.STYLE["Fuzzy"]["color"], S.STYLE["PI"]["color"]


def family_color(cfg):
    return PI_C if cfg.startswith("PI") else (HAC_C if cfg.startswith("HAC") else FC_C)


def load_mc(results):
    rows = list(csv.DictReader(open(os.path.join(results, "metrics_montecarlo.csv"), encoding="utf-8")))
    out = {}
    for cfg, _, _ in VARIANTS:
        r = [x for x in rows if x["config"] == cfg]
        f = lambda k: np.array([float(x[k]) for x in r if x[k] not in ("", "nan")])  # noqa: E731
        out[cfg] = {"ready": f("ready_s"), "n": len(r), "rms": f("ss_rms_K"), "utv": f("u_tv_per_min"),
                    "settled": np.mean([x["settle_s"] not in ("", "nan") for x in r])}
    return out


def nominal_offset(results, cfg):
    """ss_mean_K of the nominal cold_start_15 run (summary.md table)."""
    text = open(os.path.join(results, "summary.md"), encoding="utf-8").read()
    block = text.split("### cold_start_15")[1].split("###")[0]
    for line in block.splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if cells and cells[0] == cfg:
            return float(cells[3])
    return np.nan


def ablation(results, out):
    S.apply()
    mc = load_mc(results)
    n = len(VARIANTS)
    y = np.arange(n)[::-1]
    fig, axs = plt.subplots(1, 4, figsize=(S.TEXT_W, 3.0), sharey=True)
    specs = [("ready", "Calibration-ready time (s)", False), ("rms", "Steady RMS error (mK)", True),
             ("utv", "Actuator activity (1/min)", True), ("offset", "Offset at 15 °C ambient (K)", False)]
    for ax, (key, title, logx) in zip(axs, specs):
        for yi, (cfg, _, _) in zip(y, VARIANTS):
            c = family_color(cfg)
            if key == "offset":
                v = nominal_offset(results, cfg)
                ax.plot([0, v], [yi, yi], color=c, lw=1.4, solid_capstyle="butt")
                ax.plot(v, yi, "o", color=c, ms=3)
                continue
            d = mc[cfg][key] * (1e3 if key == "rms" else 1.0)
            if key == "ready" and mc[cfg]["ready"].size < 0.5 * mc[cfg]["n"]:
                ax.text(0.98, yi, "never ready", transform=ax.get_yaxis_transform(), ha="right",
                        va="center", fontsize=6, color=c)
                continue
            lo, med, hi = np.percentile(d, [5, 50, 95])
            ax.plot([lo, hi], [yi, yi], color=c, lw=0.8)
            robust = mc[cfg]["settled"] >= 0.999
            ax.plot(med, yi, "o", ms=3.4, color=c, mfc=c if robust else "white", mew=0.9)
        if logx:
            ax.set_xscale("log")
        if key == "offset":
            ax.axvline(0, color=S.INK, lw=0.5)
            ax.axvspan(-0.0625, 0.0625, color=S.GRID, lw=0)
        ax.set_xlabel(title)
        ax.grid(axis="y", visible=False)
    axs[0].set_yticks(y, [lab for _, lab, _ in VARIANTS], fontsize=7)
    # group brackets on the left
    groups = []
    for (cfg, lab, g), yi in zip(VARIANTS, y):
        if not groups or groups[-1][0] != g:
            groups.append([g, yi, yi])
        groups[-1][2] = yi
    for ax in axs:
        for _, top, bottom in groups[1:]:
            ax.axhline(top + 0.5, color=S.GRID, lw=0.6)
    axs[0].set_ylim(-0.6, n - 0.4)
    for ax, letter in zip(axs, "abcd"):
        S.panel(ax, letter, x=0.0, y=1.01)
        ax.texts[-1].set_ha("left") if ax.texts else None
    return S.save(fig, os.path.join(out, "fig_ablation"))


def cost(out):
    path = os.path.join(HERE, "results", "ctrl_cost.md")
    ns = {}
    for line in open(path, encoding="utf-8"):
        m = re.match(r"\| (\S+) \| \d+ \| ([\d.]+) \|", line)
        if m:
            ns[m.group(1)] = float(m.group(2))
    S.apply()
    fig, ax = plt.subplots(figsize=(S.COL_W, 2.1))
    hac = [("HAC+FF", 7, "scaling gains"), ("HACpurePI+FF", 7, "gain-free"), ("HACpurePI4H+FF", 11, "4 hedges"),
           ("HACpurePI15+FF", 15, "2 hedge levels")]
    fc = [("Fuzzy+FF", 7, "scaling gains"), ("FuzzypurePI+FF", 7, "gain-free"), ("FuzzypurePI4H+FF", 11, "4-hedge centres"),
          ("FuzzypurePI15+FF", 15, "gain-free")]
    for series, color, marker, label in ((hac, HAC_C, "o", "HAC"), (fc, FC_C, "s", "FC (Mamdani, centroid)")):
        xs = [n for _, n, _ in series]
        ys = [ns[k] for k, _, _ in series]
        ax.plot(xs, ys, ls="none", marker=marker, color=color, ms=4, label=label)
    ax.axhline(ns["PI+FF"], color=PI_C, lw=0.9, ls=S.STYLE["PI"]["ls"], label="PI")
    ax.set_yscale("log")
    ax.set_xticks([7, 11, 15])
    ax.set_xlim(5.5, 16.6)
    ax.set_xlabel("Labels per variable")
    ax.set_ylabel("Time per update (ns, host)")
    ax.legend(loc="center left", fontsize=6.5)
    hac_mean = np.mean([ns[k] for k, _, _ in hac])
    ax.annotate("", xy=(15.6, ns["FuzzypurePI15+FF"]), xytext=(15.6, hac_mean),
                arrowprops=dict(arrowstyle="<->", lw=0.6, color=S.MUTED))
    ax.text(15.75, np.sqrt(ns["FuzzypurePI15+FF"] * hac_mean), f"{ns['FuzzypurePI15+FF'] / hac_mean:.0f}×",
            fontsize=6.5, va="center", rotation=90)
    return S.save(fig, os.path.join(out, "fig_cost"))


def responses(results, out):
    with open(os.path.join(results, "tuned_params.json"), encoding="utf-8") as f:
        tuned = json.load(f)["controllers"]
    plant, k_fan = load_plant(PLANT)
    scen = next(s for s in scenario_sets(k_fan)[2] if s.name == "airflow")
    shown = [("PI+FF", "PI", PI_C, S.STYLE["PI"]["ls"]),
             ("FuzzypurePI4H+FF", "FC, gain-free, 4-hedge centres", FC_C, S.STYLE["Fuzzy"]["ls"]),
             ("HACpurePI4H+FF", "HAC, gain-free, 4 hedges", HAC_C, "-"),
             ("HAC+FF", "HAC, scaling gains", S.MUTED, (0, (1.2, 1.0)))]
    traces = {k: simulate(TUNABLE[k.replace("+FF", "")](tuned[k]["params"]), scen, plant, True) for k, *_ in shown}
    S.apply()
    fig, axs = plt.subplots(2, 2, figsize=(S.TEXT_W, 3.0), sharex="col",
                            gridspec_kw={"height_ratios": [1.3, 1.0], "width_ratios": [1.0, 1.6]})
    windows = [(0, 90), (scen.air_on - 60, scen.air_off + 120)]
    for col, (t0, t1) in enumerate(windows):
        for k, lab, c, ls in shown:
            tr = traces[k]
            sel = (tr["t"] >= t0) & (tr["t"] <= t1)
            axs[0, col].plot(tr["t"][sel], tr["T"][sel], color=c, ls=ls, lw=1.0, label=lab)
            axs[1, col].plot(tr["t"][sel], tr["u"][sel], color=c, ls=ls, lw=0.9)
        axs[0, col].axhline(SETPOINT, color=S.INK, lw=0.4)
        axs[0, col].axhspan(SETPOINT - 0.5, SETPOINT + 0.5, color=S.GRID, lw=0)
        axs[1, col].set_xlabel("Time (s)")
        if col == 1:
            for a in axs[:, 1]:
                a.axvspan(scen.air_on, scen.air_off, color="#e7f1fb", lw=0, zorder=0)
            axs[0, 1].set_ylim(SETPOINT - 1.5, SETPOINT + 1.0)
            axs[0, 1].set_yticks(np.arange(SETPOINT - 1.5, SETPOINT + 0.75, 0.5))
            axs[0, 1].text((scen.air_on + scen.air_off) / 2, SETPOINT - 1.4, "airflow on", fontsize=6.5,
                           ha="center", va="bottom", color=S.MUTED)
        else:
            axs[0, 0].set_ylim(24, 41)
    axs[0, 0].set_ylabel("IMU die (°C)")
    axs[1, 0].set_ylabel(r"$u$ (share of cap)")
    axs[0, 0].legend(loc="lower right", fontsize=6.2, handlelength=2.0)
    for ax, letter in zip(axs.flat, "abcd"):
        S.panel(ax, letter, x=-0.02, y=1.0)
    return S.save(fig, os.path.join(out, "fig_responses"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default=os.path.join(HERE, "results", "pure_pi4h_fc"))
    ap.add_argument("--out", default=os.path.join(HERE, "results", "paper"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    print(ablation(args.results, args.out))
    print(cost(args.out))
    print(responses(args.results, args.out))


if __name__ == "__main__":
    main()
