"""Jointly optimize and evaluate the improved Anti-Windup Symmetric 4-Hedge HAC structure
across BOTH the rebuilt real-data simulator (Warm Holdout + Cold/Warm Mix Holdout)
AND the 7-scenario nominal/disturbance benchmark (sim/scenarios.py).
"""
from __future__ import annotations

import ctypes
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
from scipy.optimize import differential_evolution

ROOT = Path(__file__).resolve().parents[1]
BASE = Path("C:/Users/shark/IMU_Heater_runs")
sys.path[:0] = [str(ROOT / "sim"), str(ROOT / "bench"), str(BASE)]

from controllers import FuzzyPurePI4H, HACPurePI4H, HACPurePI4H_V1, PIController
from plant import Bmi088TempSensor, ThermalPlant, load_plant, perturb
from qualify_fine_timing_kernel import fine_case, run_fine
from rebuild_real_model import build_fine_kernels
from scenarios import scenario_sets
from sim import metrics as sim_metrics, simulate as sim_ideal

FP = ctypes.POINTER(ctypes.c_float)
DP = ctypes.POINTER(ctypes.c_double)
BP = ctypes.POINTER(ctypes.c_ubyte)


def build_v2_lib(out_dir: Path) -> ctypes.CDLL:
    out_dir.mkdir(parents=True, exist_ok=True)
    dll = out_dir / "hac_v2_kernel.dll"
    subprocess.run(
        [
            "gcc", "-O3", "-shared", "-static-libgcc", "-ffp-contract=off",
            str(ROOT / "sim/hac_v2_kernel.c"), "-o", str(dll), "-lm",
        ],
        check=True,
    )
    lib = ctypes.CDLL(str(dll))
    lib.hf_sim_v2.argtypes = [
        ctypes.c_int, FP, ctypes.c_int, DP, DP, DP, BP, DP,
        ctypes.c_double, ctypes.c_double, ctypes.c_double,
        ctypes.c_int, ctypes.c_int, DP,
    ]
    lib.hf_sim_v2.restype = ctypes.c_int
    lib.hf_scen_v2.argtypes = [
        ctypes.c_int, FP, ctypes.c_int, DP, DP, BP, DP,
        ctypes.c_double, ctypes.c_double, ctypes.c_double,
        ctypes.c_double, ctypes.c_int, DP,
    ]
    lib.hf_scen_v2.restype = ctypes.c_int
    return lib


def prep_scen_case(p, sc) -> dict:
    dt = 0.32
    n = int(round(sc.duration / dt))
    env = np.empty((n, 3), dtype=np.float64)
    fresh = np.empty(n, dtype=np.uint8)
    sensor = Bmi088TempSensor(0.0)
    for k in range(n):
        t = k * dt
        ta, v, air = sc.env(t)
        env[k] = (ta, v, air)
        new, _ = sensor.sample(t, 25.0)
        fresh[k] = 1 if new else 0
    plant_1 = ThermalPlant(p)
    a1, b1 = plant_1._discrete(1.0, dt)
    air_f = sc.air_factor if sc.air_on is not None else 2.5
    a2, b2 = plant_1._discrete(air_f, dt)
    ab = np.ascontiguousarray(np.concatenate([a1.ravel(), b1.ravel(), a2.ravel(), b2.ravel()]), dtype=np.float64)
    initial = np.full(3, sc.env(0.0)[0], dtype=np.float64)
    end_settle = float(sc.disturbance if sc.disturbance is not None else sc.duration)
    has_dist = 1 if sc.disturbance is not None else 0
    return {
        "p": p, "n": n, "ab": ab, "env": np.ascontiguousarray(env),
        "fresh": np.ascontiguousarray(fresh), "initial": initial,
        "end_settle": end_settle, "has_dist": has_dist,
    }


def run_scen_c(lib_v2: ctypes.CDLL, sc_c: dict, variant: int, params) -> np.ndarray:
    vec = np.ascontiguousarray([float(f"{v:.6f}") for v in params], dtype=np.float32)
    m = np.zeros(5)
    p = sc_c["p"]
    rc = lib_v2.hf_scen_v2(
        variant, vec.ctypes.data_as(FP), sc_c["n"],
        sc_c["ab"].ctypes.data_as(DP), sc_c["env"].ctypes.data_as(DP),
        sc_c["fresh"].ctypes.data_as(BP), sc_c["initial"].ctypes.data_as(DP),
        p.p_self, p.r_heater, p.sensor_delay,
        sc_c["end_settle"], sc_c["has_dist"], m.ctypes.data_as(DP),
    )
    if rc != 0:
        return np.array([10.0, 10.0, 900.0, 10.0, 10.0])
    return m


