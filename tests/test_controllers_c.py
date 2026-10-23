"""Check that firmware/App/controllers.c reproduces sim/controllers.py.

Builds the C file as a host shared library (gcc on PATH), feeds the same
measurement sequences to both implementations and compares u step by step.

    python tests/test_controllers_c.py      (or: pytest tests)
"""
import ctypes
import json
import os
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "sim"))
from controllers import (FuzzyMamdaniPI, FuzzyPure, FuzzyPurePI, FuzzyPurePI15, HACPI, HACPure,  # noqa: E402
                         HACPurePI, HACPurePI15, HACPurePI4H, FuzzyPurePI4H, PIController, VendorBaseline)

BUILD = os.path.join(ROOT, "tests", "build")
LIB = os.path.join(BUILD, "ctrl.dll" if os.name == "nt" else "libctrl.so")
KINDS = {"Vendor": 0, "PI": 1, "Fuzzy": 2, "HAC": 3, "Fuzzypure": 4, "HACpure": 5, "FuzzypurePI": 6, "HACpurePI": 7,
         "FuzzypurePI15": 8, "HACpurePI15": 9, "HACpurePI4H": 10, "FuzzypurePI4H": 11}
PY = {"Vendor": lambda p: VendorBaseline(), "PI": PIController, "Fuzzy": FuzzyMamdaniPI, "HAC": HACPI,
      "Fuzzypure": FuzzyPure, "HACpure": HACPure, "FuzzypurePI": FuzzyPurePI, "HACpurePI": HACPurePI,
      "FuzzypurePI15": FuzzyPurePI15, "HACpurePI15": HACPurePI15, "HACpurePI4H": HACPurePI4H, "FuzzypurePI4H": FuzzyPurePI4H}
TOL = 2e-4  # float32 firmware vs float64 reference


def build_lib():
    os.makedirs(BUILD, exist_ok=True)
    src = [os.path.join(ROOT, "firmware", "App", "controllers.c"),
           os.path.join(ROOT, "tests", "ctrl_shim.c")]
    cmd = ["gcc", "-O2", "-shared", "-static-libgcc", "-ffp-contract=off",
           "-I", os.path.join(ROOT, "firmware", "App"), *src, "-o", LIB, "-lm"]
    subprocess.run(cmd, check=True)
    lib = ctypes.CDLL(LIB)
    lib.ctrl_sizeof.restype = ctypes.c_size_t
    lib.ctrl_configure.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_float), ctypes.c_int]
    lib.ctrl_reset.argtypes = [ctypes.c_void_p, ctypes.c_float]
    lib.ctrl_preload.argtypes = [ctypes.c_void_p, ctypes.c_float]
    lib.ctrl_update.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_int]
    lib.ctrl_update.restype = ctypes.c_float
    return lib


def sequences(rng, n=3000):
    """Measurement sequences: warm-up ramp then 0.125 K-quantised wander around
    the setpoint, plus a hard step down (saturation, anti-windup)."""
    t = np.arange(n)
    warm = 25.0 + 15.0 * (1 - np.exp(-t / 40.0))
    wander = np.cumsum(rng.normal(0, 0.05, n))
    y = warm + np.where(t > 300, wander - wander[300], 0.0)
    y[2000:2200] -= 3.0
    yq = np.round(y / 0.125) * 0.125
    new = (t % 4) == 0  # sensor refresh every 4th call, like DT = 0.32 s in sim
    return yq, new


def run_pair(lib, name, params, y, new, sp=40.0):
    buf = ctypes.create_string_buffer(lib.ctrl_sizeof())
    arr = (ctypes.c_float * max(len(params), 1))(*params)
    assert lib.ctrl_configure(buf, KINDS[name], arr, len(params)) == 0
    lib.ctrl_reset(buf, sp)
    ref = PY[name](params)
    ref.reset(sp)
    worst = 0.0
    for k, (yi, ni) in enumerate(zip(y, new)):
        if k == 1500:   # firmware fast start hands over mid-run
            lib.ctrl_preload(buf, 0.37)
            ref.preload(0.37)
        uc = lib.ctrl_update(buf, float(yi), int(ni))
        up = ref.update(float(yi), bool(ni))
        worst = max(worst, abs(uc - up))
    return worst


def cases():
    tuned = os.path.join(ROOT, "sim", "results", "tuned_params.json")
    out = [("Vendor", []), ("PI", [0.0, 2.0]), ("Fuzzy", [0.3, 1.5, -1.5, 1.0, 1.0]),
           ("HAC", [0.3, 1.5, -1.5, 0.5, 0.5]), ("Fuzzy", [-0.7, 0.3, -0.6, 1.8, 0.5]),
           ("HAC", [-0.8, 0.2, -0.5, 0.25, 0.75]),
           ("Fuzzy", [-0.5, 0.3, -1.0, 1.4, 0.7, 0.3, 0.65]), ("HAC", [-0.5, 0.3, -1.0, 0.1, 0.8, 0.3, 0.65]),
           ("HAC", [-0.4, 0.2, -1.2, 0.9, 0.2, 0.8, 0.2]),
           ("Fuzzypure", [0.5, 1.0, 0.5, 1.0, 0.35, 1.0]), ("Fuzzypure", [0.3, 2.2, 0.7, 0.5, 0.2, 1.6]),
           ("HACpure", [0.5, 0.5, 0.5, 0.5, 0.35, 0.5]), ("HACpure", [0.3, 0.1, 0.7, 0.9, 0.2, 0.6]),
           ("FuzzypurePI", [1.0, 1.0, 1.0]), ("FuzzypurePI", [2.5, 0.6, 1.8]),
           ("HACpurePI", [0.5, 0.5, 0.5]), ("HACpurePI", [0.2, 0.7, 0.95]),
           ("FuzzypurePI15", [1.0, 1.0, 1.0]), ("FuzzypurePI15", [2.5, 0.6, 2.8]),
           ("HACpurePI15", [0.5, 0.5, 0.5]), ("HACpurePI15", [0.2, 0.7, 0.95]),
           ("HACpurePI4H", [0.5] * 9), ("HACpurePI4H", [0.4, 0.3, 0.6, 0.6, 0.2, 0.8, 0.3, 0.07, 0.5]),
           ("FuzzypurePI4H", [0.5] * 9), ("FuzzypurePI4H", [0.4, 0.3, 0.6, 0.6, 0.2, 0.8, 0.3, 0.07, 0.5])]
    if os.path.exists(tuned):
        with open(tuned, encoding="utf-8") as f:
            for key, v in json.load(f)["controllers"].items():
                out.append((key.replace("+FF", ""), v["params"]))
    return out


def test_c_matches_python():
    lib = build_lib()
    rng = np.random.default_rng(0)
    failures = []
    for name, params in cases():
        for _ in range(3):
            y, new = sequences(rng)
            worst = run_pair(lib, name, params, y, new)
            print(f"{name:7s} {np.round(params, 3).tolist()!s:45s} max|du| = {worst:.2e}")
            if worst > TOL:
                failures.append((name, params, worst))
    assert not failures, failures


if __name__ == "__main__":
    test_c_matches_python()
    print("OK: C controllers match the Python reference")
