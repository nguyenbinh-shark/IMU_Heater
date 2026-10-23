"""Tune PI / Fuzzy / HAC, each with and without battery FF, by one common
optimiser: same algorithm, seed, population size (not per parameter) and
generations, so every controller gets the same number of cost evaluations.
Same cost and TRAIN scenarios. Writes results/tuned_params.json.

    python tune.py                                  # assumed plant
    python tune.py --plant ../data/identified/identified_params.json
    python tune.py --plant ... --boost              # every run starts with the firmware fast start
    python tune.py --quick                          # smoke test, a few generations
    python tune.py --plant ... --os-deadband 0.0625 --results results/os_deadband
                                                    # cost variant, kept apart from results/
"""
import argparse
import json
import os
import time

import numpy as np
from scipy.optimize import differential_evolution

from controllers import TUNABLE
from plant import load_first_order, load_plant
from scenarios import scenario_sets
from sim import Boost, cost, simulate

HERE = os.path.dirname(os.path.abspath(__file__))


def objective(x, name, ff, params, train, boost, os_deadband):
    total = 0.0
    for scen in train:
        tr = simulate(TUNABLE[name](x), scen, params, ff, boost=boost)
        total += cost(tr, scen, os_deadband=os_deadband)
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--maxiter", type=int, default=60)
    ap.add_argument("--pop", type=int, default=50, help="population size, the same for every controller")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--plant", help="identified_params.json from bench/identify.py")
    ap.add_argument("--boost", action="store_true", help="start every run with the firmware fast start")
    ap.add_argument("--os-deadband", type=float, default=0.0,
                    help="K above setpoint not counted as overshoot (sim.cost); 0.0625 = half a sensor step")
    ap.add_argument("--results", default=os.path.join(HERE, "results"), help="output directory")
    ap.add_argument("--only", nargs="+", choices=list(TUNABLE), help="tune these; take the others from --base")
    ap.add_argument("--base", help="tuned_params.json from a run with the same settings, for --only")
    args = ap.parse_args()
    if args.only and not args.base:
        ap.error("--only needs --base")
    out = os.path.join(args.results, "tuned_params.json")
    maxiter = 4 if args.quick else args.maxiter
    params, k_fan = load_plant(args.plant)
    boost = None
    if args.boost:
        fo = load_first_order(args.plant, params)
        if fo is None:
            raise SystemExit("--boost needs a --plant file with a first-order fit (other_models.M1)")
        boost = Boost(*fo)
    train, _, _ = scenario_sets(k_fan)

    os.makedirs(args.results, exist_ok=True)
    results, copied = {}, []
    if args.only:
        with open(args.base, encoding="utf-8") as f:
            base = json.load(f)
        bm = base["meta"]
        same = (bm["maxiter"], bm["population"], bm["seed"], bm.get("os_deadband", 0.0), bm.get("boost"))
        if same != (maxiter, args.pop, args.seed, args.os_deadband, boost.__dict__ if boost else None):
            raise SystemExit(f"--base was tuned with other settings: {same}")
        for key, v in base["controllers"].items():
            if key.replace("+FF", "") not in args.only:
                results[key] = v
                copied.append(key)
    for name, cls in TUNABLE.items():
        if args.only and name not in args.only:
            continue
        for ff in (False, True):
            key = name + ("+FF" if ff else "")
            t0 = time.perf_counter()
            # scipy's popsize multiplies the parameter count; init='random' takes it
            # as is, so PI (2 parameters) and Fuzzy/HAC (5) all get args.pop members.
            # tol = atol = 0: no early stop, every controller uses the full budget.
            rng = np.random.default_rng(args.seed)
            lo, hi = np.array(cls.bounds).T
            init = lo + rng.random((args.pop, len(lo))) * (hi - lo)
            res = differential_evolution(
                objective, cls.bounds, args=(name, ff, params, train, boost, args.os_deadband), seed=args.seed,
                maxiter=maxiter, init=init, tol=0.0, atol=0.0, polish=False,
                workers=-1, updating="deferred")
            results[key] = {"params": [float(v) for v in res.x], "cost": float(res.fun),
                            "evals": int(res.nfev), "seconds": round(time.perf_counter() - t0, 1)}
            print(f"{key:10s} cost={res.fun:.4f} evals={res.nfev} "
                  f"t={results[key]['seconds']}s x={np.round(res.x, 3).tolist()}", flush=True)

    meta = {"optimiser": "scipy differential_evolution", "maxiter": maxiter,
            "population": args.pop, "evals_each": (maxiter + 1) * args.pop, "seed": args.seed,
            "boost": boost.__dict__ if boost else None, "os_deadband": args.os_deadband,
            "bounds": {name: cls.bounds for name, cls in TUNABLE.items()},
            "train": [s.name for s in train], "plant": params.__dict__,
            "plant_source": args.plant or "assumed defaults", "k_fan": k_fan}
    if copied:
        meta["copied_from"] = {"file": args.base, "configs": copied}
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "controllers": results}, f, indent=2)
    print("wrote", out)


if __name__ == "__main__":
    main()
