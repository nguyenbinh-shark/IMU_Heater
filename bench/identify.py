"""Grey-box identification of the sim/plant.py thermal model from open-loop runs
(E1 steps, E2 fan), plus a per-step FOPDT fit.

    python identify.py --fit ../data/<E1>/00_* ../data/<E1>/01_* ../data/<E1>/02_* \
                       --val ../data/<E1>/03_staircase_val_r0 --fan ../data/<E2> \
                       --r-heater 28.8 --out ../data/identified

Fitted: c_h, c_b, r_hi, r_ha, r_hb, r_ba, p_self (shared), k_fan when a run
uses the fan, and one ambient temperature per run unless --t-amb is given.
c_i stays at its default: with 1.28 s / 0.125 K sampling only r_hi*c_i is
visible. Without fan runs, p_self and the ambient temperature are confounded
(only their combined idle equilibrium is identifiable).
"""
import argparse
import json
import os
import sys
from dataclasses import replace

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import least_squares

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "sim"))
from plant import PlantParams, ThermalPlant  # noqa: E402

from data import held, load_run, run_dirs  # noqa: E402

DT = 0.64
PHYS = ["c_h", "c_b", "r_hi", "r_ha", "r_hb", "r_ba", "p_self"]


def prepare(run, r_heater):
    g, c = run["G"], run["C"]
    tg = g["t"].to_numpy()
    grid = np.arange(tg[0], tg[-1], DT)
    duty = held(grid, tg, g["duty"].to_numpy())
    vbat = held(grid, tg, g["vbat"].to_numpy())
    fan = held(grid, tg, g["fan"].to_numpy())
    return {"id": run["id"], "dir": run["dir"], "grid": grid, "p": duty * vbat ** 2 / r_heater,
            "fan": np.round(fan, 3), "tc": c["t"].to_numpy(), "y": c["temp"].to_numpy()}


def simulate(d, params, t_amb, k_fan):
    plant = ThermalPlant(params)
    x = plant.steady_state(0.0, t_amb, 1.0 + k_fan * d["fan"][0])
    out = np.empty(len(d["grid"]))
    mats = {}
    for k, (p, f) in enumerate(zip(d["p"], d["fan"])):
        if f not in mats:
            mats[f] = plant._discrete(1.0 + k_fan * f, DT)
        ad, bd = mats[f]
        out[k] = x[1]
        x = ad @ x + bd @ np.array([p, params.p_self, t_amb])
    return np.interp(d["tc"], d["grid"], out)


def fit_percent(y, yh):
    return 100.0 * (1.0 - np.linalg.norm(y - yh) / np.linalg.norm(y - y.mean()))


def unpack(theta, n_runs, with_fan, t_amb_fixed):
    base = PlantParams()
    phys = dict(zip(PHYS, np.exp(theta[:len(PHYS)])))
    k = len(PHYS)
    k_fan = 0.0
    if with_fan:
        k_fan = float(theta[k])
        k += 1
    t_amb = [t_amb_fixed] * n_runs if t_amb_fixed is not None else list(theta[k:k + n_runs])
    return replace(base, **phys), k_fan, t_amb


def fopdt(d, t_step=None):
    """Single step: y = y0 + K*P*(1 - exp(-(t - ts - L)/tau)) for t > ts + L."""
    from scipy.optimize import curve_fit
    k_on = np.flatnonzero(d["p"] > 1e-6)
    if not len(k_on):
        return None
    ts, p = d["grid"][k_on[0]], float(np.median(d["p"][k_on]))

    def f(t, y0, kk, tau, lag):
        s = np.clip(t - ts - lag, 0, None)
        return y0 + kk * p * (1 - np.exp(-s / tau))
    try:
        (y0, kk, tau, lag), _ = curve_fit(f, d["tc"], d["y"], p0=[d["y"][0], 20.0, 100.0, 3.0],
                                          bounds=([-50, 0.1, 1, 0], [100, 500, 5000, 120]))
    except RuntimeError:
        return None
    yh = f(d["tc"], y0, kk, tau, lag)
    return {"run": d["id"], "P_W": p, "K_K_per_W": kk, "tau_s": tau, "L_s": lag,
            "fit_pct": fit_percent(d["y"], yh)}


