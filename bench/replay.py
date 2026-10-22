"""Closed-loop sim vs real: replay a CTRL/EXT run on the identified model with
the logged supply voltage and fan schedule, then compare temperature traces
and the closed-loop metrics (settling, overshoot, disturbance peak) side by side.
NRMSE "fit %" is not reported: a regulated trace has almost no variance, so a
1-2 s timing offset during warm-up would dominate it.

    python replay.py ../data/<E3 session> --plant ../data/identified/identified_params.json
"""
import argparse
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import brentq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "sim"))
from controllers import TUNABLE, VendorBaseline  # noqa: E402
from plant import Bmi088TempSensor, ThermalPlant, heater_power, load_plant  # noqa: E402

from analyze_runs import disturbance_time, temp_metrics  # noqa: E402
from data import held, load_run, run_dirs  # noqa: E402

DT = 0.32
REGULATION_FROM_S = 120.0   # rmse after warm-up, where small timing offsets don't dominate


def replay(run, params, k_fan):
    meta, g, c = run["meta"], run["G"], run["C"]
    tg = g["t"].to_numpy()
    plant = ThermalPlant(params)
    # Ambient from the idle temperature at t = 0 (idle equilibrium before the run).
    y0 = float(c[c["t"] <= 0]["temp"].iloc[-1]) if (c["t"] <= 0).any() else float(c["temp"].iloc[0])
    fan0 = float(held([0.0], tg, g["fan"].to_numpy())[0])
    air0 = 1.0 + k_fan * fan0
    t_amb = brentq(lambda a: plant.steady_state(0.0, a, air0)[1] - y0, -20, 60)
    x = plant.steady_state(0.0, t_amb, air0)

    name = meta["controller"]
    ctrl = VendorBaseline() if name == "Vendor" else TUNABLE[name](meta["params"])
    ctrl.reset(run["sp"])
    first_c = c[c["t"] >= 0]["t"].iloc[0]
    sensor = Bmi088TempSensor(phase=float(first_c % 1.28))
    grid = np.arange(0.0, meta["run"]["duration_s"], DT)
    v = held(grid, tg, g["vbat"].to_numpy())
    fan = held(grid, tg, g["fan"].to_numpy())
    sp_ev = [(t, float(cmd.split()[1])) for t, cmd in meta["run"].get("events", []) if cmd.startswith("SP")]
    out, u = np.empty(len(grid)), 0.0
    for k, t in enumerate(grid):
        while sp_ev and t >= sp_ev[0][0]:
            ctrl.sp = sp_ev.pop(0)[1]
        new, y = sensor.sample(t, x[1])
        if new or ctrl.every_call:
            u = ctrl.update(y, new)
        _, p = heater_power(u, v[k], params, meta["ff"])
        out[k] = x[1]
        x = plant.step(x, p, t_amb, 1.0 + k_fan * fan[k], DT)
    return grid, out, t_amb


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--plant", required=True, help="identified_params.json")
    ap.add_argument("--out")
    args = ap.parse_args()
    params, k_fan = load_plant(args.plant)
    k_fan = k_fan or 0.0
    out = args.out or os.path.join(args.paths[0], "replay")
    os.makedirs(out, exist_ok=True)
    rows = []
    for d in run_dirs(args.paths):
        run = load_run(d)
        if run["meta"]["mode"] not in ("CTRL", "EXT"):
            continue
        grid, sim_T, t_amb = replay(run, params, k_fan)
        c = run["C"]
        c = c[(c["t"] >= 0) & (c["t"] < run["meta"]["run"]["duration_s"])]
        tc = c["t"].to_numpy()
        meas = c["temp"].to_numpy()
        # Compare what the board would have reported: sim die temperature, quantised.
        sim_at = np.round(np.interp(tc, grid, sim_T) / 0.125) * 0.125
        t_end, t_dist = run["meta"]["run"]["duration_s"], disturbance_time(run)
        m_real = temp_metrics(tc, meas, run["sp"], t_dist, t_end)
        m_sim = temp_metrics(tc, sim_at, run["sp"], t_dist, t_end)
        reg = tc >= REGULATION_FROM_S
        row = {"run": os.path.basename(d), "id": run["id"], "t_amb": t_amb,
               "rmse_K": float(np.sqrt(np.mean((meas - sim_at) ** 2))),
               "rmse_regulation_K": float(np.sqrt(np.mean((meas[reg] - sim_at[reg]) ** 2)))}
        for k in ("settle_s", "overshoot_K", "ss_rms_K", "dist_max_K"):
            row[k + "_real"], row[k + "_sim"] = m_real[k], m_sim[k]
        rows.append(row)
        fig, ax = plt.subplots(figsize=(8, 3.6))
        ax.plot(tc / 60, meas, ".", ms=2.5, color="#8a8984", label="measured")
        ax.plot(grid / 60, sim_T, color="#2a78d6", lw=1.5, label="sim replay")
        ax.set_xlabel("time (min)")
        ax.set_ylabel("IMU temperature (°C)")
        ax.set_title(f"{run['id']}  ({os.path.basename(d)})", fontsize=10)
        ax.legend(frameon=False, fontsize=9)
        ax.grid(True, color="#e4e3df", lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        fig.tight_layout()
        fig.savefig(os.path.join(out, f"{os.path.basename(d)}.png"), dpi=150, facecolor="#fcfcfb")
        plt.close(fig)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(out, "replay.csv"), index=False)
    cols = ["id", "rmse_regulation_K"] + [f"{k}_{s}" for k in ("settle_s", "overshoot_K", "dist_max_K")
                                         for s in ("real", "sim")]
    print(df[cols].round(3).to_string(index=False))
    print("wrote", out)


if __name__ == "__main__":
    main()
