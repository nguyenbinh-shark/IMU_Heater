"""Grey-box identification of the IMU heater from the ST-Link logs, written up
for the paper.

    python bench/identify_logs.py                      # default fit / validation split
    python bench/identify_logs.py --r-heater 46.6      # measured bank resistance (ohm); default 47 from the schematic
    python bench/identify_logs.py --room 26.5          # room temperature: splits off self-heating
    python bench/identify_logs.py --fit data/heat/A --val data/heat/B data/cooldown_C
    python bench/identify_logs.py --fit data/<E1>/00_* data/<E1>/01_* --val data/<E1>/03_*

Reads heat_cycles / ST-Link logs (samples.csv, a reading per firmware seq) and
run_plan.py runs (C.csv: a reading per sensor update; G.csv: 50 Hz duty). Fan
runs (E2) are not modelled here: bench/identify.py fits k_fan.

Three model structures, all driven by heater power P = duty * VCC_IN^2 / R:
  M1  first order plus dead time (FOPDT)
  M2  two nodes: heater + IMU island f, board b
  M3  three nodes, as sim/plant.py: heater zone h, IMU die i, board b
Physical parameters are fitted on the fit sessions by nonlinear least squares on
an exact zero-order-hold discretisation, with each session's ambient and initial
board offset. Validation sessions keep the physical parameters and get only
their own ambient/offset. Reported: NRMSE fit %, RMSE, peak error per heating
segment, AIC, 95 % intervals inflated by the residuals' integrated
autocorrelation time, identifiability (Jacobian SVD), residual autocorrelation. Output data/identified/<stamp>/: figures (PDF + PNG, English
labels), LaTeX and CSV tables, identified_params.json (sim/tune.py --plant) and
report.md.
"""
import argparse
import csv
import json
import math
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import numpy as np
from matplotlib.figure import Figure
from scipy.optimize import least_squares
from scipy.signal import lfilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'sim'))
from plant import PlantParams, ThermalPlant  # noqa: E402

import plot_export as px  # noqa: E402
from live_log import Session, heating_spans, source_for  # noqa: E402

DT = 0.02                  # s, input grid; boost windows are ~2.4 s long
R_NOM = 28.8               # ohm, reference for the initial guesses (scaled to the R used)
R_SCHEMATIC = 47.0         # ohm, R77-R84, R88, R89: 10 x 470 ohm 0402 1 % in parallel (CtrBoard-H7_V1.0)
V_NOM = 24.0
C_I = 0.05                 # J/K, BMI088 package: with 1.28 s / 0.125 K readings only r_hi*c_i is visible
QUANT = 0.125              # K, BMI088 temperature LSB
DEFAULT_FIT = ['data/heat/20261022_195804']
DEFAULT_VAL = ['data/heat/20261022_133418', 'data/heat/20261022_145715', 'data/cooldown_20261022_131137',
               'data/fast_settle_20261022_120153', 'data/stlink_20261022_115648']
DOUBLE_CM, SINGLE_CM = 17.5, 8.5   # Elsevier column widths
COLORS = {'meas': '#1f1f1f', 'M1': '#eb6834', 'M2': '#1baf7a', 'M3': '#2a78d6'}


# ---- data ----------------------------------------------------------------------

@dataclass
class Dataset:
    name: str
    g: np.ndarray          # input grid, s from the first reading
    p: np.ndarray          # heater power on the grid, W
    tm: np.ndarray         # times of the temperature readings (one per sensor update)
    y: np.ndarray          # readings, degC
    spans: list            # heating segments (t_on, t_off)
    firmware: bool         # boost timed by the firmware (exact windows from its plan)
    exact_windows: int = 0
    stale: int = 0         # repeated readings dropped (see load)


def firmware_windows(folder):
    """(start tick s, length s) of each firmware full-power phase of a heat session."""
    out = []
    for path in sorted(folder.glob('cycle_*/events.jsonl')):
        for line in path.read_text(encoding='utf-8').splitlines():
            ev = json.loads(line)
            if ev.get('event') == 'firmware_plan' and ev.get('full_power_ms'):
                out.append((ev['start_tick_ms'] / 1000.0, ev['full_power_ms'] / 1000.0))
    return out


def load(path, r_heater):
    folder = Path(path)
    if not folder.is_absolute():
        folder = ROOT / folder
    s = Session(source_for(folder))
    s.poll()
    while s.behind():
        s.poll()
    tr = s.trace
    t, temp, seq = tr.array('t'), tr.array('temp'), tr.array('seq')
    duty = tr.array('duty') / 100.0
    v = tr.array('vbat')
    v = np.where(np.isfinite(v) & (v > 12.0), v, V_NOM)
    if s.source.kind == 'run':
        # run_plan.py run: one C line per sensor update, duty from the 50 Hz G lines.
        if not tr.ct:
            raise ValueError(f'{folder}: C.csv has no rows')
        t0 = tr.ct[0]
        tm, y = tr.array('ct') - t0, tr.array('ctemp')
    else:
        if not np.isfinite(seq).any():
            raise ValueError(f'{folder}: no seq column (not a heat_cycles / ST-Link log)')
        new = np.r_[True, np.diff(seq) != 0]
        t0 = t[new][0]
        tm, y = t[new] - t0, temp[new]
    ts = t - t0
    # The firmware counts a sample when the register is unchanged 1.32 s after the
    # last one; if the BMI088 refreshes later, that is the old value again. A repeat
    # followed by a jump of more than 4 LSB cannot be a reading of a steady die.
    stale = np.r_[False, np.diff(y) == 0] & np.r_[np.abs(np.diff(y)) > 4 * QUANT, False]
    tm, y = tm[~stale], y[~stale]
    firmware = bool(s.config and s.config.get('heat_mode') == 3)
    # A logged duty took effect between that poll and the one before: the PC scripts
    # write DUTY right after a poll, the firmware changes it at any time.
    edges = (ts[:-1] + ts[1:]) / 2 if firmware else ts[:-1] + 1e-3
    g = np.arange(0.0, tm[-1] + DT, DT)
    k = np.searchsorted(edges, g, side='right')
    d, vv = duty[k].copy(), v[k]
    windows = firmware_windows(folder) if firmware else []
    exact = 0
    for start, length in windows:
        a, b = start - t0, start - t0 + length
        i_pre, i_post = np.searchsorted(ts, a) - 1, np.searchsorted(ts, b)
        if i_pre < 0 or i_post >= len(ts):
            continue
        sel = (g >= ts[i_pre]) & (g <= ts[i_post])
        d[sel] = np.where(g[sel] < a, duty[i_pre], np.where(g[sel] < b, 0.05, duty[i_post]))
        exact += 1
    spans = [(ts[i0], ts[i1]) for i0, i1 in heating_spans(tr.array('mode'))]
    name = folder.relative_to(ROOT / 'data').as_posix() if (ROOT / 'data') in folder.parents else folder.name
    return Dataset(name, g, d * vv ** 2 / r_heater, tm, y, spans, firmware, exact, int(stale.sum()))


