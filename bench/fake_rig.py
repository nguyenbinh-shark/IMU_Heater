"""Simulated board speaking the firmware protocol, for testing the bench
scripts without hardware. Uses the sim plant and controllers; runs `speed`
times faster than real time. Not a substitute for real data.

Differences from the firmware, all deliberate: one 20 ms step per telemetry
line (the vendor loop runs at 50 Hz, not 1 kHz), the link watchdog uses
host time so a 1 s host heartbeat still counts at any speed, and there is no
STALE_TEMP or MCU_OVERTEMP check (the simulated register never freezes, the
simulated MCU stays cool) and no BOOST fast start (only "BOOST 0" is acked).
"""
import os
import queue
import sys
import threading
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "sim"))
from controllers import TUNABLE, VendorBaseline  # noqa: E402
from plant import PlantParams, ThermalPlant, heater_power  # noqa: E402

DT = 0.02
T_PERIOD, T_GRACE = 1.28, 0.04
FAKE_K_FAN = 2.0          # air factor = 1 + K * fan
FAKE_TCO = (0.012, -0.008, 0.015)   # deg/s per K, per axis
FAKE_BIAS = (0.05, -0.12, 0.08)     # deg/s at 25 degC
FAKE_GYRO_NOISE = 0.05              # deg/s rms per 1 kHz sample


