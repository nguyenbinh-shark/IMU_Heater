"""Closed-loop metrics for E3 runs, per run and as mean ± std per configuration.

    python analyze_runs.py ../data/<session> [more sessions] --r-heater 28.8

Metrics follow sim/sim.py but use the measured temperature (the true die
temperature is not observable). The disturbance starts at the first FAN>0
event of the run. Yaw drift uses the real gyro z: bias averaged over 3 s
after the gate (as the robot firmware's INS_CALIBRATION_MS), then integrated.
"""
import argparse
import os
import re
import sys

import numpy as np
import pandas as pd

from data import fan_events, load_run, run_dirs
from metrics import BAND, GATE_N, STEADY_WINDOW, ready_time, temp_metrics  # noqa: F401 (re-exported for replay.py)
from protocol import CPU_HZ

CAL_S, YAW_WINDOW = 3.0, 300.0


def disturbance_time(run):
    """First FAN>0 event, or None."""
    fans = [e for e in fan_events(run) if e[1] > 0]
    return fans[0][0] if fans else None


def run_metrics(run, r_heater=None):
    c, g, sp = run["C"], run["G"], run["sp"]
    t_end = run["meta"]["run"]["duration_s"]
    # Only the run window: rows after it are the heater-off tail while the
    # script stops the board and closes the files.
    c = c[(c["t"] >= 0) & (c["t"] < t_end)]
    g = g[(g["t"] >= 0) & (g["t"] < t_end)]
    t, y = c["t"].to_numpy(), c["temp"].to_numpy()
    t_dist = disturbance_time(run)
    m = {"id": run["id"], "dir": os.path.basename(run["dir"]),
         "status": run["meta"].get("status") or "incomplete: meta.json has no status (host crashed mid-run)"}
    m.update(temp_metrics(t, y, sp, t_dist, t_end))
    # What the board can show of the steady state (docs/09, 3.5): share of readings off
    # the setpoint, and actuator activity as sim/sim.py u_tv_per_min. u comes from the
    # C lines, one per sensor update, so for the vendor loop (every 1 ms) it undercounts.
    end_pre = t_dist if t_dist is not None else t_end
    st = (t >= end_pre - STEADY_WINDOW) & (t < end_pre)
    m["off_sp_frac"] = float(np.mean(np.abs(y[st] - sp) > 1e-6)) if st.any() else np.nan
    u = c["u"].to_numpy()[st]
    m["u_tv_per_min"] = float(np.abs(np.diff(u)).sum() / (STEADY_WINDOW / 60.0)) if u.size > 1 else np.nan
    if t_dist is None:
        t_dist = t_end

    tg = g["t"].to_numpy()
    dtg = np.diff(tg, prepend=tg[0])
    v2d = (g["duty"] * g["vbat"] ** 2).to_numpy()
    m["duty_V2_s"] = float(np.sum(v2d * dtg))
    m["energy_Wh"] = m["duty_V2_s"] / r_heater / 3600.0 if r_heater else np.nan

    m["ready_s"] = ready_time(t, y, sp)
    m["yaw_drift_deg"] = np.nan
    if not np.isnan(m["ready_s"]) and m["ready_s"] + CAL_S + YAW_WINDOW <= t_dist:
        gz = g["gz_dps"].to_numpy()
        cal = (tg >= m["ready_s"]) & (tg < m["ready_s"] + CAL_S)
        win = (tg >= m["ready_s"] + CAL_S) & (tg < m["ready_s"] + CAL_S + YAW_WINDOW)
        yaw = np.cumsum((gz[win] - gz[cal].mean()) * dtg[win])
        m["yaw_drift_deg"] = float(np.abs(yaw).max())

    ctrl_rows = c[(c["mode"] == 3)]
    if len(ctrl_rows):
        us = ctrl_rows["cycles"].to_numpy() / CPU_HZ * 1e6
        m["ctrl_us_median"] = float(np.median(us))
        m["ctrl_us_max"] = float(us.max())
        m["ctrl_n"] = int(len(us))
    else:
        m["ctrl_us_median"] = m["ctrl_us_max"] = np.nan
        m["ctrl_n"] = 0
    m["vbat_mean"] = float(g["vbat"].mean())
    # One C line per 1.28 s sensor update: a longer gap means lines lost on the link.
    m["c_max_gap_s"] = float(np.diff(t).max()) if len(t) > 1 else np.nan
    return m


TEST_COLS = ["ready_s", "ss_rms_K", "off_sp_frac", "u_tv_per_min", "dist_max_K"]
PAIRED_COLS = ["ss_rms_K", "u_tv_per_min", "ready_s", "settle_s", "overshoot_K", "ss_mean_K",
               "off_sp_frac", "energy_Wh"]


def block_of(run_dir_name):
    """Repeat index from run_plan's NN_<id>_r<rep>[_a<attempt>] folder name."""
    m = re.search(r"_r(\d+)(?:_a\d+)?$", run_dir_name)
    return int(m.group(1)) if m else None