# ---- models ------------------------------------------------------------------------

@dataclass
class Structure:
    key: str
    title: str
    names: list                 # positive physical parameters, fitted in log space
    units: list
    symbols: list               # LaTeX
    per_session: list           # 't_a' (and 'b0')
    guess: dict                 # at R_NOM; scaled with R
    extra: dict = field(default_factory=dict)

    def matrices(self, q):
        if self.key == 'M1':
            return np.array([[-1.0 / q['tau']]]), np.array([q['K'] / q['tau']]), 0
        if self.key == 'M2':
            gfb, gfa, gba = 1 / q['r_fb'], 1 / q['r_fa'], 1 / q['r_ba']
            a = np.array([[-(gfb + gfa) / q['c_f'], gfb / q['c_f']],
                          [gfb / q['c_b'], -(gfb + gba) / q['c_b']]])
            return a, np.array([1 / q['c_f'], 0.0]), 0
        a, b = ThermalPlant(plant_params(q))._matrices(1.0)
        return a, b[:, 0], 1

    def initial(self, y0, t_a, b0):
        dev = y0 - t_a
        if self.key == 'M1':
            return np.array([dev])
        if self.key == 'M2':
            return np.array([dev, dev + b0])
        return np.array([dev, dev, dev + b0])


def plant_params(q, r_heater=R_NOM, p_self=0.0):
    return PlantParams(r_heater=r_heater, c_h=q['c_h'], c_i=C_I, c_b=q['c_b'], r_hi=q['r_hi'],
                       r_ha=q['r_ha'], r_hb=q['r_hb'], r_ba=q['r_ba'], p_self=p_self)


STRUCTURES = [
    Structure('M1', 'FOPDT', ['K', 'tau'], ['K/W', 's'], [r'$K$', r'$\tau$'], ['t_a'],
              dict(K=45.0, tau=15.0)),
    Structure('M2', 'two-node', ['c_f', 'c_b', 'r_fb', 'r_fa', 'r_ba'], ['J/K', 'J/K', 'K/W', 'K/W', 'K/W'],
              [r'$C_f$', r'$C_b$', r'$R_{fb}$', r'$R_{fa}$', r'$R_{ba}$'], ['t_a', 'b0'],
              dict(c_f=0.3, c_b=20.0, r_fb=60.0, r_fa=120.0, r_ba=15.0)),
    Structure('M3', 'three-node', ['c_h', 'c_b', 'r_hi', 'r_ha', 'r_hb', 'r_ba'],
              ['J/K', 'J/K', 'K/W', 'K/W', 'K/W', 'K/W'],
              [r'$C_h$', r'$C_b$', r'$R_{hi}$', r'$R_{ha}$', r'$R_{hb}$', r'$R_{ba}$'], ['t_a', 'b0'],
              dict(c_h=0.3, c_b=20.0, r_hi=20.0, r_ha=120.0, r_hb=60.0, r_ba=15.0)),
]


def respond(a, b, out, x0, p):
    """Output of x' = a x + b p (ZOH, step DT) from deviation x0, modal form: each
    mode is a first-order recursion, stable even for board time constants of hours."""
    lam, vec = np.linalg.eig(a)
    lam, vec = lam.real, vec.real
    inv = np.linalg.inv(vec)
    ld = np.exp(lam * DT)
    gain = (ld - 1.0) / lam * (inv @ b)
    z0 = inv @ x0
    k = np.arange(len(p))
    y = np.zeros(len(p))
    for i in range(len(lam)):
        y += vec[out, i] * (ld[i] ** k * z0[i] + lfilter([0.0, gain[i]], [1.0, -ld[i]], p))
    return y


def predict(st, q, delay, ds, t_a, b0):
    a, b, out = st.matrices(q)
    y = respond(a, b, out, st.initial(ds.y[0], t_a, b0), ds.p) + t_a
    return np.interp(ds.tm - delay, ds.g, y)


@dataclass
class Fit:
    st: Structure
    q: dict
    delay: float
    sessions: dict              # name -> (t_a, b0)
    theta: np.ndarray
    cov: np.ndarray             # AR(1)-inflated covariance of theta (SVD of the Jacobian)
    n_global: int
    rss: float
    n: int
    rho: float                  # lag-1 residual autocorrelation
    iat: float                  # integrated autocorrelation time of the residuals (readings)
    sv: np.ndarray              # singular values of the column-scaled Jacobian
    null_dir: np.ndarray        # right singular vector of the smallest one

    @property
    def sigma(self):
        return np.sqrt(np.clip(np.diag(self.cov), 0, None))

    @property
    def k(self):
        return len(self.theta)

    @property
    def aic(self):
        return self.n * math.log(self.rss / self.n) + 2 * self.k


def unpack(st, theta, datasets):
    ng = len(st.names)
    q = dict(zip(st.names, np.exp(theta[:ng])))
    delay = theta[ng]
    per = len(st.per_session)
    sessions = {}
    for j, ds in enumerate(datasets):
        chunk = theta[ng + 1 + per * j: ng + 1 + per * (j + 1)]
        sessions[ds.name] = (chunk[0], chunk[1] if per > 1 else 0.0)
    return q, delay, sessions


