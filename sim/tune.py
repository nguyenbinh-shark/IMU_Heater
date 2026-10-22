"""Tune PI / Fuzzy / HAC, each with and without battery FF, by the same
optimiser, bounds style, cost and TRAIN scenarios. Writes results/tuned_params.json.

    python tune.py                                  # assumed plant
    python tune.py --plant ../data/identified/identified_params.json
    python tune.py --quick                          # smoke test, a few generations
"""
import argparse
import json
import os
import time

import numpy as np
from scipy.optimize import differential_evolution

from controllers import TUNABLE
from plant import load_plant
from scenarios import scenario_sets
from sim import cost, simulate

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results", "tuned_params.json")


def objective(x, name, ff, params, train):
    total = 0.0
    for scen in train:
        tr = simulate(TUNABLE[name](x), scen, params, ff)
        total += cost(tr, scen)
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--maxiter", type=int, default=40)
    ap.add_argument("--popsize", type=int, default=10)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--plant", help="identified_params.json from bench/identify.py")
    args = ap.parse_args()
    maxiter = 4 if args.quick else args.maxiter
    params, k_fan = load_plant(args.plant)
    train, _, _ = scenario_sets(k_fan)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    results = {}
    for name, cls in TUNABLE.items():
        for ff in (False, True):
            key = name + ("+FF" if ff else "")
            t0 = time.perf_counter()
            res = differential_evolution(
                objective, cls.bounds, args=(name, ff, params, train), seed=args.seed,
                maxiter=maxiter, popsize=args.popsize, tol=1e-7, polish=False,
                workers=-1, updating="deferred")
            results[key] = {"params": [float(v) for v in res.x], "cost": float(res.fun),
                            "evals": int(res.nfev), "seconds": round(time.perf_counter() - t0, 1)}
            print(f"{key:10s} cost={res.fun:.4f} evals={res.nfev} "
                  f"t={results[key]['seconds']}s x={np.round(res.x, 3).tolist()}", flush=True)

    meta = {"optimiser": "scipy differential_evolution", "maxiter": maxiter,
            "popsize": args.popsize, "seed": args.seed,
            "train": [s.name for s in train], "plant": params.__dict__,
            "plant_source": args.plant or "assumed defaults", "k_fan": k_fan}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "controllers": results}, f, indent=2)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
