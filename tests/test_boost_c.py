"""Firmware fast start (firmware/App/boost.c) on the host.

Unit checks of the phase logic, then the rig.c sequence (boost, settle,
preloaded PI) in closed loop with the first-order model fitted on the board,
a transport delay and the BMI088 sensor (1.28 s refresh, 0.125 K steps).
The model has no higher-order overshoot; that is what the margin covers on
the real board, so these runs check the logic, not the final tuning.

    python tests/test_boost_c.py      (needs gcc on PATH)
"""
import ctypes
import json
import math
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "tests", "build")
LIB = os.path.join(BUILD, "boost.dll" if os.name == "nt" else "libboost.so")
FIT = os.path.join(ROOT, "data", "stlink_20261022_115648", "first_order_fit.json")

OFF, FULL, SETTLE = 0, 1, 2
MAX_MS = 10000
SP = 40.0
PI = 1
PI_PARAMS = [-2.0, math.log10(20.0)]   # Kp 0.01 /K, Ti 20 s: the hold loop the bench uses


class Boost(ctypes.Structure):
    _fields_ = [("enabled", ctypes.c_uint8), ("phase", ctypes.c_uint8),
                ("gain", ctypes.c_float), ("tau", ctypes.c_float), ("margin", ctypes.c_float),
                ("settle_ms", ctypes.c_uint32), ("u_hold", ctypes.c_float),
                ("full_ms", ctypes.c_uint32), ("t_full_end", ctypes.c_uint32),
                ("t_settle_end", ctypes.c_uint32)]


_lib = None


def build_lib():
    """Build once per process: Windows keeps a loaded DLL locked."""
    global _lib
    if _lib is not None:
        return _lib
    os.makedirs(BUILD, exist_ok=True)
    app = os.path.join(ROOT, "firmware", "App")
    src = [os.path.join(app, "boost.c"), os.path.join(app, "controllers.c"),
           os.path.join(ROOT, "tests", "ctrl_shim.c")]
    subprocess.run(["gcc", "-O2", "-shared", "-static-libgcc", "-ffp-contract=off", "-I", app,
                    *src, "-o", LIB, "-lm"], check=True)
    lib = ctypes.CDLL(LIB)
    p = ctypes.POINTER(Boost)
    lib.boost_sizeof.restype = lib.ctrl_sizeof.restype = ctypes.c_size_t
    lib.boost_configure.argtypes = [p] + [ctypes.c_float] * 4
    lib.boost_disable.argtypes = [p]
    lib.boost_start.argtypes = [p, ctypes.c_float, ctypes.c_float, ctypes.c_uint32]
    lib.boost_start.restype = ctypes.c_uint8
    lib.boost_update.argtypes = [p, ctypes.c_uint32]
    lib.boost_update.restype = ctypes.c_uint8
    lib.boost_u.argtypes = [p]
    lib.boost_u.restype = ctypes.c_float
    lib.ctrl_configure.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_float), ctypes.c_int]
    lib.ctrl_reset.argtypes = [ctypes.c_void_p, ctypes.c_float]
    lib.ctrl_preload.argtypes = [ctypes.c_void_p, ctypes.c_float]
    lib.ctrl_update.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_int]
    lib.ctrl_update.restype = ctypes.c_float
    _lib = lib
    return lib


def model():
    with open(FIT, encoding="utf-8") as f:
        fit = json.load(f)
    # Steady rise at u = 1: the whole 5 % power cap.
    return fit["rise_at_one_percent_steady_c"] * 5.0, fit["tau_s"]


