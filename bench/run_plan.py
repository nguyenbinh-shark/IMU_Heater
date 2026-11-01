"""Run an experiment plan (bench/plans/*.json) on the board or the fake rig.

    python run_plan.py plans/E3_compare_24V.json --port COM7
    python run_plan.py plans/E3_compare_24V.json --fake --speed 300 --yes   # dry run

Each run lands in data/<session>/<NN>_<id>_r<rep>/ with G.csv, C.csv,
events.csv and meta.json. Ctrl+C stops the heater and the fan before exiting.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import random
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
from controllers import TUNABLE  # noqa: E402
from protocol import CTRL_IDS, MODES  # noqa: E402
from rig import Rig, SerialTransport  # noqa: E402

TUNED = os.path.join(ROOT, "sim", "results", "tuned_params.json")   # unless the plan names "tuned_file"
ELF = os.path.join(ROOT, "firmware", "build", "imu_heater_rig.elf")
STEP_FIT = os.path.join(ROOT, "data", "stlink_20261022_115648", "first_order_fit.json")
IDLE_GUESS_C = 35.0        # powered idle BMI088 on 22/10: 31.9-34.7 degC
OPEN_LOOP_LIMIT_C = 55.0   # firmware trips at 60 degC; the 1 % fit has no slow board mode


class DeadlineReached(KeyboardInterrupt):
    """Unwind every experiment phase through its normal heater-off cleanup."""


class SafetyStop(RuntimeError):
    """Terminal host guard for a plan which explicitly declares host_limits."""


class DeadlineRig(Rig):
    def __init__(self, transport, stop_at=None, limits=None):
        super().__init__(transport)
        self.stop_at = stop_at
        self.limits = limits or {}
        self._seen_tick = None
        self._seen_at = time.monotonic()

    def check_deadline(self):
        if self.stop_at is not None and time.time() >= self.stop_at:
            raise DeadlineReached()
        if self.limits and self.state:
            tick = self.state.get("t_ms")
            if tick != self._seen_tick:
                self._seen_tick, self._seen_at = tick, time.monotonic()
            if time.monotonic() - self._seen_at > self.limits.get("max_telemetry_age_s", 3):
                raise SafetyStop("telemetry did not advance")
            if "max_duty_cnt" in self.limits and self.state.get("duty_cnt", 0) > self.limits["max_duty_cnt"]:
                raise SafetyStop(f"duty_cnt={self.state['duty_cnt']} exceeds max_duty_cnt={self.limits['max_duty_cnt']}")
            for field, limit, upper in [("temp_c", "max_temp_c", True),
                                         ("mcu_c", "max_mcu_c", True),
                                         ("vbat", "max_vbat", True),
                                         ("vbat", "min_vbat", False)]:
                if limit in self.limits and field in self.state:
                    value, bound = self.state[field], self.limits[limit]
                    if (value >= bound if upper else value <= bound):
                        raise SafetyStop(f"{field}={value:.3f} outside {limit}={bound}")

    def wait_for(self, pred, timeout_s, device_time=True):
        def checked(state):
            self.check_deadline()
            return pred(state)
        return super().wait_for(checked, timeout_s, device_time)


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


def tuned_path(plan):
    """The plan's frozen parameter file (relative to the repo), else sim/results/tuned_params.json."""
    return os.path.join(ROOT, plan["tuned_file"]) if "tuned_file" in plan else TUNED


def check_tuning(plan, allow_assumed):
    """Refuse 'tuned' runs while tuned_params.json still comes from the assumed plant."""
    if allow_assumed or not any("tuned" in run for run in plan["runs"]):
        return
    with open(tuned_path(plan), encoding="utf-8") as f:
        source = json.load(f).get("meta", {}).get("plant_source", "assumed defaults")
    if source == "assumed defaults":
        raise SystemExit("sim/results/tuned_params.json was tuned on the ASSUMED plant, which is far "
                         "from the board (docs/03). Run E1/E2, identify.py and tune.py --plant first, "
                         "or pass --allow-assumed-tuning for a deliberate pilot.")


# ---- plan helpers ------------------------------------------------------------

def resolve_controller(run, plan):
    """(kind name, params list, ff) from either 'tuned' or explicit fields."""
    if "tuned" in run:
        with open(tuned_path(plan), encoding="utf-8") as f:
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


