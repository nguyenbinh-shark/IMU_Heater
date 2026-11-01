"""Offline HAC investigation. Never opens hardware or changes experiment inputs.

Validate all five E3a blocks using status/timestamps before reading outcomes.
Then replay the logged sensor samples through the Python and native C
controllers, and inspect local error/rate sensitivity.
"""
import argparse
import ctypes
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "sim"), str(ROOT / "bench")]
from controllers import TUNABLE, RateEstimator
from data import load_run
from analyze_runs import block_of, run_metrics
from protocol import CTRL_IDS

FAMILIES = ["PI", "HACpurePI4H", "FuzzypurePI4H", "HACpure"]


def select_complete(session):
    info = json.loads((session / "session.json").read_text())
    groups, excluded = {}, []
    for path in sorted(session.glob("*/meta.json")):
        meta = json.loads(path.read_text())
        if meta.get("status") != "ok":
            excluded.append([path.parent.name, meta.get("status", "no status")])
            continue
        # Read only timestamps at this gate, not temperatures or endpoints.
        ticks = pd.read_csv(path.parent / "C.csv", usecols=["t_ms"])["t_ms"] / 1000
        relative = ticks - meta["device_t0_s"]
        ticks = ticks[(relative >= 0) & (relative < meta["run"]["duration_s"])]
        gaps = np.diff(ticks)
        if len(gaps) == 0 or np.any(gaps <= 0) or gaps.max() > 2.0:
            excluded.append([path.parent.name, f"C timestamp gap {gaps.max() if len(gaps) else None}"])
            continue
        key = (meta["run"]["id"], block_of(path.parent.name))
        groups.setdefault(key, []).append(path.parent)
    expected = {(f, b) for f in FAMILIES for b in range(info["plan"]["repeats"])}
    if set(groups) != expected or any(len(v) != 1 for v in groups.values()):
        raise RuntimeError(f"Five-block gate failed: counts={ {str(k): len(v) for k,v in groups.items()} }")
    return [groups[k][0] for k in sorted(expected)], excluded


def native_library():
    spec = importlib.util.spec_from_file_location("ctrl_test", ROOT / "tests/test_controllers_c.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build_lib()


def replay_controller(run, lib):
    name, meta = run["id"], run["meta"]
    # MODE CTRL can take effect before the runner records device_t0_s.
    # Include any negative-time C records already in CTRL to avoid missing an update.
    c = run["C"]
    c = c[c["mode"] == 3].copy()
    params = [float(f"{p:.6f}") for p in meta["params"]]
    reference = TUNABLE[name](params)
    full_precision = TUNABLE[name](meta["params"])
    reference.reset(run["sp"])
    full_precision.reset(run["sp"])
    buf = ctypes.create_string_buffer(lib.ctrl_sizeof())
    arr = (ctypes.c_float * len(params))(*params)
    assert lib.ctrl_configure(buf, CTRL_IDS[name], arr, len(params)) == 0
    lib.ctrl_reset(buf, run["sp"])
    rate = RateEstimator()
    records = []
    previous = 0.
    for row in c.itertuples():
        y = row.temp
        de = -rate.update(y)
        up = reference.update(y, True)
        uf = full_precision.update(y, True)
        uc = lib.ctrl_update(buf, y, 1)
        local_zero = local_rate = np.nan
        if name in ("HACpurePI4H", "FuzzypurePI4H"):
            xe = np.clip((run["sp"] - y + 5) / 20, 0, 1)
            xd = np.clip((de + 3) / 4, 0, 1)
            local_zero = 2 * reference.infer(xe, .75) - 1
            local_rate = 2 * reference.infer(xe, xd) - 1 - local_zero
        records.append({"t": row.t, "y": y, "de": de, "u_board": row.u,
                        "u_python": up, "u_c_host": uc, "u_full_precision": uf,
                        "du_board": row.u - previous, "du_error_only": local_zero,
                        "du_rate_contribution": local_rate})
        previous = row.u
    rec = pd.DataFrame(records)
    ss = rec[(rec.t >= 600) & (rec.t < 900)]
    gaps = np.diff(c["t"])
    summary = {"run": Path(run["dir"]).name, "id": name,
               "board_vs_host_c_max_u": float(np.max(np.abs(rec.u_board-rec.u_c_host))),
               "board_vs_python_max_u": float(np.max(np.abs(rec.u_board-rec.u_python))),
               "c_vs_python_max_u": float(np.max(np.abs(rec.u_c_host-rec.u_python))),
               "rounding_max_u": float(np.max(np.abs(rec.u_full_precision-rec.u_python))),
               "C_min_interval_s": float(gaps.min()),
               "C_mean_interval_s": float(gaps.mean()),
               "C_short_interval_fraction": float(np.mean(gaps < 1.0)),
               "u_ss_min": float(ss.u_board.min()), "u_ss_max": float(ss.u_board.max()),
               "du_ss_abs_mean": float(ss.du_board.abs().mean()),
               "du_rate_abs_mean": float(ss.du_rate_contribution.abs().mean()),
               "du_error_abs_mean": float(ss.du_error_only.abs().mean())}
    return rec, summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", type=Path, default=ROOT / "data/20261023_134657_E3a_4fam_noFF_24V")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    selected, excluded = select_complete(args.session)
    args.out.mkdir(parents=True, exist_ok=False)
    lib = native_library()
    metrics, replay, hashes = [], [], {}
    for path in selected:
        run = load_run(str(path))
        m = run_metrics(run, 47.1)
        m.update(block=block_of(path.name), pre=run["meta"]["precondition_met"])
        metrics.append(m)
        rec, summary = replay_controller(run, lib)
        replay.append(summary)
        rec.to_csv(args.out / f"{path.name}_controller_replay.csv", index=False)
        for filename in ("meta.json", "C.csv", "G.csv", "events.csv"):
            file = path / filename
            hashes[str(file.relative_to(ROOT))] = hashlib.sha256(file.read_bytes()).hexdigest()
    pd.DataFrame(metrics).to_csv(args.out / "hardware_metrics.csv", index=False)
    pd.DataFrame(replay).to_csv(args.out / "controller_replay_summary.csv", index=False)
    tuned = json.loads((ROOT / "sim/results/pure_pi4h_fc/tuned_params.json").read_text())
    local = []
    for name in ["HACpurePI4H", "FuzzypurePI4H"]:
        ctrl = TUNABLE[name](tuned["controllers"][name]["params"])
        for e in [-.25, -.125, 0, .125, .25]:
            for de in [-.029296875, 0, .029296875]:
                du = 2 * ctrl.infer((e+5)/20, (de+3)/4)-1
                local.append({"id": name, "error_K": e, "rate_K_s": de, "du": du})
    pd.DataFrame(local).to_csv(args.out / "local_surface.csv", index=False)
    (args.out / "manifest.json").write_text(json.dumps({"selected": [p.name for p in selected],
        "excluded": excluded, "sha256": hashes}, indent=2), encoding="utf-8")
    for name in ["hardware_metrics.csv", "controller_replay_summary.csv"]:
        df = pd.read_csv(args.out / name)
        print(name, flush=True)
        print(df.groupby("id").mean(numeric_only=True).round(7).to_string(), flush=True)
    print("OUTPUT", args.out, flush=True)


if __name__ == "__main__":
    main()