def run_v2(lib_v2: ctypes.CDLL, c: dict, variant: int, params) -> np.ndarray:
    vec = np.ascontiguousarray([float(f"{v:.6f}") for v in params], dtype=np.float32)
    m = np.zeros(7)
    p = c["p"]
    rc = lib_v2.hf_sim_v2(
        variant, vec.ctypes.data_as(FP), len(c["fresh"]),
        c["ab"].ctypes.data_as(DP), c["env"].ctypes.data_as(DP),
        c["noise"].ctypes.data_as(DP), c["fresh"].ctypes.data_as(BP),
        c["initial"].ctypes.data_as(DP), p.p_self, p.r_heater, p.sensor_delay,
        1, c["initial_last_update_ms"], m.ctypes.data_as(DP),
    )
    if rc != 0:
        return np.array([10.0, 10.0, 900.0, 10.0, 10.0, 10.0, 1.0])
    return m


def make_holdout(p_warm, p_anc, n: int, warm_only: bool, seed_base: int) -> list[dict]:
    cases = []
    for i in range(n):
        base_m = [p_warm, p_anc][i % 2]
        rng = np.random.default_rng(seed_base + i)
        p_mc = perturb(replace(base_m, r_heater=47.1), rng, 0.12)
        if warm_only:
            target_idle = float(rng.uniform(32.5, 34.0))
        else:
            target_idle = float(rng.choice([25.0, 28.0, 32.8, 33.4, 33.9]))
        ambient = target_idle - ThermalPlant(p_mc).steady_state(0.0, 0.0)[1]
        sigma = float(rng.uniform(0.050, 0.072))
        c = fine_case(
            p_mc, seed=seed_base + 10000 + i, sigma=sigma,
            period=float(rng.uniform(1.268, 1.284)),
            phase=float(rng.uniform(0.0, 1.28)),
            ambient=ambient, voltage=float(rng.uniform(23.95, 24.20)),
            rho=float(rng.uniform(0.10, 0.22)),
            room_amplitude=float(rng.uniform(0.05, 0.18)),
        )
        c["initial"][2] += float(rng.uniform(-0.20, 0.20))
        c["env"][:, 0] += float(rng.uniform(-0.15, 0.15)) * np.linspace(0.0, 1.0, len(c["fresh"]))
        cases.append(c)
    return cases


def eval_7scenarios(ctrl_cls, params, p_real, scens):
    rows = []
    for sc in scens:
        tr = sim_ideal(ctrl_cls(params), sc, p_real, False)
        rows.append(sim_metrics(tr, sc))
    return {
        "ss_rms_K": float(np.mean([r["ss_rms_K"] for r in rows])),
        "dist_rms_K": float(np.mean([r["dist_rms_K"] for r in rows if not np.isnan(r["dist_rms_K"])])),
        "u_tv_per_min": float(np.mean([r["u_tv_per_min"] for r in rows])),
        "ready_s": float(np.mean([r["ready_s"] for r in rows])),
        "overshoot_K": float(np.mean([r["overshoot_K"] for r in rows])),
        "settle_s": float(np.mean([r["settle_s"] for r in rows])),
    }


