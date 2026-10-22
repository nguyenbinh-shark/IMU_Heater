"""Run an experiment plan (bench/plans/*.json) on the board or the fake rig.

    python run_plan.py plans/E3_compare_24V.json --port COM7
    python run_plan.py plans/E3_compare_24V.json --fake --speed 300 --yes   # dry run

Each run lands in data/<session>/<NN>_<id>_r<rep>/ with G.csv, C.csv,
events.csv and meta.json. Ctrl+C stops the heater and the fan before exiting.
"""
import argparse
import datetime as dt
import json
import os
import random
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
from controllers import TUNABLE  # noqa: E402
from protocol import CTRL_IDS, MODES  # noqa: E402
from rig import Rig, SerialTransport  # noqa: E402

TUNED = os.path.join(ROOT, "sim", "results", "tuned_params.json")
STEP_FIT = os.path.join(ROOT, "data", "stlink_20261022_115648", "first_order_fit.json")
IDLE_GUESS_C = 35.0        # powered idle BMI088 on 22/10: 31.9-34.7 degC
OPEN_LOOP_LIMIT_C = 55.0   # firmware trips at 60 degC; the 1 % fit has no slow board mode


# ---- preflight (real board only) ------------------------------------------------

def check_open_loop(plan):
    """Refuse OPEN runs whose duty would settle near the 60 degC trip by the 1 % step fit."""
    with open(STEP_FIT, encoding="utf-8") as f:
        k = json.load(f)["rise_at_one_percent_steady_c"] / 0.01
    bad = []
    for run in plan["runs"]:
        duties = [float(c.split()[1]) for _, c in run.get("events", []) if c.split()[0] == "DUTY"]
        if run.get("mode") == "OPEN" and duties and IDLE_GUESS_C + k * max(duties) > OPEN_LOOP_LIMIT_C:
            bad.append(f"{run['id']}: DUTY {max(duties)} -> ~{IDLE_GUESS_C + k * max(duties):.0f} degC")
    if bad:
        raise SystemExit(f"Open-loop duty would settle above {OPEN_LOOP_LIMIT_C:.0f} degC "
                         f"({k / 100:.1f} K per 1 % measured on 22/10):\n  " + "\n  ".join(bad))


def check_tuning(plan, allow_assumed):
    """Refuse 'tuned' runs while tuned_params.json still comes from the assumed plant."""
    if allow_assumed or not any("tuned" in run for run in plan["runs"]):
        return
    with open(TUNED, encoding="utf-8") as f:
        source = json.load(f).get("meta", {}).get("plant_source", "assumed defaults")
    if source == "assumed defaults":
        raise SystemExit("sim/results/tuned_params.json was tuned on the ASSUMED plant, which is far "
                         "from the board (docs/03). Run E1/E2, identify.py and tune.py --plant first, "
                         "or pass --allow-assumed-tuning for a deliberate pilot.")


# ---- plan helpers ------------------------------------------------------------

def resolve_controller(run):
    """(kind name, params list, ff) from either 'tuned' or explicit fields."""
    if "tuned" in run:
        with open(TUNED, encoding="utf-8") as f:
            tuned = json.load(f)["controllers"]
        key = run["tuned"]
        return key.replace("+FF", ""), tuned[key]["params"], int(key.endswith("+FF"))
    return run.get("ctrl", "Vendor"), run.get("params", []), int(run.get("ff", 0))


def schedule(plan, seed):
    runs, rng = [], random.Random(seed)
    for rep in range(plan.get("repeats", 1)):
        block = list(plan["runs"])
        if plan.get("randomize", False):
            rng.shuffle(block)
        runs += [(rep, r) for r in block]
    return runs


# ---- preconditioning ------------------------------------------------------------

class History:
    """Rolling (t, imu, mcu) samples for slope checks."""

    def __init__(self, rig):
        self.rig, self.t, self.imu, self.mcu = rig, [], [], []

    def add(self):
        s = self.rig.state
        if not self.t or s["t_ms"] / 1000.0 > self.t[-1]:
            self.t.append(s["t_ms"] / 1000.0)
            self.imu.append(s["temp_c"])
            self.mcu.append(s["mcu_c"])

    def slope(self, which, window_s):
        t = np.array(self.t)
        y = np.array(getattr(self, which))
        sel = t >= t[-1] - window_s
        if t[-1] - t[0] < window_s or sel.sum() < 10:
            return None
        return float(np.polyfit(t[sel], y[sel], 1)[0]) * 60.0   # K/min


