"""Controlled offline simulation probes for HAC's sim-to-real gap.

No parameter tuning, firmware changes, or hardware access. Noise probes are
synthetic sensitivity experiments, not estimates of physical sensor noise.
"""
import argparse
from collections import deque
from dataclasses import replace
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.signal import dlsim
from scipy.optimize import lsq_linear

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "sim"), str(ROOT / "bench")]
from controllers import TUNABLE
from plant import ThermalPlant, load_plant, heater_power, Bmi088TempSensor
from scenarios import COLD_START_25
from sim import simulate, metrics
from data import load_run, held
from metrics import temp_metrics, ready_time

FAMS = ["PI", "HACpurePI4H", "FuzzypurePI4H", "HACpure"]
PLANT_FILE = ROOT / "data/identified/20261022_231653/identified_params.json"
PARAM_FILE = ROOT / "sim/results/pure_pi4h_fc/tuned_params.json"


def probe(name, vector, p, *, initial="cold", pwm=False, noise=0., seed=0,
          rate_scale=1., phase=0., dt=.32):
    plant = ThermalPlant(p)
    ctrl = TUNABLE[name](vector)
    ctrl.reset(40.)
    if name in ("HACpurePI4H", "FuzzypurePI4H"):
        original = ctrl.rate.update
        ctrl.rate.update = lambda y: rate_scale * original(y)
    ambient = 25. if initial == "cold" else 26.
    x = np.full(3, ambient) if initial == "cold" else plant.steady_state(0., ambient)
    sensor = Bmi088TempSensor(phase)
    rng = np.random.default_rng(seed)
    lag = p.sensor_delay / dt
    li, lw = int(lag), lag - int(lag)
    history = deque([x[1]] * (li + 2), maxlen=li + 2)
    t = np.arange(int(round(900. / dt))) * dt
    T, Y, U, NEW = [], [], [], []
    u = 0.
    for ti in t:
        history.appendleft(x[1])
        sensed = (1-lw)*history[li] + lw*history[li+1]
        # Draw perturbation only when the ideal sensor is due to refresh.
        sensed += rng.normal(0, noise) if ti + 1e-9 >= sensor.next_t or sensor.value is None else 0.
        new, y = sensor.sample(ti, sensed)
        if new:
            u = ctrl.update(y, True)
        duty, power = heater_power(u, 24., p, False)
        if pwm:
            duty = np.floor(duty*10000 + .5)/10000
            power = duty * 24.**2 / p.r_heater
        T.append(x[1]); Y.append(y); U.append(u); NEW.append(new)
        x = plant.step(x, power, ambient, 1., dt)
    trace = {"t": t, "T": np.array(T), "y": np.array(Y), "u": np.array(U),
             "new": np.array(NEW), "P": np.zeros(len(t))}
    m = metrics(trace, COLD_START_25)
    ix = trace["new"]
    qm = temp_metrics(t[ix], trace["y"][ix], 40., None, 900.)
    result = {"id": name, "initial": initial, "pwm": pwm, "noise_K": noise,
              "seed": seed, "rate_scale": rate_scale, "phase_s": phase,
              "true_rms_K": m["ss_rms_K"], "sensor_rms_K": qm["ss_rms_K"],
              "Au": m["u_tv_per_min"], "ready_s": ready_time(t[ix], trace["y"][ix], 40.),
              "overshoot_K": qm["overshoot_K"]}
    return result, trace