def plot(d, yh, fp, path, title):
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 5.5), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    tm = d["tc"] / 60.0
    a1.plot(tm, d["y"], ".", ms=2.5, color="#8a8984", label="measured (BMI088)")
    a1.plot(tm, yh, color="#2a78d6", lw=1.6, label=f"model (fit {fp:.1f} %)")
    a1.set_ylabel("IMU temperature (°C)")
    a1.legend(frameon=False, fontsize=9)
    a1.set_title(title, fontsize=11)
    a2.plot(tm, d["y"] - yh, color="#52514e", lw=0.8)
    a2.axhspan(-0.0625, 0.0625, color="#52514e", alpha=0.08, lw=0)
    a2.set_ylabel("residual (K)")
    a2.set_xlabel("time (min)")
    for ax in (a1, a2):
        ax.grid(True, color="#e4e3df", lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor="#fcfcfb")
    plt.close(fig)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--fit", nargs="+", required=True, help="runs/sessions used for fitting")
    ap.add_argument("--val", nargs="*", default=[], help="runs/sessions held out for validation")
    ap.add_argument("--r-heater", type=float, required=True, help="measured heater resistance, ohm")
    ap.add_argument("--t-amb", type=float, help="fix the ambient temperature (degC) for all runs")
    ap.add_argument("--out", default="identified")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    fit_runs = [prepare(load_run(d), args.r_heater) for d in run_dirs(args.fit)]
    val_runs = [prepare(load_run(d), args.r_heater) for d in run_dirs(args.val)]
    with_fan = any(d["fan"].max() > 0 for d in fit_runs)
    n = len(fit_runs)

    base = PlantParams()
    theta0 = list(np.log([getattr(base, k) for k in PHYS]))
    lo, hi = [np.log(1e-3)] * len(PHYS), [np.log(1e4)] * len(PHYS)
    if with_fan:
        theta0.append(1.0); lo.append(0.0); hi.append(20.0)
    if args.t_amb is None:
        for d in fit_runs:
            theta0.append(d["y"][0] - 5.0); lo.append(-10.0); hi.append(60.0)

    def resid(theta):
        params, k_fan, t_amb = unpack(theta, n, with_fan, args.t_amb)
        return np.concatenate([simulate(d, params, ta, k_fan) - d["y"] for d, ta in zip(fit_runs, t_amb)])

    sol = least_squares(resid, theta0, bounds=(lo, hi), x_scale="jac", max_nfev=400)
    params, k_fan, t_amb = unpack(sol.x, n, with_fan, args.t_amb)

    report = {"params": {k: getattr(params, k) for k in PHYS + ["c_i", "r_heater"]},
              "k_fan": k_fan, "r_heater_measured": args.r_heater, "runs": []}
    report["params"]["r_heater"] = args.r_heater
    for d, ta in zip(fit_runs, t_amb):
        yh = simulate(d, params, ta, k_fan)
        fp = fit_percent(d["y"], yh)
        report["runs"].append({"run": d["id"], "set": "fit", "t_amb": ta, "fit_pct": fp,
                               "rmse_K": float(np.sqrt(np.mean((d["y"] - yh) ** 2)))})
        plot(d, yh, fp, os.path.join(args.out, f"fit_{os.path.basename(d['dir'])}.png"), f"fit: {d['id']}")
    for d in val_runs:
        # Validation runs get their own ambient from the first sample (idle equilibrium):
        # solve the 1-D offset only, never the physical parameters.
        ta = args.t_amb
        if ta is None:
            r1 = least_squares(lambda a: simulate(d, params, a[0], k_fan) - d["y"], [d["y"][0] - 5.0])
            ta = float(r1.x[0])
        yh = simulate(d, params, ta, k_fan)
        fp = fit_percent(d["y"], yh)
        report["runs"].append({"run": d["id"], "set": "validation", "t_amb": ta, "fit_pct": fp,
                               "rmse_K": float(np.sqrt(np.mean((d["y"] - yh) ** 2)))})
        plot(d, yh, fp, os.path.join(args.out, f"val_{os.path.basename(d['dir'])}.png"), f"validation: {d['id']}")
    report["fopdt"] = [r for r in (fopdt(d) for d in fit_runs) if r]

    with open(os.path.join(args.out, "identified_params.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report["params"], indent=1), "\nk_fan", round(k_fan, 3))
    for r in report["runs"]:
        print(f"{r['set']:10s} {r['run']:16s} fit {r['fit_pct']:6.2f} %  rmse {r['rmse_K']:.3f} K  T_amb {r['t_amb']:.2f}")
    for r in report["fopdt"]:
        print(f"FOPDT {r['run']:16s} K {r['K_K_per_W']:.2f} K/W  tau {r['tau_s']:.0f} s  L {r['L_s']:.1f} s  fit {r['fit_pct']:.1f} %")
    print("wrote", os.path.join(args.out, "identified_params.json"))


if __name__ == "__main__":
    main()