def wait_stable(rig, pc, target=None, label=""):
    """Until the IMU temperature slope over pc['stable_window_s'] is below
    pc['slope_K_per_min'] (and within tol of target, if given)."""
    h, t_end = History(rig), rig.now_s() + pc["max_wait_s"]
    while rig.now_s() < t_end:
        rig.sleep_device(1.0)
        h.add()
        sl = h.slope("imu", pc["stable_window_s"])
        if sl is None:
            continue
        near = target is None or abs(h.imu[-1] - target) <= pc["tol_K"]
        if abs(sl) <= pc["slope_K_per_min"] and near:
            return True
    print(f"  ! {label}: not stable after {pc['max_wait_s']} s, continuing", flush=True)
    return False


def idle_reference(rig, pc):
    print("Idle reference: heater off, fan off, waiting for a flat temperature ...", flush=True)
    rig.cmd("MODE IDLE")
    rig.cmd("FAN 0")
    wait_stable(rig, pc, label="idle reference")
    ref = {"imu_c": rig.state["temp_c"], "mcu_c": rig.state["mcu_c"], "t_s": rig.now_s()}
    print(f"  IMU {ref['imu_c']:.3f} degC, MCU {ref['mcu_c']:.2f} degC", flush=True)
    return ref


def cooldown(rig, pc, ref):
    """Fan at full until IMU and MCU are back near the idle reference, then
    fan off and wait for the IMU to sit flat at the reference."""
    hot = lambda s: s["temp_c"] > ref["imu_c"] + pc["tol_K"] or s["mcu_c"] > ref["mcu_c"] + pc["tol_K"]
    if hot(rig.state):
        rig.cmd("FAN 1")
        ok = rig.wait_for(lambda s: not hot(s), timeout_s=pc["max_wait_s"])
        rig.cmd("FAN 0")
        if not ok:
            print("  ! cooldown timeout", flush=True)
    rig.sleep_device(pc.get("settle_after_fan_s", 60))
    wait_stable(rig, pc, target=ref["imu_c"], label="cooldown")


# ---- one run --------------------------------------------------------------------

