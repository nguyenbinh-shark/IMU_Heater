"""Load run directories written by run_plan.py."""
import glob
import json
import os

import numpy as np
import pandas as pd

from protocol import GYRO_SCALE, HEATER_ARR, temp_c


def load_run(run_dir):
    with open(os.path.join(run_dir, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    t0 = meta.get("device_t0_s", 0.0)
    g = pd.read_csv(os.path.join(run_dir, "G.csv"))
    c = pd.read_csv(os.path.join(run_dir, "C.csv"))
    ev = pd.read_csv(os.path.join(run_dir, "events.csv"))
    for df in (g, c):
        df["t"] = df["t_ms"] / 1000.0 - t0
        df["temp"] = temp_c(df["traw"])
        df["duty"] = df["duty_cnt"] / HEATER_ARR
        df["vbat"] = df["vbat_mV"] / 1000.0
    g["fan"] = g["fan_pm"] / 1000.0
    g["mcu"] = g["mcu_mC"] / 1000.0
    for ax in ("gx", "gy", "gz"):
        g[ax + "_dps"] = g[ax] * GYRO_SCALE
    c["sp"] = c["sp_mK"] / 1000.0
    c["u"] = c["u_ppm"] / 1e6
    ev["t"] = pd.to_numeric(ev["t_ms"], errors="coerce") / 1000.0 - t0
    return {"dir": run_dir, "meta": meta, "G": g, "C": c, "events": ev,
            "id": meta["run"]["id"], "sp": meta["run"].get("sp", 40.0)}


def run_dirs(paths):
    """Expand session or run directories into a sorted list of run directories."""
    out = []
    for p in paths:
        if os.path.exists(os.path.join(p, "meta.json")):
            out.append(p)
        else:
            out += sorted(os.path.dirname(m) for m in glob.glob(os.path.join(p, "*", "meta.json")))
    return out


def fan_events(run):
    """[(t_s, fan_fraction)] from the plan events of a run."""
    out = []
    for t, cmd in run["meta"]["run"].get("events", []):
        w = cmd.split()
        if w[0] == "FAN":
            out.append((float(t), float(w[1])))
    return out


def sp_events(run):
    out = [(0.0, run["sp"])]
    for t, cmd in run["meta"]["run"].get("events", []):
        w = cmd.split()
        if w[0] == "SP":
            out.append((float(t), float(w[1])))
    return out


def held(t_query, t, y):
    """Zero-order hold of samples (t, y) at times t_query."""
    idx = np.searchsorted(t, t_query, side="right") - 1
    return np.asarray(y)[np.clip(idx, 0, len(y) - 1)]
