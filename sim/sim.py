"""Closed-loop simulation and metrics."""
import numpy as np

from plant import Bmi088TempSensor, PlantParams, ThermalPlant, heater_power

SETPOINT = 40.0
DT = 0.32                 # s, plant sub-step: 4 per BMI088 update
BAND = 0.5                # K, settling band
GATE_SAMPLES = 5          # consecutive in-band sensor samples before gyro calibration
STEADY_WINDOW = 300.0     # s, steady-state window ending at the disturbance (or run end)
GYRO_TCO = 0.015          # deg/s per K, BMI088 zero-rate offset over temperature (typ.)
YAW_WINDOW = 600.0        # s after the bias lock; fixed so late locks don't look better


def simulate(ctrl, scen, params: PlantParams, ff: bool, setpoint=SETPOINT, dt=DT, phase=0.0):
    plant = ThermalPlant(params)
    sensor = Bmi088TempSensor(phase)
    ctrl.reset(setpoint)
    n = int(round(scen.duration / dt))
    x = np.full(3, scen.env(0.0)[0])  # cold boot: whole board at ambient
    out = {k: np.empty(n) for k in ("t", "T", "y", "new", "u", "duty", "P", "v", "ta")}
    u = 0.0
    for k in range(n):
        t = k * dt
        ta, v, air = scen.env(t)
        new, y = sensor.sample(t, x[1])
        if new or ctrl.every_call:
            u = ctrl.update(y, new)
        duty, p = heater_power(u, v, params, ff)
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

    # Firmware gate: GATE_SAMPLES consecutive sensor samples within BAND, then the
    # gyro bias is locked. Yaw error afterwards comes from the die temperature
    # moving away from its value at lock time.
    ys, ts = tr["y"][tr["new"]], t[tr["new"]]
    run = 0
    m["ready_s"] = float("nan")
    for yi, ti in zip(ys, ts):
        run = run + 1 if abs(yi - setpoint) <= BAND else 0
        if run >= GATE_SAMPLES:
            m["ready_s"] = float(ti)
            break
    if np.isnan(m["ready_s"]) or m["ready_s"] + YAW_WINDOW > scen.duration:
        m["yaw_drift_deg"] = float("nan")
    else:
        after = (t >= m["ready_s"]) & (t < m["ready_s"] + YAW_WINDOW)
        dT = tr["T"][after] - tr["T"][after][0]
        m["yaw_drift_deg"] = float(np.abs(np.cumsum(GYRO_TCO * dT) * (t[1] - t[0])).max())
    return m


def cost(tr, scen, setpoint=SETPOINT, w_overshoot=1.0):
    """Tuning cost: time-weighted absolute error (normalised to K) + overshoot penalty.
    Early warm-up error is weighted down; late and post-disturbance error dominates."""
    t, e = tr["t"], np.abs(tr["T"] - setpoint)
    itae = float(np.sum(t * e) * (t[1] - t[0]) / (0.5 * scen.duration ** 2))
    pre = t < (scen.disturbance if scen.disturbance is not None else scen.duration)
    return itae + w_overshoot * max(float((tr["T"][pre] - setpoint).max()), 0.0)
