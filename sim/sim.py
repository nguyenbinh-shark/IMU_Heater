"""Closed-loop simulation and metrics."""
import math
from collections import deque
from dataclasses import dataclass

import numpy as np

from plant import Bmi088TempSensor, PlantParams, ThermalPlant, heater_power

SETPOINT = 40.0
DT = 0.32                 # s, plant sub-step: 4 per BMI088 update
BAND = 0.5                # K, settling band
GATE_SAMPLES = 10         # consecutive sensor samples (12.8 s) before gyro calibration ...
GATE_SPREAD = 0.125       # K, ... all in BAND and within one LSB of each other (bench/metrics.py)
STEADY_WINDOW = 300.0     # s, steady-state window ending at the disturbance (or run end)
GYRO_TCO = 0.015          # deg/s per K, BMI088 zero-rate offset over temperature (typ.)
YAW_WINDOW = 600.0        # s after the bias lock; fixed so late locks don't look better


@dataclass(frozen=True)
class Boost:
    """Firmware fast start (firmware/App/boost.c): u = 1 for the first-order time
    to reach setpoint - margin, then u_hold = (sp - y0) / gain for `settle` s,
    then the controller starts preloaded with u_hold. No boost when y0 is
    already within the margin: the controller starts preloaded at once."""
    gain: float               # K per unit u
    tau: float                # s
    margin: float = 0.3       # K
    settle: float = 5.0       # s
    max_full: float = 10.0    # s, BOOST_MAX_MS

    def plan(self, setpoint, y0):
        """(end of full power s, end of hold s, u_hold)."""
        hold = min(max((setpoint - y0) / self.gain, 0.0), 1.0)
        rise = setpoint - self.margin - y0
        if rise <= 0.0:
            return 0.0, 0.0, hold
        frac = rise / self.gain
        full = min(-self.tau * math.log(1.0 - frac), self.max_full) if frac < 1.0 else self.max_full
        return full, full + self.settle, hold


def simulate(ctrl, scen, params: PlantParams, ff: bool, setpoint=SETPOINT, dt=DT, phase=0.0, boost=None):
    plant = ThermalPlant(params)
    sensor = Bmi088TempSensor(phase)
    ctrl.reset(setpoint)
    n = int(round(scen.duration / dt))
    x = np.full(3, scen.env(0.0)[0])  # cold boot: whole board at ambient
    out = {k: np.empty(n) for k in ("t", "T", "y", "new", "u", "duty", "P", "v", "ta")}
    u = 0.0
    t_full = t_hold = 0.0
    started = boost is None
    # The register reads the die temperature sensor_delay s ago (linear interpolation
    # between plant sub-steps), as in the identification (bench/identify_logs.py).
    lag = params.sensor_delay / dt
    lag_i, lag_w = int(lag), lag - int(lag)
    hist = deque([x[1]] * (lag_i + 2), maxlen=lag_i + 2)  # hist[j]: j sub-steps ago
    for k in range(n):
        t = k * dt
        ta, v, air = scen.env(t)
        hist.appendleft(x[1])
        new, y = sensor.sample(t, (1 - lag_w) * hist[lag_i] + lag_w * hist[lag_i + 1])
        if not started and k == 0:
            t_full, t_hold, u_hold = boost.plan(setpoint, y)
        boosting = t < t_hold
        if boosting:
            u = 1.0 if t < t_full else u_hold
        else:
            if not started:
                ctrl.preload(u_hold)
                u, started = u_hold, True
            if new or ctrl.every_call:
                u = ctrl.update(y, new)
        duty, p = heater_power(u, v, params, ff or boosting)  # fast start always compensated (rig.c)
        for key, val in (("t", t), ("T", x[1]), ("y", y), ("new", new), ("u", u),
                         ("duty", duty), ("P", p), ("v", v), ("ta", ta)):
            out[key][k] = val
        x = plant.step(x, p, ta, air, dt)
    out["new"] = out["new"].astype(bool)
    return out


def _rms(a):
    return float(np.sqrt(np.mean(a ** 2))) if a.size else float("nan")


def metrics(tr, scen, setpoint=SETPOINT):
    t, e = tr["t"], tr["T"] - setpoint
    end_settle = scen.disturbance if scen.disturbance is not None else scen.duration
    pre = t < end_settle
    m = {"overshoot_K": float(max(e[pre].max(), 0.0))}

    # Settling: first time after which |e| <= BAND until the disturbance / end.
    outside = np.flatnonzero(pre & (np.abs(e) > BAND))
    last_out = outside[-1] if outside.size else -1
    m["settle_s"] = float(t[last_out + 1]) if last_out + 1 < pre.sum() else float("nan")

    steady = (t >= end_settle - STEADY_WINDOW) & pre
    m["ss_mean_K"] = float(e[steady].mean())
    m["ss_rms_K"] = _rms(e[steady])

    if scen.disturbance is not None:
        post = t >= scen.disturbance
        m["dist_max_K"] = float(np.abs(e[post]).max())
        m["dist_rms_K"] = _rms(e[post])
    else:
        m["dist_max_K"] = m["dist_rms_K"] = float("nan")

    m["energy_Wh"] = float(np.sum(tr["P"]) * (t[1] - t[0]) / 3600.0)
    # Actuator activity in the steady window: total variation of u per minute
    # (PWM chatter; quantised readings make a twitchy controller jump every sample).
    us = tr["u"][steady]
    m["u_tv_per_min"] = float(np.abs(np.diff(us)).sum() / (STEADY_WINDOW / 60.0)) if us.size > 1 else float("nan")

    # Calibration gate: GATE_SAMPLES consecutive sensor samples within BAND and
    # within GATE_SPREAD of each other (the temperature has stopped moving), then
    # the gyro bias is locked. Yaw error afterwards comes from the die
    # temperature moving away from its value at lock time.
    ys, ts = tr["y"][tr["new"]], t[tr["new"]]
    m["ready_s"] = float("nan")
    for k in range(GATE_SAMPLES - 1, len(ys)):
        w = ys[k - GATE_SAMPLES + 1:k + 1]
        if np.abs(w - setpoint).max() <= BAND and w.max() - w.min() <= GATE_SPREAD:
            m["ready_s"] = float(ts[k])
            break
    if np.isnan(m["ready_s"]) or m["ready_s"] + YAW_WINDOW > scen.duration:
        m["yaw_drift_deg"] = float("nan")
    else:
        after = (t >= m["ready_s"]) & (t < m["ready_s"] + YAW_WINDOW)
        dT = tr["T"][after] - tr["T"][after][0]
        m["yaw_drift_deg"] = float(np.abs(np.cumsum(GYRO_TCO * dT) * (t[1] - t[0])).max())
    return m


def cost(tr, scen, setpoint=SETPOINT, w_overshoot=1.0, os_deadband=0.0):
    """Tuning cost: time-weighted absolute error (normalised to K) + overshoot penalty.
    Early warm-up error is weighted down; late and post-disturbance error dominates.
    The overshoot is the peak of the true die temperature over setpoint +
    os_deadband before the disturbance, steady state included. With 0 a steady
    offset of a few hundredths of a kelvin, below one sensor step, counts as
    overshoot; os_deadband = LSB / 2 penalises only what the sensor can show."""
    t, e = tr["t"], np.abs(tr["T"] - setpoint)
    itae = float(np.sum(t * e) * (t[1] - t[0]) / (0.5 * scen.duration ** 2))
    pre = t < (scen.disturbance if scen.disturbance is not None else scen.duration)
    return itae + w_overshoot * max(float((tr["T"][pre] - setpoint - os_deadband).max()), 0.0)