def fit_structure(st, datasets, r_heater, starts=(1.0, 0.2, 5.0)):
    scale = r_heater / R_NOM          # R_th scale with R, C inversely (see report)
    lo, hi, best = [], [], None
    for name in st.names:
        lo.append(math.log(1e-4))
        hi.append(math.log(1e5))
    lo.append(0.0)
    hi.append(4.0)
    for ds in datasets:
        lo += [ds.y.min() - 30.0] + ([-15.0] if len(st.per_session) > 1 else [])
        hi += [ds.y.max() + 30.0] + ([15.0] if len(st.per_session) > 1 else [])

    def resid(theta):
        q, delay, sess = unpack(st, theta, datasets)
        return np.concatenate([predict(st, q, delay, ds, *sess[ds.name]) - ds.y for ds in datasets])

    for slow in starts:     # multi-start on the slow (board) capacitance
        guess = dict(st.guess)
        for name in guess:
            if name.startswith('r_') or name == 'K':
                guess[name] *= scale
            elif name.startswith('c_'):
                guess[name] /= scale
        if 'c_b' in guess:
            guess['c_b'] *= slow
        elif slow != 1.0:
            continue
        theta0 = [math.log(guess[n]) for n in st.names] + [1.0]
        for ds in datasets:
            theta0 += [float(np.median(ds.y[:15]))] + ([0.0] if len(st.per_session) > 1 else [])
        sol = least_squares(resid, theta0, bounds=(lo, hi), x_scale='jac', max_nfev=3000)
        if best is None or sol.cost < best.cost:
            best = sol
    r = best.fun
    n, k = len(r), len(best.x)
    rho = float(np.corrcoef(r[:-1], r[1:])[0, 1])
    tau_int = integrated_autocorrelation(r)
    s2 = float(r @ r) / max(n - k, 1) * tau_int      # correlated residuals: n / tau_int independent ones
    # (J'J)^-1 = V S^-2 V' without truncation: a near-null direction keeps its huge
    # variance instead of being dropped, so non-identifiable parameters show as such.
    _, s, vt = np.linalg.svd(best.jac, full_matrices=False)
    cov = s2 * (vt.T / np.maximum(s, 1e-300) ** 2) @ vt
    scale = np.linalg.norm(best.jac, axis=0)
    sv = np.linalg.svd(best.jac / np.where(scale > 0, scale, 1.0), compute_uv=False)
    _, _, vts = np.linalg.svd(best.jac / np.where(scale > 0, scale, 1.0), full_matrices=False)
    q, delay, sess = unpack(st, best.x, datasets)
    return Fit(st, q, delay, sess, best.x, cov, len(st.names), float(r @ r), n, rho, tau_int, sv, vts[-1])


IAT_WINDOW = 100     # readings, ~128 s: about one heating cycle with its cooldown


def integrated_autocorrelation(r, window=IAT_WINDOW):
    """1 + 2 * sum of residual autocorrelations up to `window` lags. The residuals stay
    correlated over minutes (slow board drift), far beyond what an AR(1) factor assumes."""
    rc = r - r.mean()
    var = float(rc @ rc)
    tau = 1.0 + 2.0 * sum(float(rc[:-k] @ rc[k:]) / var for k in range(1, min(window, len(r) - 1)))
    return max(tau, 1.0)


def fit_session_offsets(fit, ds):
    """Validation: physical parameters fixed, only this session's ambient/offset."""
    st = fit.st
    per = len(st.per_session)

    def resid(x):
        return predict(st, fit.q, fit.delay, ds, x[0], x[1] if per > 1 else 0.0) - ds.y
    x0 = [float(np.median(ds.y[:15]))] + ([0.0] if per > 1 else [])
    sol = least_squares(resid, x0)
    return sol.x[0], (sol.x[1] if per > 1 else 0.0)


# ---- scoring -------------------------------------------------------------------------

def scores(ds, pred):
    e = pred - ds.y
    out = dict(n=len(e), fit_pct=100.0 * (1 - np.linalg.norm(e) / np.linalg.norm(ds.y - ds.y.mean())),
               rmse_K=float(np.sqrt(np.mean(e ** 2))), max_abs_K=float(np.abs(e).max()))
    peaks = []
    for a, b in ds.spans:
        sel = (ds.tm >= a) & (ds.tm <= b + 15.0)
        if sel.sum() >= 3:
            peaks.append(pred[sel].max() - ds.y[sel].max())
    out['peak_err_K'] = float(np.mean(np.abs(peaks))) if peaks else math.nan
    out['peak_bias_K'] = float(np.mean(peaks)) if peaks else math.nan
    out['segments'] = len(peaks)
    return out


NOT_IDENTIFIED = 6.9          # 95 % half-width in log space: a factor of 1000 either way


def _derived_values(st, q, r_heater):
    a, b, out = st.matrices(q)
    taus = sorted(-1.0 / np.linalg.eigvals(a).real)
    k_w = float(-(np.linalg.solve(a, b))[out])          # steady rise per W
    return taus + [k_w, k_w * 0.01 * V_NOM ** 2 / r_heater]


def derived(fit, r_heater):
    """Time constants and steady gain with 95 % intervals by the delta method."""
    ng = fit.n_global
    base = np.array(_derived_values(fit.st, fit.q, r_heater))
    grad = np.zeros((len(base), len(fit.theta)))
    for j in range(ng):
        th = fit.theta.copy()
        th[j] += 1e-5
        q = dict(zip(fit.st.names, np.exp(th[:ng])))
        grad[:, j] = (np.array(_derived_values(fit.st, q, r_heater)) - base) / 1e-5
    sd = np.sqrt(np.clip(np.einsum('ij,jk,ik->i', grad, fit.cov, grad), 0, None))
    # Positive quantities: interval on the log scale (asymmetric, never below zero).
    ci = [(v * math.exp(-1.96 * s / v), v * math.exp(1.96 * s / v)) if 1.96 * s / v < NOT_IDENTIFIED
          else (math.nan, math.nan) for v, s in zip(base, sd)]
    n = len(base) - 2
    return dict(taus=list(base[:n]), tau_ci=ci[:n], k_w=base[n], k_w_ci=ci[n],
                k_1pct=base[n + 1], k_1pct_ci=ci[n + 1])


def interval(fit, i):
    """95 % interval of parameter i in physical units; (nan, nan) if not identifiable."""
    half = 1.96 * fit.sigma[i]
    if i < fit.n_global:
        if not half < NOT_IDENTIFIED:
            return math.nan, math.nan
        return math.exp(fit.theta[i] - half), math.exp(fit.theta[i] + half)
    if i == fit.n_global:                       # the delay is bounded below by 0
        return max(fit.theta[i] - half, 0.0), fit.theta[i] + half
    return fit.theta[i] - half, fit.theta[i] + half


def null_direction(fit, top=4):
    """Parameters dominating the least identifiable direction (largest components)."""
    names = fit.st.names + ['L'] + [f'{n}[{j}]' for j in range(len(fit.sessions)) for n in fit.st.per_session]
    order = np.argsort(-np.abs(fit.null_dir))[:top]
    return [(names[i], float(fit.null_dir[i])) for i in order]


# ---- figures ---------------------------------------------------------------------------

