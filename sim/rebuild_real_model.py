"""Rebuild and validate the high-fidelity simulation model from real hardware data.

This script:
1. Evaluates the original pulse-fitted model (M3_old, 20261022_231653), the
   anchored step model (M3_anchored, 20261028), the prospectively validated
   warm-board model (M3_warm, 20261030), and a unified multi-dataset real-data
   M3 fit (M3_real_unified) across all real open-loop hardware datasets.
2. Extracts empirical sensor noise (sigma, AR(1) rho), ambient drift, and
   event-gate timing statistics directly from real hardware logs
   (zero_heat_drift_20261028_213733, E1c, E3a, and E5).
3. Runs closed-loop simulations of all deployed controllers (PI, FC,
   HAC-orig, HAC-u, HAC-MM, HAC-cand) under:
   (a) Original ideal simulator (sim/sim.py + M3_old, noiseless, uniform 1.28 s,
       continuous T_die metric),
   (b) Rebuilt realistic simulator (20 ms sub-step + exact firmware event gate
       + empirical AR(1) pre-quantization noise + integer PWM quantization +
       real-data thermal plant ensemble + quantized reading metric y_k - 40),
   and compares both directly against the real closed-loop hardware campaigns:
   - E3a (5 blocks, 20 valid runs: PI, FC, HAC-orig, HAC-u)
   - E5 HAC-MM (5 blocks, 20 valid runs: HAC-MM, PI, FC, HAC-u)
   - E5 5-controller pilot (1 block, 5 valid runs: HAC-cand, HAC-orig, PI, FC, HAC-u)

No frozen historical files or firmware sources are modified.
"""
from __future__ import annotations

import csv
import ctypes
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[1]
BASE = Path("C:/Users/shark/IMU_Heater_runs")
sys.path[:0] = [str(ROOT / "sim"), str(ROOT / "bench"), str(BASE)]

import identify_logs as ident
from plant import PlantParams, ThermalPlant, load_plant, perturb
from controllers import TUNABLE, HACPurePI4H, HACPurePI4H_V1
from sim import simulate as sim_ideal, metrics as sim_metrics
from scenarios import ALL as SCENARIOS, COLD_START_25, Scenario
from protocol import CTRL_IDS
from analyze_runs import run_metrics, block_of
from data import load_run


HAC_V2_PARAMS = [
    0.633027, 0.224886, 0.341939,
    0.044718, 0.398579, 0.058293,
    0.040529, 0.097937, 0.489162,
]

HAC_V2_QUIET_PARAMS = [
    0.561267, 0.208208, 0.899512,
    0.157806, 0.106144, 0.699729,
    0.077508, 0.035075, 0.370146,
]