def closed_loop(lib, base, delay_s, margin=0.3, settle_s=5.0, seconds=120.0, sensor_phase=0.37):
    """rig.c in MODE CTRL with BOOST on, 1 ms ticks. Returns (full_ms, t, readings)."""
    gain, tau = model()
    b = Boost()
    assert lib.boost_configure(ctypes.byref(b), gain, tau, margin, settle_s) == 0
    ctrl = ctypes.create_string_buffer(lib.ctrl_sizeof())
    params = (ctypes.c_float * 2)(*PI_PARAMS)
    assert lib.ctrl_configure(ctrl, PI, params, 2) == 0

    quant = lambda temp: round((temp - 23.0) / 0.125) * 0.125 + 23.0
    temp, y = base, quant(base)
    lib.ctrl_reset(ctrl, SP)
    if lib.boost_start(ctypes.byref(b), SP, y, 0) == OFF:
        lib.ctrl_preload(ctrl, b.u_hold)
    u_ctrl = b.u_hold if b.phase == OFF else 0.0
    lag = [0.0] * int(round(delay_s * 1000))
    next_refresh, t_out, y_out = sensor_phase, [], []
    for ms in range(int(seconds * 1000)):
        t = ms / 1000.0
        new = t + 1e-9 >= next_refresh
        if new:
            y = quant(temp)
            next_refresh += 1.28
        if b.phase != OFF and lib.boost_update(ctypes.byref(b), ms) == OFF:
            lib.ctrl_preload(ctrl, b.u_hold)
            u_ctrl = b.u_hold
        if b.phase != OFF:
            u = lib.boost_u(ctypes.byref(b))
        else:
            if new:
                u_ctrl = lib.ctrl_update(ctrl, y, 1)
            u = u_ctrl
        lag.append(u)
        temp += 0.001 * (gain * lag.pop(0) - (temp - base)) / tau
        t_out.append(t)
        y_out.append(y)
    return b.full_ms, t_out, y_out


def first_in_band(t, y):
    return next((ti for ti, yi in zip(t, y) if abs(yi - SP) <= 0.5), None)


class BoostLogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = build_lib()

    def configured(self, settle_s=5.0):
        b = Boost()
        self.assertEqual(self.lib.boost_configure(ctypes.byref(b), 45.0, 15.0, 0.3, settle_s), 0)
        return b

    def test_struct_matches_c(self):
        self.assertEqual(ctypes.sizeof(Boost), self.lib.boost_sizeof())

    def test_rejects_implausible_parameters(self):
        b = self.configured()
        for bad in ([float("nan"), 15, .3, 5], [0.5, 15, .3, 5], [45, 0.1, .3, 5], [45, 15, -.1, 5],
                    [45, 15, 2.5, 5], [45, 15, .3, 31], [45, float("inf"), .3, 5]):
            with self.subTest(bad=bad):
                self.assertEqual(self.lib.boost_configure(ctypes.byref(b), *bad), -1)
                self.assertEqual((b.enabled, round(b.gain, 3), round(b.tau, 3)), (1, 45.0, 15.0))

    def test_full_phase_length_follows_first_order_model(self):
        b = self.configured()
        self.assertEqual(self.lib.boost_start(ctypes.byref(b), SP, 34.0, 0), FULL)
        expected = -15.0 * math.log(1 - (SP - 0.3 - 34.0) / 45.0) * 1000
        self.assertLessEqual(abs(b.full_ms - expected), 1.0)
        self.assertAlmostEqual(b.u_hold, 6.0 / 45.0, places=6)
        self.assertEqual(self.lib.boost_u(ctypes.byref(b)), 1.0)

    def test_simulator_fast_start_matches_firmware(self):
        sys.path.insert(0, os.path.join(ROOT, "sim"))
        from sim import Boost as SimBoost
        sim_boost = SimBoost(45.0, 15.0, 0.3, 5.0)
        for y0 in (20.0, 34.0, 39.5, 39.8, 41.0, -20.0):
            with self.subTest(y0=y0):
                b = self.configured()
                self.lib.boost_start(ctypes.byref(b), SP, y0, 0)
                full, hold_end, u_hold = sim_boost.plan(SP, y0)
                self.assertLessEqual(abs(b.full_ms - full * 1000), 1.0)
                self.assertAlmostEqual(b.u_hold, u_hold, places=6)
                self.assertEqual(b.phase == OFF, hold_end == 0.0)

    def test_phases_end_on_the_exact_ms_across_tick_wrap(self):
        b = self.configured(settle_s=5.0)
        start = 0xFFFFF000
        self.lib.boost_start(ctypes.byref(b), SP, 34.0, start)
        end_full = (start + b.full_ms) & 0xFFFFFFFF
        self.assertEqual(self.lib.boost_update(ctypes.byref(b), (end_full - 1) & 0xFFFFFFFF), FULL)
        self.assertEqual(self.lib.boost_update(ctypes.byref(b), end_full), SETTLE)
        self.assertAlmostEqual(self.lib.boost_u(ctypes.byref(b)), b.u_hold, places=6)
        end_settle = (end_full + 5000) & 0xFFFFFFFF
        self.assertEqual(self.lib.boost_update(ctypes.byref(b), (end_settle - 1) & 0xFFFFFFFF), SETTLE)
        self.assertEqual(self.lib.boost_update(ctypes.byref(b), end_settle), OFF)
        self.assertEqual(self.lib.boost_update(ctypes.byref(b), end_settle + 1), OFF)

    def test_zero_settle_hands_over_when_full_power_ends(self):
        b = self.configured(settle_s=0.0)
        self.lib.boost_start(ctypes.byref(b), SP, 34.0, 100)
        self.assertEqual(self.lib.boost_update(ctypes.byref(b), 100 + b.full_ms), OFF)

    def test_no_full_power_when_warm_or_disabled(self):
        b = self.configured()
        self.assertEqual(self.lib.boost_start(ctypes.byref(b), SP, 39.8, 0), OFF)
        self.assertAlmostEqual(b.u_hold, 0.2 / 45.0, places=6)
        self.assertEqual(self.lib.boost_start(ctypes.byref(b), SP, 41.0, 0), OFF)
        self.assertEqual(b.u_hold, 0.0)
        self.lib.boost_disable(ctypes.byref(b))
        self.assertEqual(self.lib.boost_start(ctypes.byref(b), SP, 25.0, 0), OFF)

    def test_unreachable_rise_is_bounded(self):
        b = self.configured()
        self.assertEqual(self.lib.boost_start(ctypes.byref(b), SP, -20.0, 0), FULL)
        self.assertEqual(b.full_ms, MAX_MS)
        self.assertEqual(b.u_hold, 1.0)


class BoostClosedLoopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = build_lib()

    def test_reaches_and_holds_band(self):
        # 0.63 s: fitted 1.27 s minus half a sensor period; 1.27 s: all of it as transport delay.
        for delay in (0.63, 1.27):
            for base in (30.0, 32.0, 34.0, 36.0, 38.0):
                with self.subTest(delay=delay, base=base):
                    full_ms, t, y = closed_loop(self.lib, base, delay)
                    first = first_in_band(t, y)
                    self.assertIsNotNone(first)
                    self.assertLessEqual(first, 6.0)
                    self.assertLessEqual(max(y), SP + 0.5)
                    self.assertTrue(all(abs(yi - SP) <= 0.5 for ti, yi in zip(t, y) if ti >= first))
                    self.assertLessEqual(full_ms, MAX_MS)

    def test_five_seconds_from_the_measured_baseline(self):
        # Baselines on 22/10 were 33.0-34.7 C.
        for delay in (0.63, 1.27):
            for base in (33.0, 34.0, 34.7):
                with self.subTest(delay=delay, base=base):
                    _, t, y = closed_loop(self.lib, base, delay, seconds=30.0)
                    self.assertLessEqual(first_in_band(t, y), 5.0)

    def test_cold_start_is_bounded_not_fast(self):
        # 5 % cap: 25 C cannot make 5 s; the full phase stays bounded and the band holds.
        full_ms, t, y = closed_loop(self.lib, 25.0, 1.27)
        self.assertLess(full_ms, MAX_MS)
        first = first_in_band(t, y)
        self.assertLessEqual(first, 10.0)
        self.assertLessEqual(max(y), SP + 0.5)


if __name__ == "__main__":
    unittest.main()