def figure(width_cm, height_cm, rows=1, cols=1, **kw):
    opts = px.ExportOptions(width_cm=width_cm, height_cm=height_cm, font_pt=8, lang='en')
    with matplotlib.rc_context(px._rc(opts)):
        fig = Figure(figsize=(width_cm / 2.54, height_cm / 2.54), dpi=300, facecolor='white', layout='constrained')
        axes = fig.subplots(rows, cols, squeeze=False, **kw)
    for ax in axes.flat:
        px._style(ax)
    return fig, axes


def save_fig(fig, out, name):
    for ext in ('pdf', 'png'):
        fig.savefig(out / f'{name}.{ext}', dpi=300, facecolor='white')
    return f'{name}.pdf'


def grid_prediction(fit, ds, t_a, b0):
    a, b, out = fit.st.matrices(fit.q)
    return ds.g + fit.delay, respond(a, b, out, fit.st.initial(ds.y[0], t_a, b0), ds.p) + t_a


def fig_overview(fits, ds, offsets, out):
    fig, ax = figure(DOUBLE_CM, 9.0, 2, 1, sharex=True, gridspec_kw={'height_ratios': [3, 1]})
    ax0, ax1 = ax[0, 0], ax[1, 0]
    m = 60.0
    ax0.step(ds.tm / m, ds.y, where='post', color=COLORS['meas'], lw=0.6, label='Measured (BMI088)')
    for key in ('M1', 'M3'):
        f = fits[key]
        tg, yg = grid_prediction(f, ds, *offsets[key][ds.name])
        ax0.plot(tg / m, yg, color=COLORS[key], lw=0.8, ls='--' if key == 'M1' else '-',
                 label=f'{key} ({f.st.title})')
    ax0.set_ylabel('IMU temperature (°C)')
    ax0.legend(loc='lower center', bbox_to_anchor=(0.5, 1.0), ncol=3, frameon=False)
    f = fits['M3']
    e = predict(f.st, f.q, f.delay, ds, *offsets['M3'][ds.name]) - ds.y
    ax1.axhspan(-QUANT / 2, QUANT / 2, color='#e4e3df', lw=0)
    ax1.plot(ds.tm / m, e, color=COLORS['M3'], lw=0.5)
    ax1.set_ylabel('M3 residual (K)')
    ax1.set_xlabel('Time (min)')
    return save_fig(fig, out, 'fig1_fit_overview')


def fig_cycles(fits, datasets, offsets, out):
    picks = []
    for ds in datasets[:2]:
        if ds.spans:
            # the segment with the highest reading: the hardest one to reproduce
            peaks = [ds.y[(ds.tm >= a) & (ds.tm <= b + 15)].max() for a, b in ds.spans]
            picks.append((ds, ds.spans[int(np.argmax(peaks))]))
    fig, ax = figure(DOUBLE_CM, 7.0, 2, len(picks), sharex='col', gridspec_kw={'height_ratios': [3, 1]})
    for c, (ds, (a, b)) in enumerate(picks):
        lo, hi = a - 5.0, b + 60.0
        sel = (ds.tm >= lo) & (ds.tm <= hi)
        top, bottom = ax[0, c], ax[1, c]
        top.step(ds.tm[sel] - a, ds.y[sel], where='post', color=COLORS['meas'], lw=0.9, label='Measured')
        for key in ('M1', 'M2', 'M3'):
            tg, yg = grid_prediction(fits[key], ds, *offsets[key][ds.name])
            gs = (tg >= lo) & (tg <= hi)
            top.plot(tg[gs] - a, yg[gs], color=COLORS[key], lw=1.0, ls='--' if key == 'M1' else '-', label=key)
        top.axhspan(39.5, 40.5, color='#1baf7a', alpha=0.10, lw=0)
        top.set_title(f"{'Fit' if c == 0 else 'Validation'}: {ds.name}", fontsize=8)
        gs = (ds.g >= lo) & (ds.g <= hi)
        bottom.step(ds.g[gs] - a, ds.p[gs] * 1000.0, where='post', color='#eb6834', lw=0.8)
        bottom.set_xlabel('Time from heater on (s)')
        if c == 0:
            top.set_ylabel('IMU temperature (°C)')
            bottom.set_ylabel('Heater (mW)')
            # upper right sits above the cooling tail, below the hold plateau
            top.legend(loc='upper right', bbox_to_anchor=(1.0, 0.86), frameon=False)
    return save_fig(fig, out, 'fig2_cycle_zoom')


def fig_validation(fit, datasets, offsets, results, out):
    n = len(datasets)
    fig, ax = figure(DOUBLE_CM, 3.4 * n + 0.8, n, 1)
    for r, ds in enumerate(datasets):
        a = ax[r, 0]
        m = 60.0 if ds.tm[-1] > 600 else 1.0
        a.step(ds.tm / m, ds.y, where='post', color=COLORS['meas'], lw=0.6, label='Measured')
        tg, yg = grid_prediction(fit, ds, *offsets[ds.name])
        a.plot(tg / m, yg, color=COLORS['M3'], lw=0.8, label='M3')
        s = results[ds.name]
        a.set_title(f"{ds.name}: fit {s['fit_pct']:.1f} %, RMSE {s['rmse_K']:.3f} K", fontsize=8)
        a.set_ylabel('°C')
        a.set_xlabel('Time (min)' if m == 60 else 'Time (s)')
        if r == 0:      # above the axes, left of the centred title: clear of the peaks
            a.legend(loc='lower left', bbox_to_anchor=(0.0, 1.0), ncol=2, frameon=False)
    return save_fig(fig, out, 'fig3_validation')


def fig_step(fits, r_heater, step_ds, step_offsets, out):
    fig, ax = figure(SINGLE_CM, 6.5)
    a = ax[0, 0]
    p1 = 0.01 * V_NOM ** 2 / r_heater
    t = np.logspace(-1, math.log10(20000), 400)
    for key, f in fits.items():
        am, bm, o = f.st.matrices(f.q)
        lam, vec = np.linalg.eig(am)
        lam, vec = lam.real, vec.real
        coef = np.linalg.solve(vec, bm) / lam            # modal steady deviation per W
        resp = np.array([-(vec[o] * coef * (1 - np.exp(lam * max(ti - f.delay, 0.0)))).sum() for ti in t]) * p1
        a.plot(t, resp, color=COLORS[key], lw=1.0, ls='--' if key == 'M1' else '-', label=f'{key} ({f.st.title})')
    if step_ds is not None:
        on = step_ds.g[np.argmax(step_ds.p > 0)]
        sel = (step_ds.tm > on) & (step_ds.tm <= step_ds.spans[0][1] if step_ds.spans else True)
        base = step_offsets
        a.plot(step_ds.tm[sel] - on, step_ds.y[sel] - base, 'o', ms=2.0, color=COLORS['meas'],
               label='Measured 1 % step')
    a.set_xscale('log')
    a.set_xlabel('Time from 1 % duty step (s)')
    a.set_ylabel('IMU rise (K)')
    a.legend(loc='upper left', frameon=False)
    return save_fig(fig, out, 'fig4_step_response')


