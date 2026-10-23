"""E3 trajectories for the paper: one column per controller family, every
valid run (block) as a thin line. Rows: measured temperature, the same
zoomed on the +-0.5 K band, and the normalised command u.

    python plot_e3.py ../data/<E3a session> --out ../paper/generated/fig_e3a

Colours and labels follow paper/generated/paper_figures.py so a family keeps
its colour across the manuscript.
"""
import argparse
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from data import load_run, run_dirs

FAMILIES = [("PI", "PI", "#2563a6", "-"), ("HACpurePI4H", r"HAC-$\Delta u$", "#13875e", "-"),
            ("FuzzypurePI4H", r"FC-$\Delta u$", "#c15a21", "-"), ("HACpure", r"HAC-$u$", "#7b7b7b", "--")]


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--out", required=True, help="output path without extension (.pdf and .png)")
    args = ap.parse_args()

    runs = [load_run(d) for d in run_dirs(args.paths)]
    runs = [r for r in runs if r["meta"].get("status") == "ok"]
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "pdf.fonttype": 42})
    fig, axes = plt.subplots(3, len(FAMILIES), figsize=(7.2, 5.4), sharex=True, sharey="row",
                             layout="constrained")
    for col, (cfg, label, color, ls) in enumerate(FAMILIES):
        mine = [r for r in runs if r["id"] == cfg]
        for r in mine:
            c = r["C"]
            c = c[(c["t"] >= 0) & (c["t"] < r["meta"]["run"]["duration_s"])]
            for row in (0, 1):
                axes[row, col].step(c["t"], c["temp"], where="post", color=color, ls=ls, lw=0.8, alpha=0.8)
            axes[2, col].step(c["t"], c["u"], where="post", color=color, ls=ls, lw=0.8, alpha=0.8)
        axes[0, col].set_title(f"{label} (n = {len(mine)})")
        for row in (0, 1):
            axes[row, col].axhline(40.0, color="#444444", lw=0.6, ls=":")
            axes[row, col].axhspan(39.5, 40.5, color="#000000", alpha=0.05, lw=0)
        axes[1, col].set_ylim(39.4, 40.6)
        axes[2, col].set_xlabel("Time (s)")
        for ax in axes[:, col]:
            ax.grid(color="#dddddd", lw=0.4)
            ax.tick_params(length=2)
    axes[0, 0].set_ylabel("Measured temperature (°C)")
    axes[1, 0].set_ylabel("Zoom (°C)")
    axes[2, 0].set_ylabel("Command $u$")
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(f"{args.out}.{ext}", dpi=300)
    print("wrote", args.out + ".pdf/.png", f"({len(runs)} valid runs)")


if __name__ == "__main__":
    main()
