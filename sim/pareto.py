"""Start-up versus holding trade-off of each controller, independent of cost weights.

The tuning cost (sim.cost) mostly weighs late and steady error, so one tuned
point per controller says little about start-up: a controller can win the cost
by reaching the calibration gate slowly. Here every controller is tuned again
for each limit R on the calibration-ready time (epsilon-constraint): minimise
the same cost subject to ready_s <= R on every TRAIN scenario, by a penalty.
Same optimiser, seed, population and generations for every controller and R.

    python pareto.py --plant ../data/identified/<...>/identified_params.json [--ff]
    python pareto.py --plot-only        # redraw from results/pareto[_ff].json
    python pareto.py ... --os-deadband 0.0625 --results results/os_deadband   # cost variant (tune.py)

Writes <results>/pareto[_ff].json and <results>/paper/fig_pareto[_ff].pdf.
"""
import argparse
import json
import os
import time

import numpy as np
from scipy.optimize import differential_evolution

import paper_style as S
from controllers import TUNABLE
from plant import load_plant
from scenarios import scenario_sets
from sim import cost, metrics, simulate

import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
LIMITS = (15.0, 20.0, 30.0, 45.0, 60.0, 90.0)   # s, calibration-ready limit
PENALTY = 10.0      # cost per unit of relative excess over the limit


def evaluate(x, name, ff, params, train, os_deadband=0.0):
    """(summed cost, worst ready_s, per-scenario metrics) over TRAIN."""
    total, worst, rows = 0.0, 0.0, []
    for scen in train:
        tr = simulate(TUNABLE[name](x), scen, params, ff)
        m = metrics(tr, scen)
        total += cost(tr, scen, os_deadband=os_deadband)
        worst = max(worst, m["ready_s"] if not np.isnan(m["ready_s"]) else scen.duration)
        rows.append({"scenario": scen.name, **m})
    return total, worst, rows


def objective(x, name, ff, params, train, limit, os_deadband):
    total, worst, _ = evaluate(x, name, ff, params, train, os_deadband)
    return total + PENALTY * max(worst - limit, 0.0) / limit


def tune_all(args, params, train):
    out = {"meta": {"maxiter": args.maxiter, "population": args.pop, "seed": args.seed,
                    "evals_each": (args.maxiter + 1) * args.pop, "ff": args.ff, "limits": args.limits,
                    "penalty": PENALTY, "os_deadband": args.os_deadband, "plant_source": args.plant, "train": [s.name for s in train]},
           "points": []}
    for limit in args.limits:
        for name, cls in TUNABLE.items():
            t0 = time.perf_counter()
            rng = np.random.default_rng(args.seed)
            lo, hi = np.array(cls.bounds).T
            init = lo + rng.random((args.pop, len(lo))) * (hi - lo)
            res = differential_evolution(
                objective, cls.bounds, args=(name, args.ff, params, train, limit, args.os_deadband), seed=args.seed,
                maxiter=args.maxiter, init=init, tol=0.0, atol=0.0, polish=False,
                workers=-1, updating="deferred")
            total, worst, rows = evaluate(res.x, name, args.ff, params, train, args.os_deadband)
            point = {"controller": name, "limit_s": limit, "params": [float(v) for v in res.x],
                     "cost": total, "ready_worst_s": worst, "feasible": worst <= limit,
                     "ss_rms_K": float(np.mean([r["ss_rms_K"] for r in rows])),
                     "dist_max_K": float(np.nanmax([r["dist_max_K"] for r in rows])),
                     "overshoot_K": float(max(r["overshoot_K"] for r in rows)),
                     "u_tv_per_min": float(np.mean([r["u_tv_per_min"] for r in rows])),
                     "evals": int(res.nfev), "seconds": round(time.perf_counter() - t0, 1)}
            out["points"].append(point)
            print(f"R<={limit:4.0f}s {name:6s} cost={total:.4f} ready={worst:6.1f}s "
                  f"ss_rms={point['ss_rms_K']:.4f} dist={point['dist_max_K']:.3f} "
                  f"utv={point['u_tv_per_min']:.3f} t={point['seconds']}s", flush=True)
    return out


def figure(doc, path):
    S.apply()
    fig, axs = plt.subplots(1, 2, figsize=(S.COL_W, 1.75))
    for name in TUNABLE:
        pts = sorted((p for p in doc["points"] if p["controller"] == name and p["feasible"]),
                     key=lambda p: p["ready_worst_s"])
        if not pts:
            continue
        st = {k: v for k, v in S.STYLE[name].items() if k != "label"}
        x = [p["ready_worst_s"] for p in pts]
        axs[0].plot(x, [p["cost"] for p in pts], label=S.STYLE[name]["label"], **st)
        axs[1].plot(x, [p["ss_rms_K"] * 1e3 for p in pts], **st)
    axs[0].set_ylabel("Tuning cost")
    axs[1].set_ylabel("Steady RMS error (mK)")
    for ax, letter in zip(axs, "ab"):
        ax.set_xlabel("Calibration-ready time (s)")
        S.panel(ax, letter, x=-0.3)
    axs[0].legend(loc="upper right", fontsize=7)
    return S.save(fig, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plant", help="identified_params.json")
    ap.add_argument("--ff", action="store_true", help="battery feed-forward on (the E3 configurations)")
    ap.add_argument("--maxiter", type=int, default=30)
    ap.add_argument("--limits", type=float, nargs="+", default=list(LIMITS), help="ready-time limits, s")
    ap.add_argument("--pop", type=int, default=50)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--os-deadband", type=float, default=0.0, help="as tune.py")
    ap.add_argument("--results", default=os.path.join(HERE, "results"), help="output directory")
    ap.add_argument("--plot-only", action="store_true")
    args = ap.parse_args()
    tag = "_ff" if args.ff else ""
    os.makedirs(os.path.join(args.results, "paper"), exist_ok=True)
    path = os.path.join(args.results, f"pareto{tag}.json")
    if args.plot_only:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    else:
        params, k_fan = load_plant(args.plant)
        train, _, _ = scenario_sets(k_fan)
        doc = tune_all(args, params, train)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2)
        print("wrote", path)
    print(figure(doc, os.path.join(args.results, "paper", f"fig_pareto{tag}")))


if __name__ == "__main__":
    main()
