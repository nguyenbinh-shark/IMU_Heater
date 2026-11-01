"""Hold the board idle (heater and fan off) until IMU and MCU temperatures are flat
over a long window, e.g. after power-up or after the room air conditioning changed.
run_plan.py's own idle reference uses a 600 s window at 0.05 K/min, which a slowly
drifting room passes too early.

    python wait_rest.py --stlink --window 1200 --slope 0.01 --log ../data/rest_<time>.csv

Exits 0 when flat, 1 on timeout.
"""
import argparse
import csv
import datetime as dt
import json
import os
import sys
import time

from rig import Rig, SerialTransport
from run_plan import History


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--stlink", action="store_true")
    ap.add_argument("--fake", action="store_true", help="simulated board (bench/fake_rig.py), for testing")
    ap.add_argument("--window", type=float, default=1200.0, help="s")
    ap.add_argument("--slope", type=float, default=0.01, help="K/min, both IMU and MCU")
    ap.add_argument("--max-wait", type=float, default=10800.0, help="s")
    ap.add_argument("--log", required=True, help="CSV of t_s, imu_c, mcu_c")
    args = ap.parse_args()
    if args.fake:
        from fake_rig import FakeRig
        transport = FakeRig(speed=200.0)
    elif args.stlink:
        from stlink_transport import StlinkTransport
        transport = StlinkTransport(os.path.splitext(args.log)[0] + "_openocd.log")
    elif args.port:
        transport = SerialTransport(args.port)
    else:
        ap.error("--port, --stlink or --fake")
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    rig = Rig(transport)
    ok = False
    h = History(rig)
    live_path = os.path.splitext(args.log)[0] + "_live.csv"
    live = open(live_path, "w", newline="", encoding="utf-8")
    writer = csv.writer(live)
    writer.writerow(["host_time", "t_s", "imu_c", "mcu_c", "vbat", "duty_cnt", "fan_pm", "mode", "faults"])
    live.flush()
    try:
        rig.start()
        rig.cmd("MODE IDLE")
        rig.cmd("FAN 0")
        t_end, last_print = rig.now_s() + args.max_wait, 0.0
        while rig.now_s() < t_end:
            rig.sleep_device(5.0)
            h.add()
            state = dict(rig.state)
            writer.writerow([dt.datetime.now().astimezone().isoformat(), rig.now_s(), state["temp_c"],
                             state["mcu_c"], state["vbat"], state["duty_cnt"], state["fan_pm"],
                             state["mode"], state["faults"]])
            live.flush()
            if state["faults"] or state["mode"] or state["duty_cnt"] or state["fan_pm"]:
                raise RuntimeError("idle stabilization saw a fault or nonzero heater/fan state")
            si, sm = h.slope("imu", args.window), h.slope("mcu", args.window)
            if time.time() - last_print > 60:
                print(json.dumps({"phase": "idle_stabilization", "t_s": rig.now_s(),
                    "imu_c": state["temp_c"], "mcu_c": state["mcu_c"], "vbat": state["vbat"],
                    "imu_slope_K_min": si, "mcu_slope_K_min": sm,
                    "window_collected_s": h.t[-1]-h.t[0], "window_required_s": args.window,
                    "mode": state["mode"], "duty_cnt": state["duty_cnt"]}), flush=True)
                last_print = time.time()
            if si is None:
                continue
            if abs(si) <= args.slope and abs(sm) <= args.slope:
                ok = True
                break
        print(("flat" if ok else "timeout") + f": IMU {h.mean('imu', args.window):.3f} degC, "
              f"MCU {h.mean('mcu', args.window):.2f} degC over the last {args.window:.0f} s", flush=True)
    finally:
        live.close()
        h.save(args.log)
        shutdown = {"verified_off": False, "errors": []}
        for command in ("MODE IDLE", "FAN 0"):
            try:
                rig.cmd(command)
            except Exception as exc:
                shutdown["errors"].append(repr(exc))
        try:
            previous = rig.state.get("t_ms", -1)
            shutdown["verified_off"] = rig.wait_for(lambda s: s.get("t_ms", -1)>previous and
                s.get("mode")==0 and s.get("duty_cnt")==0 and s.get("fan_pm")==0,
                timeout_s=3, device_time=False)
        except Exception as exc:
            shutdown["errors"].append(repr(exc))
        shutdown["state"] = dict(rig.state)
        print("FINAL_OFF", json.dumps(shutdown), flush=True)
        rig.close()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