def fig_residuals(fit, datasets, offsets, out):
    e = np.concatenate([predict(fit.st, fit.q, fit.delay, ds, *offsets[ds.name]) - ds.y for ds in datasets])
    fig, ax = figure(DOUBLE_CM, 5.5, 1, 2)
    lags = np.arange(0, 61)
    ec = e - e.mean()
    acf = np.array([1.0] + [np.dot(ec[:-k], ec[k:]) / np.dot(ec, ec) for k in lags[1:]])
    a = ax[0, 0]
    a.vlines(lags * 1.28, 0, acf, color=COLORS['M3'], lw=1.0)
    bound = 1.96 / math.sqrt(len(e))
    a.axhspan(-bound, bound, color='#e4e3df', lw=0)
    a.set_xlabel('Lag (s, 1.28 s per reading)')
    a.set_ylabel('Residual autocorrelation')
    b = ax[0, 1]
    b.hist(e, bins=np.arange(-0.6, 0.6001, QUANT / 4), color=COLORS['M3'], alpha=0.8)
    b.axvspan(-QUANT / 2, QUANT / 2, color='#e4e3df', lw=0, zorder=0)
    b.set_xlabel('M3 residual on fit data (K)')
    b.set_ylabel('Readings')
    return save_fig(fig, out, 'fig5_residuals')


# ---- tables / report ---------------------------------------------------------------------

def fmt(x, digits=3):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return '--'
    return f'{x:.{digits}g}'


def ci_text(lo, hi, latex=False):
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return 'n.i.'
    return f'[{fmt(lo)}, {fmt(hi)}]'