def execute(rig, run, run_dir, plan, ref):
    name, params, ff = resolve_controller(run)
    mode = run.get("mode", "CTRL")
    meta = {"run": run, "controller": name, "params": params, "ff": ff, "mode": mode,
            "plan": plan["name"], "idle_ref": ref, "host_start": dt.datetime.now().isoformat()}
    rig.open_files(run_dir)
    ext = None
    try:
        rig.cmd("MODE IDLE")
        rig.cmd(f"FAN {run.get('fan', 0)}")
        rig.cmd(f"SP {run.get('sp', 40.0)}")
        rig.cmd(f"FF {ff}")
        if mode == "CTRL":
            rig.cmd(" ".join(["CTRL", str(CTRL_IDS[name])] + [f"{p:.6f}" for p in params]))
        if mode == "EXT":
            ext = TUNABLE[name](params)
            ext.reset(run.get("sp", 40.0))
            rig.on_sample = lambda c: rig.send(f"U {ext.update(c['temp_c'], True):.6f}")
        rig.cmd(f"MODE {mode}")
        # The ack overtakes the next G line, so rig.state still shows the old mode;
        # without this wait the IDLE check below ends the run at once.
        rig.wait_for(lambda s: s.get("mode") == MODES[mode], timeout_s=2.0)
        t0 = rig.now_s()   # the mode is active from here
        meta["device_t0_s"] = t0
        events = sorted(run.get("events", []), key=lambda e: e[0])
        status = "ok"
        while rig.now_s() - t0 < run["duration_s"]:
            while events and rig.now_s() - t0 >= events[0][0]:
                rig.cmd(events.pop(0)[1])
            if rig.state.get("faults", 0):
                status = f"fault {rig.state['faults']}"
                break
            if mode != "IDLE" and rig.state.get("mode") == MODES["IDLE"]:
                status = "board dropped to IDLE"
                break
            rig.sleep_device(0.5)
        meta["status"] = status
    finally:
        rig.on_sample = None
        try:
            rig.cmd("MODE IDLE")
            rig.cmd("FAN 0")
        finally:
            meta["device_t1_s"] = rig.now_s()
            meta["host_end"] = dt.datetime.now().isoformat()
            rig.close_files()
            with open(os.path.join(run_dir, "meta.json"), "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2)
    return meta["status"]


# ---- main -------------------------------------------------------------------------

def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--port", help="serial port of the USB-UART adapter, e.g. COM7")
    ap.add_argument("--stlink", action="store_true",
                    help="no USB-UART: same protocol over ST-Link SWD (bench/stlink_transport.py)")
    ap.add_argument("--fake", action="store_true", help="simulated board (bench/fake_rig.py)")
    ap.add_argument("--speed", type=float, default=200.0, help="fake rig speed-up")
    ap.add_argument("--out", default=os.path.join(ROOT, "data"))
    ap.add_argument("--room", type=float, help="room temperature degC (asked if omitted)")
    ap.add_argument("--yes", action="store_true", help="skip operator prompts")
    ap.add_argument("--seed", type=int, default=0, help="run-order shuffle seed")
    ap.add_argument("--repeats", type=int, help="override the plan's repeats (pilot runs)")
    ap.add_argument("--vcal", type=float, help="VCC_IN scale: multimeter volts / board volts (E0)")
    ap.add_argument("--allow-assumed-tuning", action="store_true",
                    help="run 'tuned' controllers although tune.py used the assumed plant")
    args = ap.parse_args()

    with open(args.plan, encoding="utf-8") as f:
        plan = json.load(f)
    if args.repeats:
        plan["repeats"] = args.repeats
    if not args.fake:
        check_open_loop(plan)
        check_tuning(plan, args.allow_assumed_tuning)
    if args.fake:
        from fake_rig import FakeRig
        transport = FakeRig(v_in=plan.get("expect_vbat", 24.0), speed=args.speed)
    elif args.port:
        transport = SerialTransport(args.port)
    elif args.stlink:
        from stlink_transport import StlinkTransport
        os.makedirs(args.out, exist_ok=True)
        transport = StlinkTransport(os.path.join(args.out, dt.datetime.now().strftime("openocd_%Y%m%d_%H%M%S.log")))
    else:
        ap.error("--port, --stlink or --fake")

    rig = Rig(transport)
    rig.start()
    try:
        rig.cmd("MODE IDLE")
        rig.cmd("FAN 0")
        if args.vcal:
            rig.cmd(f"VCAL {args.vcal:.5f}")
            rig.sleep_device(0.3)   # next 100 ms sense tick applies it
        if plan.get("operator_check") and not args.yes:
            input(f"\nOPERATOR: {plan['operator_check']}\nEnter to continue, Ctrl+C to abort ... ")
        if "expect_vbat" in plan:
            v = rig.state["vbat"]
            if abs(v - plan["expect_vbat"]) > plan.get("vbat_tol", 0.5):
                raise SystemExit(f"VCC_IN reads {v:.2f} V, plan expects {plan['expect_vbat']} V")
        room = args.room
        if room is None and not args.yes:
            txt = input("Room temperature degC (Enter to skip): ").strip()
            room = float(txt) if txt else None

        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        session = os.path.join(args.out, f"{stamp}_{plan['name']}" + ("_FAKE" if args.fake else ""))
        os.makedirs(session, exist_ok=True)
        pc = plan.get("precondition", {})
        ref = idle_reference(rig, pc) if pc.get("cooldown") else None
        with open(os.path.join(session, "session.json"), "w", encoding="utf-8") as f:
            json.dump({"plan": plan, "room_c": room, "fake": args.fake, "seed": args.seed, "vcal": args.vcal,
                       "transport": "fake" if args.fake else "stlink" if args.stlink else f"serial {args.port}",
                       "idle_ref": ref, "start": stamp}, f, indent=2)

        todo = schedule(plan, args.seed)
        for i, (rep, run) in enumerate(todo):
            run_dir = os.path.join(session, f"{i:02d}_{run['id'].replace('+', 'p')}_r{rep}")
            print(f"[{i + 1}/{len(todo)}] {run['id']} rep {rep}", flush=True)
            if ref:
                cooldown(rig, pc, ref)
            t_host = time.time()
            status = execute(rig, run, run_dir, plan, ref)
            print(f"  -> {status} ({time.time() - t_host:.0f} s host)", flush=True)
            if args.stlink:
                print(f"     SWD: longest poll gap {transport.max_poll_gap_s:.2f} s, "
                      f"firmware TX drops {transport.tx_dropped()}", flush=True)
            if status.startswith("fault"):
                print("Stopping the plan on a board fault; inspect before continuing.", flush=True)
                break
        print("Session:", session)
    except KeyboardInterrupt:
        print("\nInterrupted: heater and fan off.", flush=True)
    finally:
        for c in ("MODE IDLE", "FAN 0"):
            try:
                rig.send(c)
            except Exception:
                pass
        rig.close()


if __name__ == "__main__":
    main()
