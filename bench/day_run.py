"""Resume E3a, then E3c and E1, with one absolute deadline for every stage.

Only metadata and runner logs are inspected; E3a outcome analysis remains gated
on the prespecified complete-block check in paper/generated/complete_e3a.py.
"""
import argparse
import csv
import datetime as dt
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "bench"


def complete(session):
    info = json.loads((session / "session.json").read_text(encoding="utf-8"))
    expected = len(info["plan"]["runs"]) * info["plan"].get("repeats", 1)
    counts = [0] * expected
    for meta in session.glob("*/meta.json"):
        if json.loads(meta.read_text(encoding="utf-8")).get("status") == "ok":
            # A retry may say ok despite dropped telemetry. Apply the locked
            # exclusion rule before counting attempts, without reading outcomes.
            trace = meta.parent / "C.csv"
            if not trace.exists():
                continue
            with trace.open(newline="", encoding="utf-8") as stream:
                ticks = [float(row["t_ms"]) for row in csv.DictReader(stream)]
            if len(ticks) < 2 or any(not 0 < b - a <= 2000 for a, b in zip(ticks, ticks[1:])):
                continue
            index = int(meta.parent.name.split("_", 1)[0])
            if not 0 <= index < expected:
                return False
            counts[index] += 1
    return all(n == 1 for n in counts)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stop-at", required=True)
    ap.add_argument("--resume", type=Path, required=True)
    ap.add_argument("--start", type=int, required=True)
    ap.add_argument("--room", type=float, required=True)
    ap.add_argument("--out", type=Path, required=True, help="campaign log/status folder")
    ap.add_argument("--stages", nargs="+", choices=["E3a", "E3c", "E1"],
                    default=["E3a", "E3c", "E1"])
    ap.add_argument("--resume-reason", required=True,
                    help="current operator authorization and reason for resuming")
    args = ap.parse_args()
    deadline = dt.datetime.fromisoformat(args.stop_at)
    if deadline.tzinfo is None or deadline.timestamp() <= time.time():
        ap.error("deadline must be in the future and include a timezone")
    args.out.mkdir(parents=True, exist_ok=False)

    def state(status, **details):
        payload = {"status": status, "host_time": dt.datetime.now().astimezone().isoformat(),
                   "stop_at": args.stop_at, "room_c": args.room, "pid": os.getpid(),
                   **details}
        temporary = args.out / "state.tmp"
        temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temporary.replace(args.out / "state.json")
        print(json.dumps(payload), flush=True)

    try:
        try:
            with socket.create_connection(("127.0.0.1", 16666), timeout=.5):
                raise RuntimeError("OpenOCD port is already occupied; no runner started")
        except (ConnectionRefusedError, TimeoutError):
            pass
        stages = [
            ("E3a", "E3a_4fam_noFF_24V.json", ROOT / "data/E3a_4fam_noFF_24V_console.log",
             ["--resume", str(args.resume.resolve()), "--start", str(args.start), "--resume-reason",
              args.resume_reason]),
            ("E3c", "E3c_HACdu_onboard_vs_pc.json", ROOT / "data/E3c_HACdu_console.log", ["--seed", "20261024"]),
            ("E1", "E1_step_identification.json", ROOT / "data/E1_step_console.log", []),
        ]
        stages = [next(stage for stage in stages if stage[0] == name) for name in args.stages]
        for name, plan, log_path, extra in stages:
            if time.time() >= deadline.timestamp():
                state("deadline_reached", next_stage=name)
                return
            cmd = [sys.executable, "-X", "utf8", "-u", str(BENCH / "run_plan.py"),
                   str(BENCH / "plans" / plan), "--stlink", "--room", str(args.room), "--yes",
                   "--stop-at", args.stop_at, *extra]
            with log_path.open("a", encoding="utf-8") as log:
                log.write(f"\n=== RESUME {dt.datetime.now().astimezone().isoformat()} day campaign {name} ===\n")
                log.flush()
                offset = log_path.stat().st_size
                proc = subprocess.Popen(cmd, cwd=BENCH, stdout=log, stderr=subprocess.STDOUT,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                state("running", stage=name, runner_pid=proc.pid, log=str(log_path))
                code = proc.wait()
            with log_path.open("rb") as log:
                log.seek(offset)
                segment = log.read().decode("utf-8", errors="replace")
            off = [line for line in segment.splitlines() if line.startswith("FINAL_OFF ")]
            verified_off = bool(off and json.loads(off[-1].removeprefix("FINAL_OFF "))["verified_off"])
            if "Scheduled deadline reached" in segment:
                if not verified_off:
                    raise RuntimeError(f"{name} deadline reached but heater-off verification failed")
                state("deadline_reached", stage=name, runner_exit=code, verified_off=True)
                return
            sessions = [line.removeprefix("Session: ").strip() for line in segment.splitlines()
                        if line.startswith("Session: ")]
            if code or not sessions or any(word in segment for word in ("Stopping", "Traceback", "Interrupted")):
                raise RuntimeError(f"{name} stopped uncleanly (exit {code}); see {log_path}")
            session = Path(sessions[-1])
            if not session.is_absolute():
                session = BENCH / session
            if not complete(session):
                raise RuntimeError(f"{name} metadata does not show exactly one ok attempt per run")
            if not verified_off:
                raise RuntimeError(f"{name} heater-off verification failed")
            state("stage_complete", stage=name, session=str(session))
        state("complete")
    except Exception as exc:
        state("failed", error=repr(exc))
        raise


if __name__ == "__main__":
    main()