def main():
    out_dir = ROOT / "sim/results/real_model_rebuild"
    lib_orig = build_fine_kernel(out_dir)
    lib_v2 = build_v2_lib(out_dir)

    p_warm, _ = load_plant(
        BASE / "warm_predictor_registration_large_ring_20261030_215352/identified_params.json"
    )
    p_anc, _ = load_plant(
        ROOT / "data/hac_anchored_identification_20261028_200944/identified_params.json"
    )
    p_real, _ = load_plant(ROOT / "data/identified/20261031_real_hardware/identified_params.json")
    p_old, _ = load_plant(ROOT / "data/identified/20261022_231653/identified_params.json")
    frozen = json.loads((ROOT / "sim/results/pure_pi4h_fc/tuned_params.json").read_text())["controllers"]
    cand_doc = json.loads((out_dir / "candidate_wire_params.json").read_text())

    # 16 Training cases on real-data simulator
    train_cases = []
    for i in range(16):
        base_m = [p_warm, p_anc][i % 2]
        rng = np.random.default_rng(771000 + i)
        p_mc = perturb(replace(base_m, r_heater=47.1), rng, 0.10)
        target_idle = [25.0, 28.0, 32.6, 33.6][(i // 4) % 4]
        ambient = target_idle - ThermalPlant(p_mc).steady_state(0.0, 0.0)[1]
        sigma = [0.0, 0.03, 0.062, 0.09][i % 4]
        c = fine_case(
            p_mc, seed=781000 + i, sigma=sigma, period=1.276,
            phase=[0.1, 0.4, 0.7][i % 3], ambient=ambient,
            voltage=24.08 + [-0.1, 0.0, 0.1][i % 3], rho=0.15, room_amplitude=0.12,
        )
        c["initial"][2] += [-0.15, 0.0, 0.15][i % 3]
        c["env"][:, 0] += [-0.12, 0.0, 0.12][(i // 3) % 3] * np.linspace(0.0, 1.0, len(c["fresh"]))
        train_cases.append(c)

    ref_pi = np.array([run_fine(lib_orig, c, "PI", frozen["PI"]["params"], 1)[0] for c in train_cases])
    pi_rms = float(ref_pi[:, 0].mean())
    pi_trms = float(ref_pi[:, 4].mean())
    pi_tv = float(ref_pi[:, 1].mean())
    pi_ready = float(ref_pi[:, 2].mean())
    pi_os = float(ref_pi[:, 3].mean())

    _, _, all_sc = scenario_sets()
    sc_cases_real = [prep_scen_case(p_real, sc) for sc in all_sc]
    sc_cases_old = [prep_scen_case(p_old, sc) for sc in all_sc]
    pi_sc_real = eval_7scenarios(PIController, frozen["PI"]["params"], p_real, all_sc)
    pi_sc_old = eval_7scenarios(PIController, frozen["PI"]["params"], p_old, all_sc)

    bounds_multiscale = [(0.02, 0.98)] * 6 + [(0.02, 0.25), (0.02, 0.98), (0.02, 0.50)]
    bounds_full = [(0.02, 0.98)] * 9

    def make_obj(w_scen: float):
        def obj(vec):
            wire = [float(f"{v:.6f}") for v in vec]
            vals = np.array([run_v2(lib_v2, c, 0, wire) for c in train_cases])
            y_rms_r = float(vals[:, 0].mean() / pi_rms)
            t_rms_r = float(vals[:, 4].mean() / pi_trms)
            tv_r = float(vals[:, 1].mean() / pi_tv)
            ready_r = float(vals[:, 2].mean() / pi_ready)
            os_r = float(vals[:, 3].mean() / max(pi_os, 1e-6))
            max_os = float(vals[:, 3].max())

            sc_r = np.array([run_scen_c(lib_v2, sc_c, 0, wire) for sc_c in sc_cases_real])
            ss_r = float(sc_r[:, 0].mean() / pi_sc_real["ss_rms_K"])
            dist_r = float(sc_r[[1, 2, 5], 4].mean() / pi_sc_real["dist_rms_K"])
            rdy_sc_r = float(sc_r[:, 2].mean() / pi_sc_real["ready_s"])
            os_sc_r = float(sc_r[:, 3].mean() / pi_sc_real["overshoot_K"])

            viol = (
                30.0 * max(y_rms_r - 0.96, 0.0)
                + 25.0 * max(t_rms_r - 0.72, 0.0)
                + 20.0 * max(tv_r - 0.12, 0.0)
                + 25.0 * max(ready_r - 0.96, 0.0)
                + 25.0 * max(os_r - 0.96, 0.0)
                + 20.0 * max(max_os - 0.375, 0.0)
                + w_scen * (
                    15.0 * max(ss_r - 1.00, 0.0)
                    + 25.0 * max(dist_r - 0.98, 0.0)
                    + 20.0 * max(rdy_sc_r - 1.02, 0.0)
                    + 20.0 * max(os_sc_r - 1.00, 0.0)
                )
            )
            score = (
                0.35 * y_rms_r + 0.25 * t_rms_r + 0.10 * tv_r + 0.10 * ready_r + 0.10 * os_r
                + 0.05 * ss_r + 0.05 * dist_r
            )
            return score + 100.0 * viol
        return obj

    t0 = time.time()
    res_real = differential_evolution(
        make_obj(0.20), bounds_multiscale, seed=20261031, maxiter=80, popsize=8, polish=True, tol=1e-6
    )
    w_real = [float(f"{v:.6f}") for v in res_real.x]
    print(f"Multiscale opt ({time.time()-t0:.1f}s): cost={res_real.fun:.4f}, w_real={w_real}")

    t1 = time.time()
    res_joint = differential_evolution(
        make_obj(1.0), bounds_multiscale, seed=20261101, maxiter=80, popsize=8, polish=True, tol=1e-6
    )
    w_joint = [float(f"{v:.6f}") for v in res_joint.x]
    print(f"Joint multiscale opt ({time.time()-t1:.1f}s): cost={res_joint.fun:.4f}, w_joint={w_joint}")

    warm_holdout = make_holdout(p_warm, p_anc, 50, warm_only=True, seed_base=810000)
    mix_holdout = make_holdout(p_warm, p_anc, 50, warm_only=False, seed_base=820000)

    print("\n=== 1. Holdout Evaluation on Rebuilt Real-Data Simulator (50 Warm + 50 Cold/Warm Mix) ===")
    for label, cases in [("WARM HOLDOUT (50)", warm_holdout), ("MIX HOLDOUT (50)", mix_holdout)]:
        print(f"\n--- {label} ---")
        pi_v = np.array([run_fine(lib_orig, c, "PI", frozen["PI"]["params"], 1)[0] for c in cases])
        fc_v = np.array([run_fine(lib_orig, c, "FuzzypurePI4H", frozen["FuzzypurePI4H"]["params"], 1)[0] for c in cases])
        h1_e3a = np.array([run_fine(lib_orig, c, "HACpurePI4H", frozen["HACpurePI4H"]["params"], 1)[0] for c in cases])
        h1_mm = np.array([run_fine(lib_orig, c, "HACpurePI4H", cand_doc["params"], 1)[0] for c in cases])
        h2_r = np.array([run_v2(lib_v2, c, 0, w_real) for c in cases])
        h2_j = np.array([run_v2(lib_v2, c, 0, w_joint) for c in cases])
        for name, arr in [
            ("PI (baseline)", pi_v),
            ("FC (FuzzypurePI4H)", fc_v),
            ("HAC-v1 (E3a orig)", h1_e3a),
            ("HAC-v1 (MM tuned)", h1_mm),
            ("HAC-v2 (Real-opt)", h2_r),
            ("HAC-v2 (Joint-opt)", h2_j),
        ]:
            print(
                f"  {name:20s}: y_rms={arr[:,0].mean()*1000:6.2f} mK | "
                f"true_rms={arr[:,4].mean()*1000:6.2f} mK | "
                f"Au={arr[:,1].mean():6.4f} | "
                f"ready={arr[:,2].mean():5.1f} s | "
                f"os={arr[:,3].mean()*1000:5.1f} mK"
            )

    print("\n=== 2. 7-Scenario Evaluation via C kernel (S1-S7, Rebuilt Real Plant & Original Plant) ===")
    for plant_label, sc_list, pi_ref in [
        ("Rebuilt Real Plant", sc_cases_real, pi_sc_real),
        ("Original Plant", sc_cases_old, pi_sc_old),
    ]:
        print(f"\n--- {plant_label} ---")
        sc_vr = np.array([run_scen_c(lib_v2, sc_c, 0, w_real) for sc_c in sc_list])
        sc_vj = np.array([run_scen_c(lib_v2, sc_c, 0, w_joint) for sc_c in sc_list])
        print(
            f"  {'PI (baseline)':20s}: ss_rms={pi_ref['ss_rms_K']*1000:6.2f} mK | "
            f"dist_rms={pi_ref['dist_rms_K']*1000:6.2f} mK | "
            f"Au={pi_ref['u_tv_per_min']:6.4f} | "
            f"ready={pi_ref['ready_s']:5.1f} s | "
            f"os={pi_ref['overshoot_K']*1000:5.1f} mK"
        )
        for name, sc_v2 in [("HAC-v2 (Real-opt)", sc_vr), ("HAC-v2 (Joint-opt)", sc_vj)]:
            print(
                f"  {name:20s}: ss_rms={sc_v2[:,0].mean()*1000:6.2f} mK | "
                f"dist_rms={sc_v2[[1,2,5],4].mean()*1000:6.2f} mK | "
                f"Au={sc_v2[:,1].mean():6.4f} | "
                f"ready={sc_v2[:,2].mean():5.1f} s | "
                f"os={sc_v2[:,3].mean()*1000:5.1f} mK"
            )


if __name__ == "__main__":
    main()