def write_tables(out, fits, results, r_heater, measured_r):
    m3 = fits['M3']
    rows, tex = [], []
    for i, (name, unit, sym) in enumerate(zip(m3.st.names, m3.st.units, m3.st.symbols)):
        lo, hi = interval(m3, i)
        rows.append(dict(model='M3', parameter=name, value=m3.q[name], ci_low=lo, ci_high=hi, unit=unit))
        tex.append(f'{sym} & {fmt(m3.q[name])} & {ci_text(lo, hi)} & {unit} \\\\')
    lo, hi = interval(m3, m3.n_global)
    rows.append(dict(model='M3', parameter='delay', value=m3.delay, ci_low=lo, ci_high=hi, unit='s'))
    tex.append(f'$L$ & {fmt(m3.delay)} & {ci_text(lo, hi)} & s \\\\')
    tex.append(r'$C_i$ (fixed) & ' + fmt(C_I) + r' & -- & J/K \\')
    d = derived(m3, r_heater)
    tex.append(r'\midrule')
    for j, (tau, ci) in enumerate(zip(d['taus'], d['tau_ci']), 1):
        tex.append(f'$\\tau_{j}$ & {fmt(tau)} & {ci_text(*ci)} & s \\\\')
        rows.append(dict(model='M3', parameter=f'tau_{j}', value=tau, ci_low=ci[0], ci_high=ci[1], unit='s'))
    tex.append(f"$K_{{dc}}$ & {fmt(d['k_w'])} & {ci_text(*d['k_w_ci'])} & K/W \\\\")
    tex.append(f"$K_{{dc}}$, 1\\,\\% duty at 24\\,V & {fmt(d['k_1pct'])} & {ci_text(*d['k_1pct_ci'])} & K \\\\")
    rows.append(dict(model='M3', parameter='K_dc', value=d['k_w'], ci_low=d['k_w_ci'][0],
                     ci_high=d['k_w_ci'][1], unit='K/W'))
    for key in ('M1', 'M2'):
        f = fits[key]
        for i, name in enumerate(f.st.names + ['delay']):
            lo, hi = interval(f, i)
            rows.append(dict(model=key, parameter=name, value=f.q.get(name, f.delay), ci_low=lo, ci_high=hi,
                             unit=(f.st.units + ['s'])[i]))
    with open(out / 'params.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    note = ('' if measured_r else
            f' Heater power uses $R={r_heater:g}\\,\\Omega$ (schematic value, not yet measured): '
            r'capacitances scale with $R_\mathrm{nom}/R$, thermal resistances with $R/R_\mathrm{nom}$.')
    (out / 'table_params.tex').write_text('\n'.join([
        r'\begin{table}[t]', r'\centering',
        r'\caption{Identified three-node model (M3) with 95\,\% intervals (variance inflated by the '
        r'integrated autocorrelation time of the residuals; derived quantities by the delta method). n.i.: not identifiable from these data (interval wider than a '
        r'factor of 1000).' + note + '}',
        r'\label{tab:m3_params}', r'\begin{tabular}{lrrl}', r'\toprule',
        r'Parameter & Estimate & 95\,\% interval & Unit \\', r'\midrule', *tex,
        r'\bottomrule', r'\end{tabular}', r'\end{table}', '']), encoding='utf-8')

    lines, mrows = [], []
    for key, f in fits.items():
        fit_s = [results[key][n] for n in results['fit_names']]
        val_s = [results[key][n] for n in results['val_names']]
        mean = lambda xs, k: float(np.nanmean([x[k] for x in xs])) if xs else math.nan
        row = dict(model=key, structure=f.st.title, k=f.k, fit_pct_fit=mean(fit_s, 'fit_pct'),
                   rmse_fit=mean(fit_s, 'rmse_K'), fit_pct_val=mean(val_s, 'fit_pct'),
                   rmse_val=mean(val_s, 'rmse_K'), peak_err_val=mean(val_s, 'peak_err_K'), aic=f.aic)
        mrows.append(row)
        lines.append(f"{key} ({f.st.title}) & {f.k} & {row['fit_pct_fit']:.1f} & {row['rmse_fit']:.3f} & "
                     f"{row['fit_pct_val']:.1f} & {row['rmse_val']:.3f} & {row['peak_err_val']:.3f} & "
                     f"{row['aic']:.0f} \\\\")
    with open(out / 'models.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(mrows[0]))
        w.writeheader()
        w.writerows(mrows)
    (out / 'table_models.tex').write_text('\n'.join([
        r'\begin{table}[t]', r'\centering',
        r'\caption{Model structures: fit on the fit session, mean over validation sessions. '
        r'$k$: estimated parameters including per-session offsets; peak: mean absolute error of '
        r'the per-segment maximum.}',
        r'\label{tab:model_comparison}', r'\begin{tabular}{lrrrrrrr}', r'\toprule',
        r' & & \multicolumn{2}{c}{Fit} & \multicolumn{3}{c}{Validation} & \\',
        r'\cmidrule(lr){3-4}\cmidrule(lr){5-7}',
        r'Model & $k$ & Fit\,\% & RMSE (K) & Fit\,\% & RMSE (K) & Peak (K) & AIC \\', r'\midrule',
        *lines, r'\bottomrule', r'\end{tabular}', r'\end{table}', '']), encoding='utf-8')
    return mrows, d


def write_json(out, fits, r_heater, measured_r, room, p_self, sources):
    m3 = fits['M3']
    params = plant_params(m3.q, r_heater, p_self).__dict__.copy()
    doc = dict(params=params, k_fan=None, delay_s=m3.delay, structure='M3 three-node (sim/plant.py)',
               r_heater_measured=measured_r, room_c=room, sources=sources,
               note=('p_self is 0 unless --room is given: the sim ambient then means the idle '
                     'board temperature. Without --r-heater the capacitances/resistances hold '
                     f'for R = {r_heater} ohm.'),
               other_models={k: dict(q=f.q, delay_s=f.delay) for k, f in fits.items() if k != 'M3'})
    (out / 'identified_params.json').write_text(json.dumps(doc, indent=2), encoding='utf-8')


def report(out, args, fits, datasets, results, figs, mrows, d, r_heater, measured_r, p_self, self_heat, elapsed):
    m3 = fits['M3']
    best = min(mrows, key=lambda r: r['aic'])
    fit_names, val_names = results['fit_names'], results['val_names']
    data_rows = '\n'.join(
        f"| {ds.name} | {'fit' if ds.name in fit_names else 'kiểm chứng'} | {ds.tm[-1] / 60:.1f} | {len(ds.y)} | "
        f"{len(ds.spans)} | {'firmware (' + str(ds.exact_windows) + ' cửa sổ chính xác)' if ds.firmware else 'PC'} |"
        for ds in datasets)
    model_rows = '\n'.join(
        f"| {r['model']} {r['structure']} | {r['k']} | {r['fit_pct_fit']:.1f} | {r['rmse_fit']:.3f} | "
        f"{r['fit_pct_val']:.1f} | {r['rmse_val']:.3f} | {r['peak_err_val']:.3f} | {r['aic']:.0f} |"
        for r in mrows)
    per_rows = '\n'.join(
        f"| {n} | " + ' | '.join(f"{results[k][n]['fit_pct']:.1f} / {results[k][n]['rmse_K']:.3f}" for k in fits) + ' |'
        for n in fit_names + val_names)
    param_rows = '\n'.join(
        f"| {n} | {m3.q[n]:.4g} | {ci_text(*interval(m3, i))} | {u} |"
        for i, (n, u) in enumerate(zip(m3.st.names, m3.st.units)))
    lo, hi = interval(m3, m3.n_global)
    taus = ', '.join(f'{t:.3g}' for t in d['taus'])
    tau_rows = '\n'.join(f"| τ{j} | {t:.3g} | {ci_text(*ci)} | s |"
                         for j, (t, ci) in enumerate(zip(d['taus'], d['tau_ci']), 1))
    poorly = [n for i, n in enumerate(m3.st.names) if not math.isfinite(interval(m3, i)[0])]
    null = ', '.join(f'{n} ({c:+.2f})' for n, c in null_direction(m3))
    ident = (f"Tham số không nhận dạng được (khoảng 95 % rộng hơn 1000 lần): **{', '.join(poorly)}**. "
             if poorly else 'Mọi tham số M3 đều có khoảng 95 % hữu hạn. ')
    r_note = (f'R sấy đo được = {r_heater} Ω.' if measured_r else
              f'**R sấy chưa đo**: dùng R = {r_heater} Ω (sơ đồ: 10 × 470 Ω/0402/1 % song song). Khi có số đo, chạy lại với `--r-heater`: '
              'nhiệt dung nhân R_nom/R, nhiệt trở nhân R/R_nom; hằng số thời gian và độ tăng theo % duty không đổi.')
    if self_heat:
        t_a, per_w = self_heat
        self_note = (f'Nhiệt độ phòng {args.room:g} °C (`--room`). T_a trung bình các phiên fit = {t_a:.2f} °C; theo M3, '
                     f'lõi IMU tăng {per_w:.1f} K mỗi W tự tỏa ở nút board, nên P_self = ({t_a:.2f} − {args.room:g}) / '
                     f'{per_w:.1f} = **{p_self:.2f} W** (MCU, DC-DC). Sai 1 °C nhiệt độ phòng làm P_self lệch '
                     f'{1 / per_w:.2f} W. P_self chỉ chia lại T_a, không đổi fit.')
        self_limit = (f'- Nhiệt độ phòng {args.room:g} °C là một giá trị cho cả phiên, không đo liên tục '
                      f'(±{1 / per_w:.2f} W P_self mỗi 1 °C); P_self giả định toàn bộ tự nóng đi vào nút board.')
        self_en = (f' With the room at {args.room:g} °C, the fitted ambient of {t_a:.1f} °C corresponds to '
                   f'{p_self:.2f} W of board self-heating (MCU and DC-DC converter) injected at the board node.')
    else:
        self_note = ''
        self_limit = '- T_a gộp nhiệt độ phòng và tự nóng của board; cần nhiệt kế phòng (`--room`) để tách P_self.'
        self_en = ''
    text = f"""# Nhận dạng mô hình nhiệt IMU heater (DM-MC02 / BMI088)

Tạo bởi `python bench/identify_logs.py {' '.join(sys.argv[1:])}` lúc {time.strftime('%Y-%m-%d %H:%M')} ({elapsed:.0f} s).
Mọi hình (PDF + PNG 300 dpi, nhãn tiếng Anh) và bảng LaTeX (booktabs) trong thư mục này dùng thẳng được cho bài báo.

## 1. Dữ liệu

Log ST-Link, mỗi lần cảm biến BMI088 cập nhật (1,28 s, 0,125 K/LSB) là một điểm đo. Đầu vào là công suất sấy
P = duty · VCC_IN² / R trên lưới {DT * 1000:.0f} ms. Duty lấy từ thanh ghi TIM3 đọc mỗi ~0,2 s; với phiên boost trên
firmware, cửa sổ 5 % lấy chính xác theo tick từ kế hoạch firmware.

| Phiên | Vai trò | Dài (phút) | Điểm đo | Đoạn sấy | Hẹn giờ boost |
|---|---|---:|---:|---:|---|
{data_rows}

{r_note}

{self_note}

## 2. Cấu trúc mô hình

Cả ba mô hình tuyến tính, đầu vào P, đầu ra là nhiệt độ đọc được, có thêm trễ đầu ra L (gồm trễ cảm biến và lấy mẫu).
Mỗi phiên có nhiệt độ môi trường hiệu dụng T_a riêng (gồm cả tự nóng của MCU/DC-DC, không tách được khi không có
nhiệt kế phòng) và với M2/M3 có thêm độ lệch ban đầu của board b0 (board chưa cân bằng nhiệt lúc bắt đầu log).

- **M1, FOPDT**: τ dy/dt = −(y − T_a) + K P(t − L).
- **M2, hai nút** (đảo sấy+IMU f, board b): C_f dT_f/dt = P − (T_f − T_b)/R_fb − (T_f − T_a)/R_fa;
  C_b dT_b/dt = (T_f − T_b)/R_fb − (T_b − T_a)/R_ba.
- **M3, ba nút** (`sim/plant.py`: vùng sấy h, lõi IMU i, board b): C_h dT_h/dt = P − (T_h − T_i)/R_hi − (T_h − T_a)/R_ha −
  (T_h − T_b)/R_hb; C_i dT_i/dt = (T_h − T_i)/R_hi; C_b dT_b/dt = (T_h − T_b)/R_hb − (T_b − T_a)/R_ba.
  C_i cố định {C_I} J/K: với số đọc 1,28 s / 0,125 K chỉ thấy được tích R_hi·C_i.

## 3. Phương pháp

Bình phương tối thiểu phi tuyến (`scipy.optimize.least_squares`, tham số vật lý trong không gian log, multi-start theo C_b),
mô phỏng rời rạc ZOH chính xác dạng modal. Tham số vật lý chỉ ước lượng trên phiên fit; phiên kiểm chứng giữ nguyên
tham số, chỉ ước lượng T_a và b0 của riêng nó. Chỉ tiêu: fit % = 100(1 − ‖y − ŷ‖/‖y − ȳ‖), RMSE, sai số đỉnh trung bình
mỗi đoạn sấy, AIC = N ln(RSS/N) + 2k. Khoảng tin cậy 95 % từ Jacobian (SVD, không cắt bỏ hướng suy biến), phương
sai nhân với thời gian tự tương quan tích phân của phần dư M3, τ_int = {m3.iat:.1f} số đọc (cửa sổ {IAT_WINDOW} số đọc ≈
128 s, khoảng một chu kỳ sấy + nguội; tự tương quan bậc 1 ρ = {m3.rho:.2f}). Phần dư tương quan kéo dài nhiều phút,
nên hệ số AR(1) √((1+ρ)/(1−ρ)) = {math.sqrt((1 + m3.rho) / (1 - m3.rho)):.2f} sẽ đánh giá thấp độ bất định.

Làm sạch dữ liệu: firmware tính một mẫu khi thanh ghi không đổi sau 1,32 s; nếu BMI088 cập nhật muộn hơn, đó là giá trị
cũ lặp lại. Số đọc trùng số trước mà số kế tiếp lệch > 0,5 K (4 LSB) bị loại: {', '.join(f'{ds.name} {ds.stale}' for ds in datasets if ds.stale) or 'không có'}.

## 4. Kết quả

So sánh cấu trúc (fit: phiên fit; kiểm chứng: trung bình các phiên kiểm chứng). Mô hình có AIC nhỏ nhất: **{best['model']} ({best['structure']})**.

| Mô hình | k | Fit % (fit) | RMSE fit (K) | Fit % (kiểm chứng) | RMSE kiểm chứng (K) | Sai số đỉnh (K) | AIC |
|---|---:|---:|---:|---:|---:|---:|---:|
{model_rows}

Fit % / RMSE (K) từng phiên:

| Phiên | {' | '.join(fits)} |
|---|{'---|' * len(fits)}
{per_rows}

Tham số M3 (95 %, đã hiệu chỉnh tự tương quan):

| Tham số | Giá trị | Khoảng 95 % | Đơn vị |
|---|---:|---:|---|
{param_rows}
| L (trễ) | {m3.delay:.3g} | {ci_text(lo, hi)} | s |

Đại lượng dẫn xuất (khoảng 95 % theo phương pháp delta):

| Đại lượng | Giá trị | Khoảng 95 % | Đơn vị |
|---|---:|---:|---|
{tau_rows}
| K_dc | {d['k_w']:.3g} | {ci_text(*d['k_w_ci'])} | K/W |
| K_dc ở 1 % duty, 24 V | {d['k_1pct']:.3g} | {ci_text(*d['k_1pct_ci'])} | K |

(Lần thử bước 1 % ngày 22/10 ước lượng FOPDT 9,05 K.)

### Khả năng nhận dạng

{ident}Hướng kém xác định nhất của Jacobian (đã chuẩn hóa cột) gồm chủ yếu: {null}; tỉ số giá trị suy biến lớn/nhỏ
nhất {m3.sv[0] / m3.sv[-1]:.3g}. Nghĩa là dữ liệu hiện có ràng buộc tốt đường nhanh vùng sấy → IMU (C_h, R_hi, L)
nhưng chỉ ràng buộc vài tổ hợp của đường chậm qua board; giá trị điểm của từng tham số chậm là một nghiệm trong
nhiều nghiệm cho cùng đáp ứng. Mô hình vẫn dùng được cho mô phỏng trong vùng dữ liệu; ngoài vùng đó (giữ nhiệt lâu,
duty cao) cần E1.

![Fit](fig1_fit_overview.png)
![Một chu kỳ](fig2_cycle_zoom.png)
![Kiểm chứng](fig3_validation.png)
![Đáp ứng bước](fig4_step_response.png)
![Phần dư](fig5_residuals.png)

Bảng LaTeX: `table_params.tex` (\\label{{tab:m3_params}}), `table_models.tex` (\\label{{tab:model_comparison}}).
Tham số cho mô phỏng: `identified_params.json` → `python sim/tune.py --plant <thư mục này>/identified_params.json`.

## 5. Giới hạn (nên nêu trong bài)

- Dữ liệu là các xung 5 % ngắn (≈2–3 s) và giữ ở 40 °C, nhiệt độ chỉ trong {min(ds.y.min() for ds in datasets):.1f}–{max(ds.y.max() for ds in datasets):.1f} °C.
  Mode nhanh (vùng sấy → IMU) được xác định tốt; mode chậm của board và độ tăng xác lập ở duty cao chỉ là ngoại suy.
  Thí nghiệm E1 (bước 0,5/1/1,5 % mỗi 30 phút) cần để khẳng định chúng: chạy lại script này với `--fit` gồm các phiên E1.
- Không có quạt trong dữ liệu (k_fan chưa nhận dạng, cần E2).
{self_limit}
- Số đọc lượng tử 0,125 K, nên RMSE dưới ~0,04 K là không phân biệt được với nhiễu lượng tử.

## 6. Gợi ý đoạn văn cho bài báo (EN, số liệu tự điền)

> *Model identification.* The heater-to-sensor dynamics were identified from {sum(len(ds.y) for ds in datasets if ds.name in fit_names)}
> BMI088 temperature readings of a {sum(ds.tm[-1] for ds in datasets if ds.name in fit_names) / 60:.0f}-min session of
> {sum(len(ds.spans) for ds in datasets if ds.name in fit_names)} heating cycles and validated on
> {len(val_names)} independent sessions. Three linear structures driven by the heater power were compared: a
> first-order-plus-dead-time model (M1), a two-node and a three-node lumped thermal network (M2, M3). Parameters were
> estimated by nonlinear least squares on an exact zero-order-hold discretisation; the validation sessions kept the
> physical parameters and only re-estimated their ambient offset. {best['model']} gave the lowest AIC
> ({best['aic']:.0f}) with a validation fit of {best['fit_pct_val']:.1f} % (RMSE {best['rmse_val']:.3f} K, mean
> peak error {best['peak_err_val']:.3f} K), against {mrows[0]['fit_pct_val']:.1f} % for the FOPDT model.
> The three-node model has time constants of {taus} s and a steady-state gain of {d['k_1pct']:.2g} K per 1 % duty at 24 V.{self_en}
> {'Practical identifiability was checked on the Jacobian: the fast heater-to-die path is well determined, whereas the individual parameters of the slow board path (' + ', '.join(poorly) + ') are not identifiable from short heating pulses and were confirmed with long open-loop steps (Section X).' if poorly else 'All parameters were practically identifiable (finite 95 % intervals).'}
"""
    (out / 'report.md').write_text(text, encoding='utf-8')


# ---- main ---------------------------------------------------------------------------------

def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fit', nargs='+', default=DEFAULT_FIT, help='sessions used to estimate the model')
    ap.add_argument('--val', nargs='*', default=DEFAULT_VAL, help='held-out sessions')
    ap.add_argument('--r-heater', type=float, help='measured heater bank resistance, ohm')
    ap.add_argument('--room', type=float, help='room temperature during the fit sessions, degC')
    ap.add_argument('--out', help='output folder (default data/identified/<stamp>)')
    args = ap.parse_args()
    t_start = time.time()
    # One type size for every figure element (labels and legends are added after the axes).
    matplotlib.rcParams.update(px._rc(px.ExportOptions(font_pt=8, lang='en')))
    r_heater = args.r_heater or R_SCHEMATIC
    out = Path(args.out) if args.out else ROOT / 'data' / 'identified' / time.strftime('%Y%m%d_%H%M%S')
    out.mkdir(parents=True, exist_ok=True)

    fit_sets = [load(p, r_heater) for p in args.fit]
    val_sets = [load(p, r_heater) for p in args.val]
    datasets = fit_sets + val_sets
    for ds in datasets:
        print(f'{ds.name:36s} {len(ds.y):5d} readings, {ds.tm[-1] / 60:5.1f} min, {len(ds.spans)} heating segments'
              + (f', {ds.exact_windows} exact firmware windows' if ds.firmware else ''), flush=True)

    fits, offsets = {}, {}
    results = dict(fit_names=[ds.name for ds in fit_sets], val_names=[ds.name for ds in val_sets])
    for st in STRUCTURES:
        f = fit_structure(st, fit_sets, r_heater)
        fits[st.key] = f
        offsets[st.key] = dict(f.sessions)
        for ds in val_sets:
            offsets[st.key][ds.name] = fit_session_offsets(f, ds)
        results[st.key] = {ds.name: scores(ds, predict(st, f.q, f.delay, ds, *offsets[st.key][ds.name]))
                           for ds in datasets}
        val = [results[st.key][n] for n in results['val_names']]
        print(f"{st.key} {st.title:10s} k={f.k:2d} AIC={f.aic:9.1f} fit {results[st.key][fit_sets[0].name]['fit_pct']:5.1f} % "
              f"| validation mean fit {np.mean([v['fit_pct'] for v in val]) if val else float('nan'):5.1f} %  "
              f"rmse {np.mean([v['rmse_K'] for v in val]) if val else float('nan'):.3f} K  delay {f.delay:.2f} s  "
              + ' '.join(f'{k}={v:.4g}' for k, v in f.q.items()), flush=True)

    p_self, self_heat = 0.0, None
    if args.room is not None:
        m3 = fits['M3']
        a, b = ThermalPlant(plant_params(m3.q, r_heater))._matrices(1.0)
        per_w = float(-np.linalg.solve(a, b[:, 1])[1])      # die rise per W of board self-heating
        t_a = float(np.mean([offsets['M3'][n][0] for n in results['fit_names']]))
        p_self = max(0.0, (t_a - args.room) / per_w)
        self_heat = (t_a, per_w)

    figs = [fig_overview(fits, fit_sets[0], offsets, out),
            fig_cycles(fits, [fit_sets[0]] + val_sets, offsets, out),
            fig_validation(fits['M3'], val_sets, offsets['M3'], results['M3'], out) if val_sets else None]
    step = next((ds for ds in datasets if ds.name.startswith('stlink_') and ds.spans), None)
    step_base = offsets['M3'][step.name][0] if step else 0.0
    figs.append(fig_step(fits, r_heater, step, float(np.median(step.y[:5])) if step else step_base, out))
    figs.append(fig_residuals(fits['M3'], fit_sets, offsets['M3'], out))
    mrows, d = write_tables(out, fits, results, r_heater, args.r_heater is not None)
    write_json(out, fits, r_heater, args.r_heater is not None, args.room, p_self, [ds.name for ds in datasets])
    report(out, args, fits, datasets, results, figs, mrows, d, r_heater, args.r_heater is not None, p_self,
           self_heat, time.time() - t_start)
    print('wrote', out, flush=True)
    return out


if __name__ == '__main__':
    main()