def paired(ok, ref, cols=PAIRED_COLS, level=0.95):
    """Within-block differences (configuration minus ref): mean, t interval and the
    individual differences. Only blocks where both runs are ok enter a pair."""
    from scipy.stats import t as student
    if ref not in set(ok["id"]):
        return ""
    ok = ok.assign(block=[block_of(d) for d in ok["dir"]])
    base = ok[ok["id"] == ref].set_index("block")
    lines = [f"Paired within-block differences, configuration minus {ref}: mean [{level:.0%} t interval] "
             "(number of pairs); individual differences in block order below the table.", "",
             "| config | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    detail = []
    for cfg, grp in ok[ok["id"] != ref].groupby("id"):
        grp = grp.set_index("block")
        cells = []
        for k in cols:
            d = (grp[k] - base[k].reindex(grp.index)).dropna().sort_index()
            if len(d) < 2:
                cells.append(f"— ({len(d)})")
                continue
            half = student.ppf(0.5 + level / 2, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))
            cells.append(f"{d.mean():.3g} [{d.mean() - half:.3g}, {d.mean() + half:.3g}] ({len(d)})")
            detail.append(f"- {cfg} {k}: " + ", ".join(f"r{b} {v:.3g}" for b, v in d.items()))
        lines.append(f"| {cfg} | " + " | ".join(cells) + " |")
    return "\n".join(lines + [""] + detail)


def compare(ok, ref):
    """Two-sided Mann-Whitney p of every configuration against ref. With n runs per
    side the smallest attainable p is 2 / C(2n, n): 0.10 at n = 3, 0.029 at n = 4."""
    from scipy.stats import mannwhitneyu
    if ref not in set(ok["id"]):
        return ""
    lines = [f"Mann-Whitney U, two-sided, against {ref}: p (median of the configuration / of {ref})", "",
             "| config | n | " + " | ".join(TEST_COLS) + " |", "|---" * (len(TEST_COLS) + 2) + "|"]
    base = ok[ok["id"] == ref]
    for cfg, grp in ok[ok["id"] != ref].groupby("id"):
        cells = []
        for k in TEST_COLS:
            a, b = grp[k].dropna().to_numpy(), base[k].dropna().to_numpy()
            if len(a) < 2 or len(b) < 2:
                cells.append("—")
                continue
            # Exact for small samples: with ties scipy otherwise switches to the normal
            # approximation, which at n = 3 reports p ~ 0.05, below the attainable 0.10.
            method = "exact" if max(len(a), len(b)) <= 8 else "asymptotic"
            p = mannwhitneyu(a, b, alternative="two-sided", method=method).pvalue
            cells.append(f"{p:.3g} ({np.median(a):.3g} / {np.median(b):.3g})")
        lines.append(f"| {cfg} | {len(grp)} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--r-heater", type=float, help="measured heater resistance, ohm")
    ap.add_argument("--out", help="output folder (default: first session)")
    ap.add_argument("--ref", default="PI+FF", help="configuration the others are tested against")
    ap.add_argument("--paired", help="also report within-block differences against this configuration")
    args = ap.parse_args()

    rows = [run_metrics(load_run(d), args.r_heater) for d in run_dirs(args.paths)]
    if not rows:
        raise SystemExit("no runs found")
    df = pd.DataFrame(rows)
    out = args.out or (args.paths[0] if os.path.isdir(args.paths[0]) else ".")
    os.makedirs(out, exist_ok=True)
    df.to_csv(os.path.join(out, "runs_metrics.csv"), index=False)

    cols = ["settle_s", "overshoot_K", "ss_mean_K", "ss_rms_K", "dist_max_K", "dist_rms_K",
            "energy_Wh", "ready_s", "yaw_drift_deg", "off_sp_frac", "u_tv_per_min",
            "ctrl_us_median", "ctrl_us_max", "ctrl_n"]
    ok = df[df["status"] == "ok"]
    agg = ok.groupby("id")[cols].agg(["mean", "std", "count"])
    agg.to_csv(os.path.join(out, "config_summary.csv"))
    runs_per_cfg = ok.groupby("id").size()
    lines = ["| config | n | " + " | ".join(cols) + " |", "|---" * (len(cols) + 2) + "|"]
    for cfg, r in agg.iterrows():
        n = int(runs_per_cfg[cfg])
        cells = [f"{r[(k, 'mean')]:.3g} ± {r[(k, 'std')]:.2g}" if not np.isnan(r[(k, "mean")]) else "—"
                 for k in cols]
        lines.append(f"| {cfg} | {n} | " + " | ".join(cells) + " |")
    with open(os.path.join(out, "config_summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    tests = compare(ok, args.ref)
    if tests:
        with open(os.path.join(out, "config_tests.md"), "w", encoding="utf-8") as f:
            f.write(tests + "\n")
        print("\n" + tests)
    if args.paired:
        text = paired(ok, args.paired)
        with open(os.path.join(out, "config_paired.md"), "w", encoding="utf-8") as f:
            f.write(text + "\n")
        print("\n" + text)
    bad = df[df["status"] != "ok"]
    if len(bad):
        print(f"\n{len(bad)} run(s) not ok and excluded:", bad[["dir", "status"]].to_string(index=False))


if __name__ == "__main__":
    main()