def forced_model(run, p):
    """Best-case within-run model residual; fitted offsets are not validation.

    Replay measured heater power through unchanged identified dynamics. Fit
    initial node temperatures and constant ambient on the whole trace, giving
    the fixed model every chance to explain the observed dynamics.
    """
    g = run["G"]
    c = run["C"]
    c = c[(c.t >= .5) & (c.t < 899.5)]
    grid = np.arange(0., 900.02, .02)
    duty = held(grid, g.t.to_numpy(), g.duty.to_numpy())
    voltage = held(grid, g.t.to_numpy(), g.vbat.to_numpy())
    power = duty * voltage**2 / 47.1
    plant = ThermalPlant(p)
    ad, bd = plant._discrete(1., .02)
    # Columns: measured heater, constant self heat, unknown constant ambient.
    C = np.array([[0., 1., 0.]])
    D = np.zeros((1, 3))
    system = (ad, bd, C, D, .02)
    _, base, _ = dlsim(system, np.c_[power, np.full(len(grid), p.p_self), np.zeros(len(grid))])
    cols = []
    zeros = np.zeros((len(grid), 3))
    for j in range(3):
        _, response, _ = dlsim(system, zeros, x0=np.eye(3)[j])
        cols.append(response[:, 0])
    inp = zeros.copy(); inp[:, 2] = 1.
    _, response, _ = dlsim(system, inp)
    cols.append(response[:, 0])
    tc = c.t.to_numpy()
    query = tc - p.sensor_delay
    X = np.column_stack([np.interp(query, grid, col) for col in cols])
    base_c = np.interp(query, grid, base[:, 0])
    opt = lsq_linear(X, c.temp.to_numpy() - base_c,
                     bounds=([20., 20., 20., 15.], [45., 45., 45., 35.]))
    predicted = base_c + X @ opt.x
    residual = c.temp.to_numpy()-predicted
    ss = tc >= 600
    mse = np.mean(residual[ss]**2)
    out = {"t": tc, "measured_K": c.temp.to_numpy(), "model_K": predicted,
           "residual_K": residual}
    summary = {"run": Path(run["dir"]).name, "id": run["id"],
               "residual_rmse_all_K": float(np.sqrt(np.mean(residual**2))),
               "residual_rmse_steady_K": float(np.sqrt(mse)),
               "fitted_h0_K": opt.x[0], "fitted_i0_K": opt.x[1], "fitted_b0_K": opt.x[2],
               "fitted_ambient_K": opt.x[3]}
    # Exploratory within-run refit of only heater gain and output delay. It
    # cannot serve as validation: both are estimated on the evaluated trace.
    self_input = zeros.copy(); self_input[:, 1] = p.p_self
    _, self_response, _ = dlsim(system, self_input)
    self_y = self_response[:, 0]
    heater_y = base[:, 0] - self_y
    best = None
    fit_mask = tc >= 4.
    for delay in np.arange(0., 3.01, .1):
        q = tc-delay
        design = np.column_stack([np.interp(q, grid, col) for col in cols] +
                                 [np.interp(q, grid, heater_y)])
        off = np.interp(q, grid, self_y)
        fit = lsq_linear(design[fit_mask], c.temp.to_numpy()[fit_mask]-off[fit_mask],
                         bounds=([20.,20.,20.,15.,.5], [45.,45.,45.,35.,1.5]))
        pred = off + design @ fit.x
        rss = np.mean((pred[fit_mask]-c.temp.to_numpy()[fit_mask])**2)
        if best is None or rss < best[0]:
            best = (rss, delay, fit.x[-1], pred)
    summary.update(refit_delay_s=best[1], refit_heater_gain=best[2],
                   refit_rmse_all_K=float(np.sqrt(best[0])),
                   refit_rmse_steady_K=float(np.sqrt(np.mean((c.temp.to_numpy()[ss]-best[3][ss])**2))))
    out["refit_model_K"] = best[3]
    return summary, pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--forced", action="store_true")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    tuned = json.loads(PARAM_FILE.read_text())
    p, _ = load_plant(PLANT_FILE)
    rows = []
    for name in FAMS:
        vector = tuned["controllers"][name]["params"]
        for initial, pwm in [("cold", False), ("cold", True), ("hot", False), ("hot", True)]:
            row, trace = probe(name, vector, p, initial=initial, pwm=pwm)
            rows.append(row)
            if initial == "cold" and not pwm:
                original = simulate(TUNABLE[name](vector), COLD_START_25, p, False)
                assert np.max(np.abs(original["T"]-trace["T"])) < 1e-10
            pd.DataFrame({k: trace[k] for k in ["t", "T", "y", "u", "new"]}).to_csv(
                args.out / f"sim_{name}_{initial}_{'pwm' if pwm else 'ideal'}.csv", index=False)
    for name in ["HACpurePI4H", "FuzzypurePI4H", "PI"]:
        vector = tuned["controllers"][name]["params"]
        for noise in [0., .03, .06, .10]:
            for scale in ([1.] if name == "PI" else [1., .5, 0.]):
                for seed in range(3):
                    row, _ = probe(name, vector, p, initial="hot", pwm=True,
                                   noise=noise, rate_scale=scale, seed=seed)
                    rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(args.out / "simulation_probes.csv", index=False)
    print(df.groupby(["id", "initial", "pwm", "noise_K", "rate_scale"])[
        ["true_rms_K", "sensor_rms_K", "Au", "ready_s"]].mean().round(5).to_string(), flush=True)
    if args.forced:
        manifest = json.loads((args.out / "manifest.json").read_text())
        session = ROOT / "data/20261023_134657_E3a_4fam_noFF_24V"
        summaries = []
        for name in manifest["selected"]:
            summary, trace = forced_model(load_run(str(session/name)), p)
            trace.to_csv(args.out / f"{name}_forced_model.csv", index=False)
            summaries.append(summary)
            print("FORCED", json.dumps(summary), flush=True)
        pd.DataFrame(summaries).to_csv(args.out / "forced_model_summary.csv", index=False)


if __name__ == "__main__":
    main()
