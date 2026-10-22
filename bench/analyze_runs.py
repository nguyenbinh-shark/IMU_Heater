"""Closed-loop metrics for E3 runs, per run and as mean ± std per configuration.

    python analyze_runs.py ../data/<session> [more sessions] --r-heater 28.8

Metrics follow sim/sim.py but use the measured temperature (the true die
temperature is not observable). The disturbance starts at the first FAN>0
event of the run. Yaw drift uses the real gyro z: bias averaged over 3 s
after the gate (as the robot firmware's INS_CALIBRATION_MS), then integrated.
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

from data import fan_events, load_run, run_dirs
from protocol import CPU_HZ

BAND, GATE_N, STEADY_WINDOW = 0.5, 5, 300.0
CAL_S, YAW_WINDOW = 3.0, 300.0


def disturbance_time(run):
    """First FAN>0 event, or None."""
    fans = [e for e in fan_events(run) if e[1] > 0]
    return fans[0][0] if fans else None


def temp_metrics(t, y, sp, t_dist, t_end):
    """Settling / steady / disturbance metrics of a temperature trace (t >= 0)."""
    end_pre = t_dist if t_dist is not None else t_end
    pre = t < end_pre
    e = y - sp
    m = {"overshoot_K": float(max(e[pre].max(), 0.0)) if pre.any() else np.nan}
    outside = np.flatnonzero(pre & (np.abs(e) > BAND))
    last = outside[-1] if outside.size else -1
    m["settle_s"] = float(t[last + 1]) if last + 1 < pre.sum() else np.nan
    st = pre & (t >= end_pre - STEADY_WINDOW)
    m["ss_mean_K"] = float(e[st].mean()) if st.any() else np.nan
    m["ss_rms_K"] = float(np.sqrt(np.mean(e[st] ** 2))) if st.any() else np.nan
    post = t >= end_pre
    has = t_dist is not None and post.any()
    m["dist_max_K"] = float(np.abs(e[post]).max()) if has else np.nan
    m["dist_rms_K"] = float(np.sqrt(np.mean(e[post] ** 2))) if has else np.nan
    return m


def run_metrics(run, r_heater=None):
    c, g, sp = run["C"], run["G"], run["sp"]
    t_end = run["meta"]["run"]["duration_s"]
    # Only the run window: rows after it are the heater-off tail while the
    # script stops the board and closes the files.
    c = c[(c["t"] >= 0) & (c["t"] < t_end)]
    g = g[(g["t"] >= 0) & (g["t"] < t_end)]
    t, y = c["t"].to_numpy(), c["temp"].to_numpy()
    t_dist = disturbance_time(run)
    m = {"id": run["id"], "dir": os.path.basename(run["dir"]), "status": run["meta"].get("status")}
    m.update(temp_metrics(t, y, sp, t_dist, t_end))
    if t_dist is None:
        t_dist = t_end

    tg = g["t"].to_numpy()
    dtg = np.diff(tg, prepend=tg[0])
    v2d = (g["duty"] * g["vbat"] ** 2).to_numpy()
    m["duty_V2_s"] = float(np.sum(v2d * dtg))
    m["energy_Wh"] = m["duty_V2_s"] / r_heater / 3600.0 if r_heater else np.nan

    run_in = 0
    m["ready_s"] = np.nan
    for ti, yi in zip(t, y):
        run_in = run_in + 1 if abs(yi - sp) <= BAND else 0
        if run_in >= GATE_N:
            m["ready_s"] = float(ti)
            break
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
    else:
        m["ctrl_us_median"] = m["ctrl_us_max"] = np.nan
    m["vbat_mean"] = float(g["vbat"].mean())
    return m


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--r-heater", type=float, help="measured heater resistance, ohm")
    ap.add_argument("--out", help="output folder (default: first session)")
    args = ap.parse_args()

    rows = [run_metrics(load_run(d), args.r_heater) for d in run_dirs(args.paths)]
    if not rows:
        raise SystemExit("no runs found")
    df = pd.DataFrame(rows)
    out = args.out or (args.paths[0] if os.path.isdir(args.paths[0]) else ".")
    os.makedirs(out, exist_ok=True)
    df.to_csv(os.path.join(out, "runs_metrics.csv"), index=False)

    cols = ["settle_s", "overshoot_K", "ss_mean_K", "ss_rms_K", "dist_max_K", "dist_rms_K",
            "energy_Wh", "ready_s", "yaw_drift_deg", "ctrl_us_median", "ctrl_us_max"]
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
    bad = df[df["status"] != "ok"]
    if len(bad):
        print(f"\n{len(bad)} run(s) not ok and excluded:", bad[["dir", "status"]].to_string(index=False))


if __name__ == "__main__":
    main()
