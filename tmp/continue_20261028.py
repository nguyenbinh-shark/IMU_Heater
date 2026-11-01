"""Queue the authorized E3a -> E1 campaign behind the existing idle rest process."""
import ctypes
from ctypes import wintypes
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = Path((ROOT / "tmp/current_campaign.txt").read_text())
initial = json.loads((OUT / "state.json").read_text())
REST_PID = initial["rest_pid"]
TZ = dt.timezone(dt.timedelta(hours=7))
STOP = dt.datetime.now(TZ) + dt.timedelta(hours=12)


def state(phase, **details):
    payload = {**initial, "phase": phase, "condition_confirmation": "26 C, 24 V, no fan; user confirmed",
               "updated": dt.datetime.now(TZ).isoformat(), "stop_at": STOP.isoformat(), **details}
    temp = OUT / "state.tmp"
    temp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    temp.replace(OUT / "state.json")
    print(json.dumps(payload), flush=True)


def main():
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    api.OpenProcess.restype = wintypes.HANDLE
    api.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    api.WaitForSingleObject.restype = wintypes.DWORD
    api.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = api.OpenProcess(0x100000 | 0x1000, False, REST_PID)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        state("waiting_for_initial_rest", supervisor_pid=__import__("os").getpid())
        while True:
            result = api.WaitForSingleObject(handle, 1000)
            if result == 0:
                break
            if result != 258:
                raise RuntimeError(f"WaitForSingleObject failed: {result}")
            if time.time() >= STOP.timestamp():
                raise RuntimeError("Campaign deadline elapsed during initial idle rest")
        code = wintypes.DWORD()
        if not api.GetExitCodeProcess(handle, ctypes.byref(code)):
            raise ctypes.WinError(ctypes.get_last_error())
        log = (OUT / "rest_console.log").read_text(encoding="utf-8")
        if code.value or not any(line.startswith("flat:") for line in log.splitlines()):
            raise RuntimeError(f"Initial rest did not complete cleanly, exit={code.value}")
    finally:
        api.CloseHandle(handle)

    # day_run owns the only ST-Link session after wait_rest has closed it.
    command = [sys.executable, "-X", "utf8", "-u", str(ROOT / "bench/day_run.py"),
               "--stop-at", STOP.isoformat(), "--resume",
               str(ROOT / "data/20261023_134657_E3a_4fam_noFF_24V"),
               "--start", "18", "--room", "26", "--out", str(OUT / "measurements"),
               "--stages", "E3a", "E1", "--resume-reason",
               "2026-10-28: user authorizes flashing experiment firmware and continuing E3a then E1; "
               "user confirms room 26 C, supply 24 V, no fan. Reflashed ELF hash matches frozen session. "
               "Prior index 18 stopped at scheduled deadline; restart in new attempt directory."]
    with (OUT / "measurement_console.log").open("w", encoding="utf-8") as stream:
        runner = subprocess.Popen(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
        state("measurement_campaign_running", campaign_pid=runner.pid)
        result = runner.wait()
    measurement_state = json.loads((OUT / "measurements/state.json").read_text(encoding="utf-8"))
    state(measurement_state["status"], campaign_exit=result,
          measurement_state=measurement_state)
    if result:
        raise RuntimeError(f"Measurement campaign exited with code {result}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        state("failed", error=repr(exc))
        raise
