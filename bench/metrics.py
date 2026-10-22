"""Closed-loop temperature metrics shared by analyze_runs.py, replay.py and the
log viewer. numpy only, so the packaged viewer carries no pandas."""
import numpy as np

BAND, GATE_N, STEADY_WINDOW = 0.5, 10, 300.0
GATE_SPREAD = 0.125   # K: the GATE_N readings must also sit within one LSB (temperature settled)


def ready_time(t, y, sp, band=BAND, n=GATE_N, spread=GATE_SPREAD):
    """Calibration gate (same rule as sim/sim.py): time of the n-th of n
    consecutive readings that are all within band of sp and within spread of
    each other. spread=None drops the settled check (the old in-band-only gate)."""
    t, y = np.asarray(t, float), np.asarray(y, float)
    for k in range(n - 1, len(y)):
        w = y[k - n + 1:k + 1]
        if np.abs(w - sp).max() <= band and (spread is None or w.max() - w.min() <= spread):
            return float(t[k])
    return np.nan


def temp_metrics(t, y, sp, t_dist, t_end):
    """Settling / steady / disturbance metrics of a temperature trace (t >= 0)."""
    end_pre = t_dist if t_dist is not None else t_end
    pre = t < end_pre
    e = y - sp
    m = {"overshoot_K": float(max(e[pre].max(), 0.0)) if pre.any() else np.nan}
    outside = np.flatnonzero(pre & (np.abs(e) > BAND))
    last = outside[-1] if outside.size else -1
    m["settle_s"] = float(t[last + 1]) if last + 1 < pre.sum() else np.nan
    st = pre & (t >= end_pre - STEADY_WINDOW)
    m["ss_mean_K"] = float(e[st].mean()) if st.any() else np.nan
    m["ss_rms_K"] = float(np.sqrt(np.mean(e[st] ** 2))) if st.any() else np.nan
    post = t >= end_pre
    has = t_dist is not None and post.any()
    m["dist_max_K"] = float(np.abs(e[post]).max()) if has else np.nan
    m["dist_rms_K"] = float(np.sqrt(np.mean(e[post] ** 2))) if has else np.nan
    return m