def sha256(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def provenance(plan_path, plan):
    """Checksums of what fixes a run (plan, parameter file, firmware image) and the git state."""
    def git(*a):
        try:
            return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None
    tuned = tuned_path(plan) if any("tuned" in run for run in plan["runs"]) else None
    return {"plan_file": os.path.abspath(plan_path), "plan_sha256": sha256(plan_path),
            "tuned_file": tuned, "tuned_sha256": sha256(tuned) if tuned else None,
            "elf_sha256": sha256(ELF), "git_head": git("rev-parse", "HEAD"),
            "git_dirty": bool(git("status", "--porcelain", "--", "firmware", "bench", "sim"))}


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

    def mean(self, which, window_s):
        t = np.array(self.t)
        return float(np.mean(np.array(getattr(self, which))[t >= t[-1] - window_s]))

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            f.write("t_s,imu_c,mcu_c\n")
            f.writelines(f"{t:.3f},{a:.3f},{b:.3f}\n" for t, a, b in zip(self.t, self.imu, self.mcu))


def wait_stable(rig, pc, target=None, label="", window_s=None, mcu=False, history=None):
    """Until the IMU temperature slope over window_s (default pc['stable_window_s'])
    is below pc['slope_K_per_min'] (and within tol of target, if given); with mcu,
    the MCU sensor slope as well. Returns (ok, history)."""
    window_s = window_s or pc["stable_window_s"]
    h, t_end = history or History(rig), rig.now_s() + pc["max_wait_s"]
    while rig.now_s() < t_end:
        rig.sleep_device(1.0)
        h.add()
        sl = h.slope("imu", window_s)
        if sl is None:
            continue
        near = target is None or abs(h.imu[-1] - target) <= pc["tol_K"]
        flat = abs(sl) <= pc["slope_K_per_min"]
        if mcu:
            flat = flat and abs(h.slope("mcu", window_s)) <= pc["slope_K_per_min"]
        if flat and near:
            return True, h
    print(f"  ! {label}: not stable after {pc['max_wait_s']} s, continuing", flush=True)
    return False, h


def idle_reference(rig, pc, log_path=None):
    """Heater and fan off until IMU and MCU are both flat over pc['ref_window_s']
    (a board just reset or powered keeps warming for tens of minutes). The
    reference is the mean over that window: one quantised IMU reading or one
    noisy MCU sample would set it off by up to a step."""
    window_s = pc.get("ref_window_s", pc["stable_window_s"])
    print(f"Idle reference: heater off, fan off, waiting for IMU and MCU flat over {window_s:.0f} s ...",
          flush=True)
    rig.cmd("MODE IDLE")
    rig.cmd("FAN 0")
    ok, h = wait_stable(rig, pc, label="idle reference", window_s=window_s, mcu=True)
    if log_path:
        h.save(log_path)
    ref = {"imu_c": h.mean("imu", window_s), "mcu_c": h.mean("mcu", window_s), "t_s": rig.now_s(),
           "window_s": window_s, "stable": ok}
    print(f"  IMU {ref['imu_c']:.3f} degC, MCU {ref['mcu_c']:.2f} degC", flush=True)
    return ref


def cooldown(rig, pc, ref):
    """Cool until IMU and MCU are back near the idle reference, then
    fan off and wait for the IMU to sit flat at the reference. The MCU sensor
    moves in ~0.4 K ADC steps, so it is compared as a 60 s mean.
    Existing plans use full fan; cooldown_fan=0 requests passive cooling."""
    h, t_end = History(rig), rig.now_s() + pc["max_wait_s"]
    h.add()

    def hot():
        mcu = h.mean("mcu", 60.0) if h.t[-1] - h.t[0] >= 60.0 else float("inf")
        return h.imu[-1] > ref["imu_c"] + pc["tol_K"] or mcu > ref["mcu_c"] + pc["tol_K"]

    if rig.state["temp_c"] > ref["imu_c"] + pc["tol_K"]:
        rig.cmd(f"FAN {pc.get('cooldown_fan', 1)}")
    while hot() and rig.now_s() < t_end:
        rig.sleep_device(1.0)
        h.add()
    rig.cmd("FAN 0")
    if hot():
        print("  ! cooldown timeout", flush=True)
    rig.sleep_device(pc.get("settle_after_fan_s", 60))
    return wait_stable(rig, pc, target=ref["imu_c"], label="cooldown")[0]


# ---- one run --------------------------------------------------------------------

def execute(rig, run, run_dir, plan, ref, precondition_met=None):
    name, params, ff = resolve_controller(run, plan)
    mode = run.get("mode", "CTRL")
    meta = {"run": run, "controller": name, "params": params, "ff": ff, "mode": mode,
            "plan": plan["name"], "idle_ref": ref, "precondition_met": precondition_met,
            "host_start": dt.datetime.now().isoformat(), "status": "incomplete (host error)"}
    rig.open_files(run_dir)
    ext = None
    try:
        rig.cmd("MODE IDLE")
        rig.cmd(f"FAN {run.get('fan', 0)}")
        rig.cmd(f"SP {run.get('sp', 40.0)}")
        rig.cmd(f"FF {ff}")
        if mode == "CTRL":
            rig.cmd(" ".join(["CTRL", str(CTRL_IDS[name])] + [f"{p:.6f}" for p in params]))
        for c in plan.get("setup", []):   # e.g. "BOOST 0": settings that must hold before MODE
            rig.cmd(c)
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
        try:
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
        except TimeoutError as exc:   # telemetry stopped: the debug/serial link failed
            status = f"host link: {exc}"
        meta["status"] = status
    except DeadlineReached:
        meta["status"] = "interrupted (scheduled deadline)"
        raise
    except SafetyStop as exc:
        meta["status"] = f"host safety: {exc}"
        raise
    finally:
        rig.on_sample = None
        try:
            rig.cmd("MODE IDLE")
            rig.cmd("FAN 0")
        except (TimeoutError, RuntimeError, OSError) as exc:
            # The board drops to IDLE by itself after the 5 s link timeout.
            meta["shutdown_error"] = repr(exc)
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
    ap.add_argument("--resume", help="continue this session folder: same plan, seed and run order")
    ap.add_argument("--start", type=int, default=0, help="with --resume: index of the first run to do (0-based)")
    ap.add_argument("--resume-reason", default="", help="with --resume: why, saved in resume_<time>.json")
    ap.add_argument("--stop-at", help="absolute ISO 8601 deadline with timezone, e.g. 2026-10-24T20:00:00+07:00")
    args = ap.parse_args()
    stop_at = None
    if args.stop_at:
        deadline = dt.datetime.fromisoformat(args.stop_at)
        if deadline.tzinfo is None:
            ap.error("--stop-at requires a timezone offset")
        stop_at = deadline.timestamp()
        if time.time() >= stop_at:
            raise SystemExit("Scheduled deadline already reached; board not opened")
        print(f"Scheduled stop: {args.stop_at}", flush=True)

    with open(args.plan, encoding="utf-8") as f:
        plan = json.load(f)
    if args.repeats:
        plan["repeats"] = args.repeats
    resumed_seed = None
    if args.resume:
        with open(os.path.join(args.resume, "session.json"), encoding="utf-8") as f:
            old = json.load(f)
        if sha256(args.plan) != old["provenance"]["plan_sha256"]:
            raise SystemExit("--resume: the plan file changed since the session started")
        plan, resumed_seed = old["plan"], old["seed"]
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

    if not args.fake and os.name == "nt":
        # A sleeping PC stops the heartbeat and the board drops to IDLE mid-run.
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # CONTINUOUS | SYSTEM_REQUIRED
    rig = DeadlineRig(transport, stop_at, plan.get("host_limits"))
    session = args.resume
    try:
        rig.start()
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
        pc = plan.get("precondition", {})
        if args.resume:
            session, seed = args.resume, resumed_seed
            ref = (idle_reference(rig, pc, os.path.join(session, f"idle_reference_resume_{stamp}.csv"))
                   if pc.get("cooldown") else None)
            with open(os.path.join(session, f"resume_{stamp}.json"), "w", encoding="utf-8") as f:
                json.dump({"start_index": args.start, "room_c": room, "idle_ref": ref, "start": stamp,
                           "reason": args.resume_reason, "stop_at": args.stop_at,
                           "provenance": provenance(args.plan, plan)}, f, indent=2)
        else:
            seed = args.seed
            session = os.path.join(args.out, f"{stamp}_{plan['name']}" + ("_FAKE" if args.fake else ""))
            os.makedirs(session, exist_ok=True)
            ref = idle_reference(rig, pc, os.path.join(session, "idle_reference.csv")) if pc.get("cooldown") else None
            with open(os.path.join(session, "session.json"), "w", encoding="utf-8") as f:
                json.dump({"plan": plan, "room_c": room, "fake": args.fake, "seed": seed, "vcal": args.vcal,
                           "transport": "fake" if args.fake else "stlink" if args.stlink else f"serial {args.port}",
                           "idle_ref": ref, "start": stamp, "stop_at": args.stop_at,
                           "provenance": provenance(args.plan, plan)},
                          f, indent=2)

        todo = schedule(plan, seed)
        if plan.get("require_precondition") and ref and not ref.get("stable"):
            raise SafetyStop("initial idle reference did not satisfy precondition")
        host_errors = 0
        for i, (rep, run) in enumerate(todo):
            rig.check_deadline()
            if i < args.start:
                continue
            run_dir = os.path.join(session, f"{i:02d}_{run['id'].replace('+', 'p')}_r{rep}")
            attempt = 1
            while os.path.exists(run_dir + (f"_a{attempt}" if attempt > 1 else "")):
                attempt += 1   # a repeated attempt never overwrites the failed one
            run_dir += f"_a{attempt}" if attempt > 1 else ""
            print(f"[{i + 1}/{len(todo)}] {run['id']} rep {rep}" + (f" attempt {attempt}" if attempt > 1 else ""),
                  flush=True)
            t_host = time.time()
            try:
                met = cooldown(rig, pc, ref) if ref else None
                if plan.get("require_precondition") and ref and not met:
                    raise SafetyStop("cooldown precondition was not met; run not started")
                status = execute(rig, run, run_dir, plan, ref, met)
            except SafetyStop as exc:
                print(f"Stopping the plan on a host safety guard: {exc}", flush=True)
                break
            except (TimeoutError, RuntimeError, OSError) as exc:
                status = f"host error: {exc!r}"
            print(f"  -> {status} ({time.time() - t_host:.0f} s host)", flush=True)
            if args.stlink:
                try:
                    print(f"     SWD: longest poll gap {transport.max_poll_gap_s:.2f} s, "
                          f"firmware TX drops {transport.tx_dropped()}, link restarts {transport.recoveries}",
                          flush=True)
                except Exception as exc:
                    print(f"     SWD: status read failed {exc!r}", flush=True)
            if status.startswith("fault"):
                print("Stopping the plan on a board fault; inspect before continuing.", flush=True)
                break
            host_errors = host_errors + 1 if status.startswith("host") else 0
            if host_errors >= 2:
                print("Stopping the plan: the host link failed on two runs in a row.", flush=True)
                break
        print("Session:", session)
    except DeadlineReached:
        print("\nScheduled deadline reached: stopping heater and fan.", flush=True)
    except KeyboardInterrupt:
        print("\nInterrupted: heater and fan off.", flush=True)
    finally:
        shutdown = {"host_time": dt.datetime.now().astimezone().isoformat(),
                    "stop_at": args.stop_at, "errors": []}
        for c in ("MODE IDLE", "FAN 0"):
            try:
                rig.cmd(c)
            except Exception as exc:
                shutdown["errors"].append(repr(exc))
        try:
            # Bypass the elapsed experiment deadline only for the shutdown check.
            previous_tick = rig.state.get("t_ms", -1)
            shutdown["verified_off"] = Rig.wait_for(
                rig, lambda s: s.get("t_ms", -1) > previous_tick and
                s.get("mode") == 0 and s.get("duty_cnt") == 0 and s.get("fan_pm") == 0,
                timeout_s=3, device_time=False)
        except Exception as exc:
            shutdown["verified_off"] = False
            shutdown["errors"].append(repr(exc))
        shutdown["state"] = dict(rig.state)
        print("FINAL_OFF", json.dumps(shutdown), flush=True)
        if session and os.path.isdir(session):
            with open(os.path.join(session, dt.datetime.now().strftime("shutdown_%Y%m%d_%H%M%S.json")),
                      "w", encoding="utf-8") as f:
                json.dump(shutdown, f, indent=2)
        rig.close()


if __name__ == "__main__":
    main()
