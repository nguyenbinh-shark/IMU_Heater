"""Host side of the UART link: reader thread, heartbeat, command/ack, CSV logging.

All timing that matters is device time (t_ms of the G lines), so the same code
drives the real board and fake_rig.FakeRig running faster than real time.
"""
import csv
import os
import queue
import threading
import time

from protocol import BAUD, C_FIELDS, G_FIELDS, parse, temp_c


class SerialTransport:
    def __init__(self, port, baud=BAUD):
        import serial
        self.s = serial.Serial(port, baud, timeout=0.2)
        self.s.reset_input_buffer()

    def readline(self):
        b = self.s.readline()
        return b.decode("ascii", "replace") if b else None

    def write(self, text):
        self.s.write(text.encode("ascii"))

    def close(self):
        self.s.close()


class Rig:
    def __init__(self, transport, heartbeat_s=1.0):
        self.tr = transport
        self.state = {}             # latest G values, plus derived temp_c / mcu_c / vbat
        self.last_c = None
        self.events = []            # (host time, kind, text) of I/E lines and sent commands
        self.on_sample = None       # callback(c_dict) for every C line
        self._acks = queue.Queue()
        self._files = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._new_g = threading.Condition()
        self._hb = heartbeat_s

    # ---- lifecycle -------------------------------------------------------
    def start(self):
        threading.Thread(target=self._reader, daemon=True).start()
        threading.Thread(target=self._heartbeat, daemon=True).start()
        if not self.wait_for(lambda s: "t_ms" in s, timeout_s=5.0, device_time=False):
            raise RuntimeError("no telemetry from the board (port, baud, wiring?)")

    def close(self):
        self._stop.set()
        self.close_files()
        time.sleep(0.3)
        self.tr.close()

    # ---- commands --------------------------------------------------------
    def send(self, text):
        with self._lock:
            self.tr.write(text + "\n")
            self.events.append((time.time(), ">", text))
            if self._files:
                self._files["ev"].writerow([f"{time.time():.3f}", self.state.get("t_ms", ""), ">", text])

    def cmd(self, text, timeout_s=2.0):
        """Send and wait for I,OK / I,ERR. Raises on ERR or timeout."""
        while not self._acks.empty():
            self._acks.get_nowait()
        self.send(text)
        word = text.split()[0]
        t_end = time.time() + timeout_s
        while time.time() < t_end:
            try:
                fields = self._acks.get(timeout=0.1)
            except queue.Empty:
                continue
            if len(fields) >= 2 and fields[1] == word:
                if fields[0] == "OK":
                    return fields
                raise RuntimeError(f"board rejected '{text}': {','.join(fields)}")
        raise TimeoutError(f"no ack for '{text}'")

    # ---- time / waiting --------------------------------------------------
    def now_s(self):
        return self.state.get("t_ms", 0) / 1000.0

    def wait_for(self, pred, timeout_s, device_time=True):
        """Block until pred(state) is true. timeout_s is in device seconds unless
        device_time is False."""
        t0_dev, t0_host = self.now_s(), time.time()
        with self._new_g:
            while not pred(self.state):
                if device_time and self.now_s() - t0_dev > timeout_s:
                    return False
                if not device_time and time.time() - t0_host > timeout_s:
                    return False
                if time.time() - t0_host > max(timeout_s, 5.0) * 50 + 30:
                    raise TimeoutError("telemetry stalled")
                self._new_g.wait(timeout=0.5)
        return True

    def sleep_device(self, seconds):
        target = self.now_s() + seconds
        self.wait_for(lambda s: s.get("t_ms", 0) / 1000.0 >= target, timeout_s=seconds + 10)

    # ---- logging ---------------------------------------------------------
    def open_files(self, run_dir):
        os.makedirs(run_dir, exist_ok=True)
        fh = {k: open(os.path.join(run_dir, f"{k}.csv"), "w", newline="", encoding="utf-8")
              for k in ("G", "C", "events")}
        files = {"fh": fh,
                 "G": csv.writer(fh["G"]), "C": csv.writer(fh["C"]), "ev": csv.writer(fh["events"])}
        files["G"].writerow(["host_t"] + G_FIELDS)
        files["C"].writerow(["host_t"] + C_FIELDS)
        files["ev"].writerow(["host_t", "t_ms", "dir", "text"])
        with self._lock:
            self._files = files

    def close_files(self):
        with self._lock:
            files, self._files = self._files, None
        if files:
            for f in files["fh"].values():
                f.close()

    # ---- threads ---------------------------------------------------------
    def _reader(self):
        while not self._stop.is_set():
            try:
                line = self.tr.readline()
            except Exception as exc:  # serial unplugged
                self.events.append((time.time(), "!", repr(exc)))
                time.sleep(0.5)
                continue
            if not line:
                continue
            kind, data = parse(line)
            now = f"{time.time():.3f}"
            if kind == "G":
                g = dict(zip(G_FIELDS, data))
                g["temp_c"] = temp_c(g["traw"])
                g["mcu_c"] = g["mcu_mC"] / 1000.0
                g["vbat"] = g["vbat_mV"] / 1000.0
                with self._lock:
                    if self._files:
                        self._files["G"].writerow([now] + data)
                with self._new_g:
                    self.state = g
                    self._new_g.notify_all()
            elif kind == "C":
                c = dict(zip(C_FIELDS, data))
                c["temp_c"] = temp_c(c["traw"])
                with self._lock:
                    if self._files:
                        self._files["C"].writerow([now] + data)
                self.last_c = c
                if self.on_sample:
                    self.on_sample(c)
            elif kind in ("I", "E", "S"):
                self.events.append((time.time(), kind, ",".join(data)))
                with self._lock:
                    if self._files:
                        self._files["ev"].writerow([now, self.state.get("t_ms", ""), kind, ",".join(data)])
                if kind == "I" and data and data[0] in ("OK", "ERR"):
                    self._acks.put(data)
                if kind == "E":
                    print(f"[board] E,{','.join(data)}", flush=True)

    def _heartbeat(self):
        while not self._stop.wait(self._hb):
            try:
                self.send("HB")
            except Exception:
                pass
            # Flushed here, not per row: bench/monitor.py sees rows within a heartbeat
            # and the reader thread keeps its pace (a per-line flush slowed EXT mode).
            with self._lock:
                if self._files:
                    for f in self._files["fh"].values():
                        f.flush()