class FakeRig:
    def __init__(self, params=None, t_amb=25.0, v_in=24.0, speed=200.0, seed=0, phase=0.37):
        self.p = params or PlantParams()
        self.plant = ThermalPlant(self.p)
        self.t_amb, self.v_in, self.speed = t_amb, v_in, speed
        self.rng = np.random.default_rng(seed)
        # Start at idle equilibrium (board powered, heater off).
        self.x = self.plant.steady_state(0.0, t_amb)
        self.t = 0.0
        self.next_temp = phase
        self.temp_raw = None
        self.last_change = 0.0
        self.mode, self.faults = 0, 0
        self.ctrl_kind, self.ctrl = 0, VendorBaseline()
        self.ctrl.reset(40.0)
        self.params, self.ff, self.sp = [], 0, 40.0
        self.u_ext = self.duty_open = self.fan = self.u_ctrl = 0.0
        self.duty = 0.0
        self.seq = 0
        self.last_cmd_host = time.time()
        self.out = queue.Queue()
        self.inbox = queue.Queue()
        self._stop = threading.Event()
        self._held_raw = int(round((self.x[1] - 23.0) / 0.125))
        self.out.put("I,BOOT,fake-rig,30,15,0\n")
        threading.Thread(target=self._run, daemon=True).start()

    # ---- transport interface ------------------------------------------------
    def readline(self):
        try:
            return self.out.get(timeout=0.2)
        except queue.Empty:
            return None

    def write(self, text):
        for line in text.splitlines():
            self.inbox.put(line)

    def close(self):
        self._stop.set()

    # ---- firmware behaviour --------------------------------------------------
    def _reply(self, *f):
        self.out.put(",".join(str(x) for x in f) + "\n")

    def _apply(self):
        if self.faults or self.mode == 0:
            self.duty = 0.0
        elif self.mode == 1:
            scale = (self.p.v_nom / self.v_in) ** 2
            cap = min(self.p.duty_max * max(scale, 1.0), self.p.duty_abs)
            self.duty = min(max(self.duty_open, 0.0), cap)
        else:
            u = self.u_ext if self.mode == 2 else self.u_ctrl
            self.duty, _ = heater_power(u, self.v_in, self.p, self.ff)

    def _command(self, line):
        t = line.split()
        if not t:
            return
        self.last_cmd_host = time.time()
        c = t[0]
        try:
            if c == "HB":
                return
            if c == "PING":
                return self._reply("I", "PONG")
            if c == "MODE":
                m = {"IDLE": 0, "OPEN": 1, "EXT": 2, "CTRL": 3}[t[1]]
                if m and self.faults:
                    return self._reply("I", "ERR", c, "fault")
                if m == 3:
                    self.ctrl.reset(self.sp)
                    self.u_ctrl = 0.0
                self.u_ext = 0.0 if m == 2 else self.u_ext
                self.duty_open = 0.0 if m == 1 else self.duty_open
                self.mode = m
            elif c == "DUTY":
                self.duty_open = float(t[1])
            elif c == "U":
                self.u_ext = min(max(float(t[1]), 0.0), 1.0)
                return self._apply()
            elif c == "CTRL":
                kind, p = int(t[1]), [float(x) for x in t[2:]]
                self.ctrl = VendorBaseline() if kind == 0 else list(TUNABLE.values())[kind - 1](p)
                self.ctrl_kind, self.params = kind, p
                self.ctrl.reset(self.sp)
                self.u_ctrl = 0.0
            elif c == "FF":
                self.ff = int(t[1] == "1")
            elif c == "SP":
                self.sp = float(t[1])
                self.ctrl.sp = self.sp
            elif c == "FAN":
                self.fan = min(max(float(t[1]), 0.0), 1.0)
            elif c == "RST":
                self.ctrl.reset(self.sp)
                self.u_ctrl = 0.0
            elif c == "CLR":
                self.faults = 0
            elif c == "VCAL":
                pass
            elif c == "BOOST" and t[1:] == ["0"]:
                pass   # no fast start here, so disabling it is a no-op
            elif c == "?":
                return self._reply("S", self.mode, self.ctrl_kind, self.ff, int(self.sp * 1000),
                                   int(self.fan * 1000), self.faults, 0, 1000000, len(self.params),
                                   *[int(round(x * 1e6)) for x in self.params])
            else:
                return self._reply("I", "ERR", c, "unknown/args")
        except (IndexError, ValueError, KeyError):
            return self._reply("I", "ERR", c, "unknown/args")
        self._apply()
        self._reply("I", "OK", *t[:2])

    def _sample(self, fallback):
        self.seq += 1
        if self.mode == 3 and self.ctrl_kind != 0:
            self.u_ctrl = self.ctrl.update(self.temp_raw * 0.125 + 23.0, True)
            self._apply()
        u = self.u_ext if self.mode == 2 else self.u_ctrl
        self._reply("C", int(self.t * 1000), self.seq, self.temp_raw, fallback, self.mode,
                    self.ctrl_kind, self.ff, int(self.sp * 1000), int(round(u * 1e6)),
                    int(round(self.duty * 10000)), int(self.v_in * 1000), 900)
        self._await_u = self.mode == 2

    def _step(self):
        # EXT mode: on hardware the PC answers within ms of a 1.28 s period; at
        # `speed`x that latency would be seconds of device time, so wait for U.
        t_wait = time.time() + 0.5
        while getattr(self, "_await_u", False) and time.time() < t_wait:
            try:
                line = self.inbox.get(timeout=0.05)
            except queue.Empty:
                continue
            self._command(line)
            if line.startswith("U "):
                self._await_u = False
        self._await_u = False
        while not self.inbox.empty():
            self._command(self.inbox.get())
        if self.mode and time.time() - self.last_cmd_host > 5.0:
            self.mode = 0
            self._reply("E", "LINK_TIMEOUT")
        # BMI088 register refresh, then the firmware's 20 ms poll
        if self.t + 1e-9 >= self.next_temp:
            self._held_raw = int(round((self.x[1] - 23.0) / 0.125))
            self.next_temp += T_PERIOD
        raw = self._held_raw
        if raw * 0.125 + 23.0 >= 60.0 and not self.faults & 2:
            self.faults |= 2
            self.mode, self.fan = 0, 1.0
            self._reply("E", "OVERTEMP")
        if self.temp_raw is None or raw != self.temp_raw:
            self.temp_raw, self.last_change = raw, self.t
            self._sample(0)
        elif self.t - self.last_change >= T_PERIOD + T_GRACE:
            self.last_change += T_PERIOD
            self._sample(1)
        if self.mode == 3 and self.ctrl_kind == 0:
            self.u_ctrl = self.ctrl.update(self.temp_raw * 0.125 + 23.0, False)
        self._apply()

        p_heat = self.duty * self.v_in ** 2 / self.p.r_heater
        air = 1.0 + FAKE_K_FAN * self.fan
        self.x = self.plant.step(self.x, p_heat, self.t_amb, air, DT)
        self.t += DT

        g = [b + k * (self.x[1] - 25.0) + self.rng.normal(0, FAKE_GYRO_NOISE / np.sqrt(20))
             for b, k in zip(FAKE_BIAS, FAKE_TCO)]
        mcu = self.x[2] + 3.0
        self._reply("G", int(self.t * 1000), *[int(round(v * 1e4)) for v in g], 20, self.temp_raw,
                    int(self.v_in * 1000), int(mcu * 1000), int(round(self.duty * 10000)),
                    int(self.fan * 1000), self.mode, self.faults)

    def _run(self):
        t_host0 = time.time()
        while not self._stop.is_set():
            self._step()
            # Backpressure: never run ahead of the reader, or acks arrive late.
            while self.out.qsize() > 200 and not self._stop.is_set():
                time.sleep(0.001)
            lag = self.t / self.speed - (time.time() - t_host0)
            if lag > 0:
                time.sleep(lag)