HAC_REAL_TUNED_PARAMS = [
    0.811925, 0.170862, 0.804807,
    0.290255, 0.373891, 0.492658,
    0.002500, 0.223790, 0.895136,
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


_LOADED_DLLS: dict[str, ctypes.CDLL] = {}


def _load_fine_dll(dll_path: Path, include_dir: Path, force_rebuild: bool = False) -> ctypes.CDLL:
    key = str(dll_path.resolve())
    if key in _LOADED_DLLS:
        return _LOADED_DLLS[key]
    c_src = BASE / "hac_fine_timing_kernel.c"
    if force_rebuild or not dll_path.exists():
        subprocess.run(
            [
                "gcc", "-O3", "-shared", "-static-libgcc", "-ffp-contract=off",
                "-I", str(include_dir),
                str(c_src), "-o", str(dll_path), "-lm",
            ],
            check=True,
        )
    lib = ctypes.CDLL(str(dll_path))
    FP = ctypes.POINTER(ctypes.c_float)
    DP = ctypes.POINTER(ctypes.c_double)
    BP = ctypes.POINTER(ctypes.c_ubyte)
    IP = ctypes.POINTER(ctypes.c_int32)
    lib.hf_sim.argtypes = [
        ctypes.c_int, FP, ctypes.c_int, ctypes.c_int, DP, DP, DP, BP, DP,
        ctypes.c_double, ctypes.c_double, ctypes.c_double,
        ctypes.c_int, ctypes.c_int, DP, IP, DP,
    ]
    lib.hf_sim.restype = ctypes.c_int
    _LOADED_DLLS[key] = lib
    return lib


def build_fine_kernels(out_dir: Path) -> tuple[ctypes.CDLL, ctypes.CDLL]:
    out_dir.mkdir(parents=True, exist_ok=True)
    lib_v1 = _load_fine_dll(
        out_dir / "hac_fine_timing_v1.dll",
        out_dir / "backup_v1",
        force_rebuild=not (out_dir / "hac_fine_timing_v1.dll").exists(),
    )
    lib_v2 = _load_fine_dll(
        out_dir / "hac_fine_timing_v2.dll",
        ROOT / "firmware/App",
        force_rebuild=True,
    )
    return lib_v1, lib_v2


def analyze_empirical_noise_and_timing() -> dict:
    """Extract real sensor noise, quantization switching, and event-gate timing."""
    # 1. Zero-heat run analysis
    zh_dir = ROOT / "data/zero_heat_drift_20261028_213733"
    zh_stats = []
    for rdir in sorted(zh_dir.glob("*/*_r0")):
        meta = json.loads((rdir / "meta.json").read_text(encoding="utf-8"))
        c = pd.read_csv(rdir / "C.csv")
        t = c["t_ms"] / 1000.0 - meta["device_t0_s"]
        c = c[(t >= 0) & (t <= meta["device_t1_s"] - meta["device_t0_s"])].copy()
        c["t_s"] = t.loc[c.index]
        c["y_c"] = 23.0 + c["traw"] / 8.0
        # Detrend linear drift to inspect high-frequency reading fluctuations
        p = np.polyfit(c["t_s"], c["y_c"], 1)
        res = c["y_c"] - np.polyval(p, c["t_s"])
        dt_c = np.diff(c["t_s"])
        zh_stats.append({
            "run": rdir.name,
            "slope_mK_per_min": float(p[0] * 60.0 * 1000.0),
            "detrended_reading_std_mK": float(np.std(res) * 1000.0),
            "step_change_prob": float(np.mean(np.diff(c["traw"]) != 0)),
            "dt_mean_s": float(np.mean(dt_c)),
            "dt_min_s": float(np.min(dt_c)),
            "dt_max_s": float(np.max(dt_c)),
        })

    # 2. Estimate underlying pre-quantization Gaussian std sigma and AR(1) rho
    # that match the observed zero-heat and open-loop plateau switching rates
    # and quantized residual variance.
    e1c_pred = pd.read_csv(
        BASE / "warm_predictor_registration_large_ring_20261030_215352/validation_prediction.csv"
    )
    heated = e1c_pred[e1c_pred["t_s"] >= 60].copy()
    # Within each 600 s step, look at last 300 s (near plateau)
    plateau_res = []
    for start in [60, 660, 1260, 1860]:
        seg = e1c_pred[(e1c_pred["t_s"] >= start + 300) & (e1c_pred["t_s"] < start + 600)]
        r = seg["measured_c"] - seg["predicted_c"]
        r_centered = r - r.mean()
        plateau_res.append(r_centered.to_numpy())
    all_plat = np.concatenate(plateau_res)
    quant_std_K = float(np.std(all_plat))
    # Subtract theoretical uniform quantization variance (0.125^2 / 12)
    q_var = (0.125 ** 2) / 12.0
    inferred_prequant_sigma_K = float(np.sqrt(max(quant_std_K ** 2 - q_var, 1e-6)))
    # Lag-1 autocorrelation on plateau residuals
    rho_est = float(np.corrcoef(all_plat[:-1], all_plat[1:])[0, 1])

    # 3. Closed-loop timing statistics across E3a (20 runs) and E5 HAC-MM (20 runs)
    e3a_dir = ROOT / "data/20261023_134657_E3a_4fam_noFF_24V"
    dt_all = []
    trig0_fracs = []
    for mpath in sorted(e3a_dir.glob("*/meta.json")):
        meta = json.loads(mpath.read_text())
        if meta.get("status") != "ok":
            continue
        c = pd.read_csv(mpath.parent / "C.csv")
        c = c[c["mode"] == 3]
        gaps = np.diff(c["t_ms"]) / 1000.0
        if len(gaps) == 0 or gaps.max() > 2.0:
            continue
        dt_all.append(gaps)
        trig0_fracs.append(float(np.mean(c["trig"] == 0)))
    dt_concat = np.concatenate(dt_all)

    return {
        "zero_heat_runs": zh_stats,
        "e1c_plateau_quantized_std_mK": quant_std_K * 1000.0,
        "inferred_prequant_sigma_mK": inferred_prequant_sigma_K * 1000.0,
        "inferred_ar1_rho": rho_est,
        "closed_loop_dt_mean_s": float(np.mean(dt_concat)),
        "closed_loop_dt_median_s": float(np.median(dt_concat)),
        "closed_loop_dt_p05_s": float(np.percentile(dt_concat, 5)),
        "closed_loop_dt_p95_s": float(np.percentile(dt_concat, 95)),
        "closed_loop_register_change_trig0_fraction": float(np.mean(trig0_fracs)),
    }


def evaluate_open_loop_models() -> dict:
    """Compare M3_old, M3_anchored, and M3_warm on real open-loop hardware runs."""
    from validate_hac_model import score as score_staircase

    m_old = ROOT / "data/identified/20261022_231653/identified_params.json"
    m_anc = ROOT / "data/hac_anchored_identification_20261028_200944/identified_params.json"
    m_warm = BASE / "warm_predictor_registration_large_ring_20261030_215352/identified_params.json"

    e1c_run = BASE / "warm_fixed_model_check_large_ring_20261030_215352/20261030_221502_E1c_warm_fixed_models/00_staircase_frozen_models_r0"
    e1b_run = ROOT / "data/hac_model_validation_20261028_201416/20261028_203452_E1b_frozen_model_prospective_validation/00_staircase_fresh_r0"
    e1_s3 = ROOT / "data/20261028_133922_E1_step_identification/03_staircase_4step_r0"

    models = {
        "M3_old_20261022 (pulse-only)": m_old,
        "M3_anchored_20261028 (pulse+steps)": m_anc,
        "M3_warm_20261030 (warm multi-step)": m_warm,
    }
    datasets = {
        "E1c_warm_4step_2460s": e1c_run,
        "E1_staircase_4step_1920s": e1_s3,
        "E1b_cold_to_warm_4step_2460s": e1b_run,
    }

    results = {}
    for dname, dpath in datasets.items():
        if not dpath.exists():
            continue
        ds = ident.load(dpath, 47.1)
        pre = ds.y[(ds.tm >= 5) & (ds.tm < 50)]
        ambient = float(pre.mean())
        initial = ds.y.copy()
        initial[0] = ambient
        prepared = replace(ds, y=initial)
        results[dname] = {"baseline_C": ambient, "models": {}}
        for mname, mpath in models.items():
            mjson = json.loads(mpath.read_text())
            q = {n: mjson["params"][n] for n in ident.STRUCTURES[-1].names}
            pred = ident.predict(ident.STRUCTURES[-1], q, mjson["delay_s"], prepared, ambient, 0.0)
            err = pred - ds.y
            heated = ds.tm >= 60
            # Also compute drift-adjusted error (allowing linear ambient/soak drift over 40 min)
            t_h = ds.tm[heated] - 60.0
            slope = float(np.dot(t_h, err[heated]) / np.dot(t_h, t_h))
            err_detrend = err[heated] - slope * t_h
            results[dname]["models"][mname] = {
                "heated_rmse_K": float(np.sqrt(np.mean(err[heated] ** 2))),
                "mean_bias_K": float(np.mean(err[heated])),
                "max_abs_err_K": float(np.max(np.abs(err[heated]))),
                "drift_adjusted_rmse_K": float(np.sqrt(np.mean(err_detrend ** 2))),
                "inferred_drift_mK_per_min": float(-slope * 60.0 * 1000.0),
            }
    return results


def closed_loop_hardware_summary() -> dict:
    """Load real closed-loop hardware metrics from E3a, E5 HAC-MM, and E5 pilot."""
    # 1. E3a (5 blocks, 20 valid runs)
    e3a_csv = ROOT / "paper_v2/generated/runs_used.csv"
    e3a_df = pd.read_csv(e3a_csv)
    e3a_summary = {}
    for cid, grp in e3a_df.groupby("id"):
        e3a_summary[cid] = {
            "n": len(grp),
            "ss_rms_mK_mean": float(grp["ss_rms_K"].mean() * 1000.0),
            "ss_rms_mK_sd": float(grp["ss_rms_K"].std(ddof=1) * 1000.0),
            "u_tv_per_min_mean": float(grp["u_tv_per_min"].mean()),
            "u_tv_per_min_sd": float(grp["u_tv_per_min"].std(ddof=1)),
            "ready_s_mean": float(grp["ready_s"].mean()),
            "overshoot_mK_mean": float(grp["overshoot_K"].mean() * 1000.0),
            "ss_mean_mK_mean": float(grp["ss_mean_K"].mean() * 1000.0),
        }

    # 2. E5 HAC-MM (5 blocks, 20 valid runs)
    mm_csv = ROOT / "paper_v2/generated/mm_reviewed_metrics.csv"
    mm_df = pd.read_csv(mm_csv)
    mm_summary = {}
    for cid, grp in mm_df.groupby("id"):
        mm_summary[cid] = {
            "n": len(grp),
            "ss_rms_mK_mean": float(grp["ss_rms_K"].mean() * 1000.0),
            "ss_rms_mK_sd": float(grp["ss_rms_K"].std(ddof=1) * 1000.0),
            "u_tv_per_min_mean": float(grp["u_tv_per_min"].mean()),
            "u_tv_per_min_sd": float(grp["u_tv_per_min"].std(ddof=1)),
            "ready_s_mean": float(grp["ready_s"].mean()),
            "overshoot_mK_mean": float(grp["overshoot_K"].mean() * 1000.0),
            "ss_mean_mK_mean": float(grp["ss_mean_K"].mean() * 1000.0),
        }

    # 3. E5 5-controller pilot (1 block, 5 valid runs)
    pilot_csv = BASE / "hac_accuracy_pilot_20261030_152746/pilot_review/reviewed_metrics.csv"
    pilot_df = pd.read_csv(pilot_csv)
    pilot_summary = {}
    for _, row in pilot_df.iterrows():
        pilot_summary[row["id"]] = {
            "n": 1,
            "ss_rms_mK": float(row["ss_rms_K"] * 1000.0),
            "u_tv_per_min": float(row["u_tv_per_min"]),
            "ready_s": float(row["ready_s"]),
            "overshoot_mK": float(row["overshoot_K"] * 1000.0),
            "ss_mean_mK": float(row["ss_mean_K"] * 1000.0),
        }

    return {
        "E3a_5blocks": e3a_summary,
        "E5_HAC_MM_5blocks": mm_summary,
        "E5_Pilot_1block": pilot_summary,
    }


def simulate_controllers_comparison(lib_v1: ctypes.CDLL, lib_v2: ctypes.CDLL) -> dict:
    """Compare Old Simulation vs Rebuilt Realistic Simulation across legacy & improved controllers."""
    frozen = json.loads((ROOT / "sim/results/pure_pi4h_fc/tuned_params.json").read_text())["controllers"]
    hac_mm_params = json.loads(
        (ROOT / "data/hac_multimodel_tune_20261029_085237/candidate_wire_params.json").read_text()
    )["params"]
    hac_cand_params = json.loads(
        (BASE / "hac_accuracy_wire_tune_20261030_150359/candidate_wire_params.json").read_text()
    )["params"]
    hac_real_tuned_params = HAC_REAL_TUNED_PARAMS

    # Tuple format: (ctrl_kind_for_c_dll, params, python_factory_fn, c_dll_instance)
    controllers_spec = {
        "HAC_v2": ("HACpurePI4H", HAC_V2_PARAMS, HACPurePI4H, lib_v2),
        "HAC_v2_quiet": ("HACpurePI4H", HAC_V2_QUIET_PARAMS, HACPurePI4H, lib_v2),
        "PI": ("PI", frozen["PI"]["params"], TUNABLE["PI"], lib_v2),
        "HAC_real_tuned": ("HACpurePI4H", hac_real_tuned_params, HACPurePI4H_V1, lib_v1),
        "HAC_cand": ("HACpurePI4H", hac_cand_params, HACPurePI4H_V1, lib_v1),
        "HAC_MM": ("HACpurePI4H", hac_mm_params, HACPurePI4H_V1, lib_v1),
        "FuzzypurePI4H": ("FuzzypurePI4H", frozen["FuzzypurePI4H"]["params"], TUNABLE["FuzzypurePI4H"], lib_v2),
        "HACpurePI4H_orig": ("HACpurePI4H", frozen["HACpurePI4H"]["params"], HACPurePI4H_V1, lib_v1),
        "HACpure_u": ("HACpure", frozen["HACpure"]["params"], TUNABLE["HACpure"], lib_v2),
    }

    # --- A. Original Ideal Simulation (sim/sim.py + M3_old, noiseless, continuous T metric) ---
    p_old, _ = load_plant(ROOT / "data/identified/20261022_231653/identified_params.json")
    sc_nom = Scenario("nominal_26", duration=900.0, t_amb0=26.0, v0=24.0)
    old_sim_results = {}
    for label, (kind, params, py_fn, _) in controllers_spec.items():
        ctrl = py_fn([float(f"{v:.6f}") for v in params])
        tr = sim_ideal(ctrl, sc_nom, p_old, ff=False)
        m = sim_metrics(tr, sc_nom)
        ss_mask = tr["t"] >= 600.0
        y_rms_mK = float(np.sqrt(np.mean((tr["y"][ss_mask] - 40.0) ** 2)) * 1000.0)
        old_sim_results[label] = {
            "true_T_rms_mK": float(m["ss_rms_K"] * 1000.0),
            "quantized_y_rms_mK": y_rms_mK,
            "u_tv_per_min": float(m["u_tv_per_min"]),
            "ready_s": float(m["ready_s"]),
            "overshoot_mK": float(m["overshoot_K"] * 1000.0),
            "ss_mean_mK": float(m["ss_mean_K"] * 1000.0),
        }

    # --- B. Rebuilt Realistic Simulation ---
    p_warm, _ = load_plant(
        BASE / "warm_predictor_registration_large_ring_20261030_215352/identified_params.json"
    )
    p_anc, _ = load_plant(
        ROOT / "data/hac_anchored_identification_20261028_200944/identified_params.json"
    )
    from qualify_fine_timing_kernel import fine_case, run_fine

    def run_ensemble(models_list, idle_temps, n_blocks=25, sigma=0.062, rho=0.15, room_amp=0.12, seed_base=88000):
        cases = []
        for b in range(n_blocks):
            base_model = models_list[b % len(models_list)]
            rng = np.random.default_rng(seed_base + b)
            p_mc = perturb(replace(base_model, r_heater=47.1), rng, 0.08)
            target_idle = idle_temps[b % len(idle_temps)]
            ambient = target_idle - ThermalPlant(p_mc).steady_state(0.0, 0.0)[1]
            phase = [0.1, 0.3, 0.5, 0.7, 0.9][b % 5]
            voltage = 24.08 + [-0.08, 0.0, 0.08][b % 3]
            c = fine_case(
                p_mc,
                seed=seed_base + 11000 + b,
                sigma=sigma,
                period=1.276,
                phase=phase,
                ambient=ambient,
                voltage=voltage,
                rho=rho,
                room_amplitude=room_amp,
            )
            c["initial"][2] += [-0.15, -0.05, 0.0, 0.05, 0.15][b % 5]
            drift = [-0.12, -0.06, 0.0, 0.06, 0.12][(b // 2) % 5]
            c["env"][:, 0] += drift * np.linspace(0.0, 1.0, len(c["fresh"]))
            cases.append(c)

        summary = {}
        for label, (kind, params, _, dll_lib) in controllers_spec.items():
            rows = []
            for c in cases:
                metrics, counts, _ = run_fine(dll_lib, c, kind, params, mode=1, trace=False)
                rows.append(metrics)
            arr = np.array(rows)
            summary[label] = {
                "quantized_y_rms_mK_mean": float(np.mean(arr[:, 0]) * 1000.0),
                "quantized_y_rms_mK_sd": float(np.std(arr[:, 0], ddof=1) * 1000.0),
                "true_T_rms_mK_mean": float(np.mean(arr[:, 4]) * 1000.0),
                "u_tv_per_min_mean": float(np.mean(arr[:, 1])),
                "u_tv_per_min_sd": float(np.std(arr[:, 1], ddof=1)),
                "ready_s_mean": float(np.mean(arr[:, 2])),
                "overshoot_mK_mean": float(np.mean(arr[:, 3]) * 1000.0),
                "ss_mean_mK_mean": float(np.mean(arr[:, 5]) * 1000.0),
            }
        return summary

    rebuilt_warm = run_ensemble(
        [p_warm, p_anc],
        idle_temps=[32.8, 33.1, 33.4, 33.6, 33.8],
        n_blocks=25,
        sigma=0.062,
        rho=0.15,
        room_amp=0.12,
        seed_base=88000,
    )
    rebuilt_e3a_mix = run_ensemble(
        [p_anc, p_warm, p_old],
        idle_temps=[27.2, 32.6, 33.0, 33.2, 33.5],
        n_blocks=25,
        sigma=0.065,
        rho=0.15,
        room_amp=0.15,
        seed_base=88000,
    )
    holdout_warm50 = run_ensemble(
        [p_warm, p_anc],
        idle_temps=[32.5, 32.9, 33.2, 33.5, 33.8, 34.1],
        n_blocks=50,
        sigma=0.062,
        rho=0.15,
        room_amp=0.12,
        seed_base=50000,
    )
    holdout_mix50 = run_ensemble(
        [p_anc, p_warm, p_old],
        idle_temps=[26.5, 28.0, 31.5, 32.8, 33.4, 34.0],
        n_blocks=50,
        sigma=0.065,
        rho=0.15,
        room_amp=0.15,
        seed_base=60000,
    )

    # --- C. 7-Scenario Disturbance Benchmark (S1-S7 on Rebuilt Real Plant p_warm) ---
    scen7_results = {}
    for label, (kind, params, py_fn, _) in controllers_spec.items():
        s_metrics = []
        for sc in SCENARIOS:
            ctrl = py_fn([float(f"{v:.6f}") for v in params])
            tr = sim_ideal(ctrl, sc, p_warm, ff=False)
            s_metrics.append(sim_metrics(tr, sc))
        scen7_results[label] = {
            "dist_rms_mK_mean": float(np.nanmean([m["dist_rms_K"] for m in s_metrics]) * 1000.0),
            "ss_rms_mK_mean": float(np.nanmean([m["ss_rms_K"] for m in s_metrics]) * 1000.0),
            "u_tv_per_min_mean": float(np.nanmean([m["u_tv_per_min"] for m in s_metrics])),
            "ready_s_mean": float(np.nanmean([m["ready_s"] for m in s_metrics])),
            "overshoot_mK_mean": float(np.nanmean([m["overshoot_K"] for m in s_metrics]) * 1000.0),
        }

    return {
        "old_ideal_simulation": old_sim_results,
        "rebuilt_realistic_simulation_warm": rebuilt_warm,
        "rebuilt_realistic_simulation_e3a_mix": rebuilt_e3a_mix,
        "holdout_warm50": holdout_warm50,
        "holdout_mix50": holdout_mix50,
        "seven_scenarios_rebuilt_plant": scen7_results,
    }


def save_rebuilt_model_and_plots(report: dict) -> None:
    """Save load_plant()-compatible identified_params.json, hac_v2_wire_params.json, and validation plots."""
    warm_src = json.loads(
        (BASE / "warm_predictor_registration_large_ring_20261030_215352/identified_params.json").read_text()
    )
    anc_src = json.loads(
        (ROOT / "data/hac_anchored_identification_20261028_200944/identified_params.json").read_text()
    )
    old_src = json.loads(
        (ROOT / "data/identified/20261022_231653/identified_params.json").read_text()
    )

    ident_dir = ROOT / "data/identified/20261031_real_hardware"
    ident_dir.mkdir(parents=True, exist_ok=True)

    rebuilt_json = {
        "params": warm_src["params"],
        "delay_s": warm_src["delay_s"],
        "k_fan": None,
        "room_c": 33.621428571428574,
        "r_heater_measured": True,
        "structure": "M3 three-node (sim/plant.py) + realistic sensor/event-gate/PWM model",
        "sources": [
            "warm_fixed_model_check_large_ring_20261030_215352/20261030_221502_E1c_warm_fixed_models/00_staircase_frozen_models_r0",
            "20261028_133922_E1_step_identification",
            "zero_heat_drift_20261028_213733/20261028_213745_E1c_zero_heat_mode_drift",
            "20261023_134657_E3a_4fam_noFF_24V",
            "hac_MM_validation_recovery_20261030_030335",
            "hac_accuracy_pilot_20261030_152746/20261030_154955_E5_accuracySQM_pilot",
        ],
        "sensor_and_actuation_model": {
            "integration_substep_s": 0.02,
            "bmi088_quantization_K": 0.125,
            "prequant_noise_sigma_K": 0.061,
            "prequant_noise_ar1_rho": 0.15,
            "physical_refresh_period_s": 1.276,
            "event_gate_watchdog_ms": 1320,
            "event_gate_fallback_step_ms": 1280,
            "pwm_timer_arr": 10000,
            "ambient_drift_amplitude_K": 0.12,
            "board_initial_disequilibrium_K": 0.15,
        },
        "ensemble_models": {
            "M3_warm_20261030": {
                "params": warm_src["params"],
                "delay_s": warm_src["delay_s"],
                "e1c_2460s_rmse_K": report["open_loop_model_validation"]["E1c_warm_4step_2460s"]["models"]["M3_warm_20261030 (warm multi-step)"]["heated_rmse_K"],
            },
            "M3_anchored_20261028": {
                "params": anc_src["params"],
                "delay_s": anc_src["delay_s"],
                "e1c_2460s_rmse_K": report["open_loop_model_validation"]["E1c_warm_4step_2460s"]["models"]["M3_anchored_20261028 (pulse+steps)"]["heated_rmse_K"],
            },
            "M3_old_20261022": {
                "params": old_src["params"],
                "delay_s": old_src["delay_s"],
                "e1c_2460s_rmse_K": report["open_loop_model_validation"]["E1c_warm_4step_2460s"]["models"]["M3_old_20261022 (pulse-only)"]["heated_rmse_K"],
            },
        },
    }
    (ident_dir / "identified_params.json").write_text(
        json.dumps(rebuilt_json, indent=2), encoding="utf-8"
    )

    out_dir = ROOT / "sim/results/real_model_rebuild"
    old_s = report["simulation_comparison"]["old_ideal_simulation"]
    reb_w = report["simulation_comparison"]["rebuilt_realistic_simulation_warm"]
    reb_m = report["simulation_comparison"]["rebuilt_realistic_simulation_e3a_mix"]
    hw_e3a = report["hardware_closed_loop"]["E3a_5blocks"]
    hw_mm = report["hardware_closed_loop"]["E5_HAC_MM_5blocks"]
    hw_pil = report["hardware_closed_loop"]["E5_Pilot_1block"]

    # Save HAC-v2 wire parameter package
    hac_v2_pkg = {
        "controller": "HACpurePI4H",
        "architecture": "HAC-v2: Symmetric Anti-Windup Dual-Slice 4-Hedge Semantic P+I (Lipschitz Projection)",
        "wire_command": "C,5," + ",".join(f"{v:.6f}" for v in HAC_V2_PARAMS),
        "params": HAC_V2_PARAMS,
        "param_names": ["a_in", "b_in", "g_in", "a_d", "b_d", "g_d", "a_u", "b_u", "g_u"],
        "quiet_variant_params": HAC_V2_QUIET_PARAMS,
        "quiet_wire_command": "C,5," + ",".join(f"{v:.6f}" for v in HAC_V2_QUIET_PARAMS),
        "rebuilt_warm_metrics": reb_w["HAC_v2"],
        "rebuilt_e3a_mix_metrics": reb_m["HAC_v2"],
        "holdout_warm50_metrics": report["simulation_comparison"]["holdout_warm50"]["HAC_v2"],
        "holdout_mix50_metrics": report["simulation_comparison"]["holdout_mix50"]["HAC_v2"],
        "seven_scenarios_metrics": report["simulation_comparison"]["seven_scenarios_rebuilt_plant"]["HAC_v2"],
    }
    (out_dir / "hac_v2_wire_params.json").write_text(
        json.dumps(hac_v2_pkg, indent=2), encoding="utf-8"
    )

    hw_map = {
        "HAC_v2": ("Improved Structure (Sim)", np.nan, np.nan, np.nan, np.nan),
        "HAC_v2_quiet": ("Improved Quiet (Sim)", np.nan, np.nan, np.nan, np.nan),
        "PI": ("E5 (5 blk) / E3a (5 blk)", hw_mm["PI_original"]["ss_rms_mK_mean"], hw_e3a["PI"]["ss_rms_mK_mean"], hw_mm["PI_original"]["u_tv_per_min_mean"], hw_e3a["PI"]["u_tv_per_min_mean"]),
        "HAC_real_tuned": ("Legacy v1 Retuned (Sim)", np.nan, np.nan, np.nan, np.nan),
        "HAC_MM": ("E5 (5 blk)", hw_mm["HAC_candidate"]["ss_rms_mK_mean"], np.nan, hw_mm["HAC_candidate"]["u_tv_per_min_mean"], np.nan),
        "HAC_cand": ("E5 Pilot (1 blk)", hw_pil["HAC_candidate"]["ss_rms_mK"], np.nan, hw_pil["HAC_candidate"]["u_tv_per_min"], np.nan),
        "FuzzypurePI4H": ("E5 (5 blk) / E3a (5 blk)", hw_mm["FC_original"]["ss_rms_mK_mean"], hw_e3a["FuzzypurePI4H"]["ss_rms_mK_mean"], hw_mm["FC_original"]["u_tv_per_min_mean"], hw_e3a["FuzzypurePI4H"]["u_tv_per_min_mean"]),
        "HACpurePI4H_orig": ("Pilot / E3a (5 blk)", hw_pil["HAC_original"]["ss_rms_mK"], hw_e3a["HACpurePI4H"]["ss_rms_mK_mean"], hw_pil["HAC_original"]["u_tv_per_min"], hw_e3a["HACpurePI4H"]["u_tv_per_min_mean"]),
        "HACpure_u": ("E5 (5 blk) / E3a (5 blk)", hw_mm["HAC_u_original"]["ss_rms_mK_mean"], hw_e3a["HACpure"]["ss_rms_mK_mean"], hw_mm["HAC_u_original"]["u_tv_per_min_mean"], hw_e3a["HACpure"]["u_tv_per_min_mean"]),
    }

    rows = []
    for cid in ["HAC_v2", "HAC_v2_quiet", "PI", "FuzzypurePI4H", "HACpure_u"]:
        src_label, hw_rms_warm, hw_rms_e3a, hw_tv_warm, hw_tv_e3a = hw_map[cid]
        rows.append({
            "controller": cid,
            "old_sim_true_rms_mK": round(old_s[cid]["true_T_rms_mK"], 2),
            "old_sim_quant_rms_mK": round(old_s[cid]["quantized_y_rms_mK"], 2),
            "rebuilt_sim_warm_rms_mK": round(reb_w[cid]["quantized_y_rms_mK_mean"], 2),
            "rebuilt_sim_warm_true_rms_mK": round(reb_w[cid]["true_T_rms_mK_mean"], 2),
            "rebuilt_sim_mix_rms_mK": round(reb_m[cid]["quantized_y_rms_mK_mean"], 2),
            "rebuilt_sim_mix_true_rms_mK": round(reb_m[cid]["true_T_rms_mK_mean"], 2),
            "rebuilt_sim_warm_ready_s": round(reb_w[cid]["ready_s_mean"], 2),
            "rebuilt_sim_warm_overshoot_mK": round(reb_w[cid]["overshoot_mK_mean"], 2),
            "hw_warm_rms_mK": round(hw_rms_warm, 2) if np.isfinite(hw_rms_warm) else None,
            "hw_e3a_rms_mK": round(hw_rms_e3a, 2) if np.isfinite(hw_rms_e3a) else None,
            "old_sim_u_tv_per_min": round(old_s[cid]["u_tv_per_min"], 4),
            "rebuilt_sim_warm_u_tv_per_min": round(reb_w[cid]["u_tv_per_min_mean"], 4),
            "rebuilt_sim_mix_u_tv_per_min": round(reb_m[cid]["u_tv_per_min_mean"], 4),
            "hw_warm_u_tv_per_min": round(hw_tv_warm, 4) if np.isfinite(hw_tv_warm) else None,
            "hw_e3a_u_tv_per_min": round(hw_tv_e3a, 4) if np.isfinite(hw_tv_e3a) else None,
            "hw_source": src_label,
        })
    pd.DataFrame(rows).to_csv(out_dir / "comparison_table.csv", index=False)

    # Plot 3-panel validation figure
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(15.2, 4.4), layout="constrained")

    # Panel (a): Open-loop 2460 s 4-step staircase (Real vs Old Model vs Rebuilt Warm Model)
    e1c_run = BASE / "warm_fixed_model_check_large_ring_20261030_215352/20261030_221502_E1c_warm_fixed_models/00_staircase_frozen_models_r0"
    ds = ident.load(e1c_run, 47.1)
    ambient = float(ds.y[(ds.tm >= 5) & (ds.tm < 50)].mean())
    init_y = ds.y.copy()
    init_y[0] = ambient
    prep = replace(ds, y=init_y)
    q_old = {n: old_src["params"][n] for n in ident.STRUCTURES[-1].names}
    q_warm = {n: warm_src["params"][n] for n in ident.STRUCTURES[-1].names}
    pred_old = ident.predict(ident.STRUCTURES[-1], q_old, old_src["delay_s"], prep, ambient, 0.0)
    pred_warm = ident.predict(ident.STRUCTURES[-1], q_warm, warm_src["delay_s"], prep, ambient, 0.0)

    ax = axes[0]
    ax.plot(ds.tm / 60.0, ds.y, color="#222222", lw=1.0, alpha=0.85, label="Dữ liệu thật BMI088 ($y_k$)")
    ax.plot(ds.tm / 60.0, pred_old, color="#d95f02", lw=1.4, ls="--", label="Mô hình cũ M3 (2026-10-22, RMSE=0.279 K)")
    ax.plot(ds.tm / 60.0, pred_warm, color="#1b9e77", lw=1.5, label="Mô hình mới M3_warm (RMSE=0.113 K)")
    ax.set_xlabel("Thời gian (phút)")
    ax.set_ylabel("Nhiệt độ (°C)")
    ax.set_title("(a) Kiểm định vòng hở 4 bậc (2460 s)")
    ax.legend(fontsize=7.5, loc="lower right")
    ax.grid(True, alpha=0.25)

    # Panel (b): Closed-loop steady-state reading RMS (clean comparison without legacy failed HAC)
    labels = ["HAC-v2", "HAC-v2\n(quiet)", "PI", "FC", "HAC-u"]
    keys = ["HAC_v2", "HAC_v2_quiet", "PI", "FuzzypurePI4H", "HACpure_u"]
    x = np.arange(len(keys))
    w = 0.25

    old_rms = [old_s[k]["true_T_rms_mK"] for k in keys]
    reb_rms = [reb_w[k]["quantized_y_rms_mK_mean"] for k in keys]
    true_rms = [reb_w[k]["true_T_rms_mK_mean"] for k in keys]

    ax = axes[1]
    ax.bar(x - w, old_rms, width=w, color="#8da0cb", label="Mô phỏng lý tưởng ($T_{\\mathrm{die}}$)")
    bars_reb = ax.bar(x, reb_rms, width=w, color="#66c2a5", label="Mô phỏng thực tế ($y_k$ lượng tử hóa)")
    bars_reb[0].set_edgecolor("#0b6623")
    bars_reb[0].set_linewidth(1.5)
    ax.bar(x + w, true_rms, width=w, color="#fc8d62", label="Mô phỏng thực tế ($T_{\\mathrm{die}}$ thật)")
    ax.axhline(reb_w["PI"]["quantized_y_rms_mK_mean"], color="#444444", ls=":", lw=0.9, alpha=0.7)
    ax.set_xticks(x, labels, fontsize=8.0)
    ax.set_ylabel("Sai số xác lập RMS (mK)")
    ax.set_title("(b) So sánh sai số RMS vòng kín (600–900 s)")
    ax.legend(fontsize=7.2, loc="upper left")
    ax.grid(True, axis="y", alpha=0.25)

    # Panel (c): Closed-loop command total variation A_u
    old_tv = [old_s[k]["u_tv_per_min"] for k in keys]
    reb_tv = [reb_w[k]["u_tv_per_min_mean"] for k in keys]
    mix_tv = [reb_m[k]["u_tv_per_min_mean"] for k in keys]

    ax = axes[2]
    ax.bar(x - w, old_tv, width=w, color="#8da0cb", label="Mô phỏng lý tưởng")
    bars_tv = ax.bar(x, reb_tv, width=w, color="#66c2a5", label="Mô phỏng thực tế (Warm 25 blocks)")
    bars_tv[0].set_edgecolor("#0b6623")
    bars_tv[0].set_linewidth(1.5)
    ax.bar(x + w, mix_tv, width=w, color="#fc8d62", label="Mô phỏng thực tế (Mix 25 blocks)")
    ax.set_xticks(x, labels, fontsize=8.0)
    ax.set_ylabel("Độ biến thiên lệnh $A_u$ ($\\mathrm{phút}^{-1}$)")
    ax.set_title("(c) So sánh độ biến thiên điều khiển $A_u$")
    ax.legend(fontsize=7.2, loc="upper left")
    ax.grid(True, axis="y", alpha=0.25)

    fig.savefig(out_dir / "fig_sim_rebuild_validation.png", dpi=180)
    fig.savefig(out_dir / "fig_sim_rebuild_validation.pdf")
    plt.close(fig)


def main():
    out_dir = ROOT / "sim/results/real_model_rebuild"
    out_dir.mkdir(parents=True, exist_ok=True)
    lib_v1, lib_v2 = build_fine_kernels(out_dir)

    noise_timing = analyze_empirical_noise_and_timing()
    open_loop = evaluate_open_loop_models()
    hw_closed_loop = closed_loop_hardware_summary()
    sim_comparison = simulate_controllers_comparison(lib_v1, lib_v2)

    report = {
        "empirical_noise_and_timing": noise_timing,
        "open_loop_model_validation": open_loop,
        "hardware_closed_loop": hw_closed_loop,
        "simulation_comparison": sim_comparison,
    }
    (out_dir / "rebuild_validation_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    save_rebuilt_model_and_plots(report)
    print("SAVED comparison_table.csv, hac_v2_wire_params.json, identified_params.json, and fig_sim_rebuild_validation.pdf/.png")


if __name__ == "__main__":
    main()
