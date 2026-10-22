"""Publication-style figures and data CSVs from the log viewer's data.

Used by bench/monitor.py (Xuất đồ thị dialog and --export). Figures are built
off-screen at a physical size (cm) and saved as PNG, PDF or SVG; PDF/SVG keep
text as text. Labels in Vietnamese or English.
"""
import csv
import math
from dataclasses import asdict, dataclass, fields
from pathlib import Path

import matplotlib
import matplotlib.backends.backend_agg  # noqa: F401  savefig picks these by file type;
import matplotlib.backends.backend_pdf  # noqa: F401  imported here so a packaged app
import matplotlib.backends.backend_svg  # noqa: F401  carries them
import numpy as np
from matplotlib.figure import Figure

FORMATS = ('png', 'pdf', 'svg')
MAX_EXPORT_POINTS = 20000      # per line; keeps vector files small for long 50 Hz logs
COLORS = dict(temp='#2a78d6', mcu='#8a8984', sp='#1f1f1f', band='#1baf7a', heat='#eb6834',
              duty='#eb6834', vbat='#7b52c4')
SERIES = ['#2a78d6', '#eb6834', '#1baf7a', '#c4387a', '#7b52c4', '#b8860b', '#3a9fbf', '#52514e']
LABELS = {
    'vi': dict(temp='Nhiệt độ (°C)', imu='IMU (BMI088)', mcu='MCU', sp='Điểm đặt', band='Dải ±{b:g} °C',
               duty='Duty sấy (%)', vbat='VCC_IN (V)', time_s='Thời gian (s)', time_min='Thời gian (phút)',
               since='Thời gian từ lúc bật sấy (s)', heating='Đang sấy'),
    'en': dict(temp='Temperature (°C)', imu='IMU (BMI088)', mcu='MCU', sp='Setpoint', band='±{b:g} °C band',
               duty='Heater duty (%)', vbat='VCC_IN (V)', time_s='Time (s)', time_min='Time (min)',
               since='Time from heater on (s)', heating='Heating'),
}


@dataclass
class ExportOptions:
    width_cm: float = 16.0
    height_cm: float = 10.0
    dpi: int = 300
    font_pt: float = 9.0
    lang: str = 'vi'
    fmt: str = 'png'
    show_mcu: bool = False      # its ADC noise (±0.4 °C) clutters a report figure
    show_duty: bool = True
    show_vbat: bool = False
    show_band: bool = True
    title: str = ''
    with_csv: bool = False

    @classmethod
    def from_dict(cls, d):
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in (d or {}).items() if k in names})

    def to_dict(self):
        return asdict(self)


def _rc(opts):
    return {'font.size': opts.font_pt, 'axes.labelsize': opts.font_pt, 'legend.fontsize': opts.font_pt * 0.9,
            'xtick.labelsize': opts.font_pt * 0.9, 'ytick.labelsize': opts.font_pt * 0.9,
            'axes.titlesize': opts.font_pt * 1.1, 'lines.linewidth': 1.0, 'axes.linewidth': 0.6,
            'pdf.fonttype': 42, 'svg.fonttype': 'none'}


def _style(ax):
    ax.grid(True, color='#e4e3df', lw=0.5)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)


def _thin(x, *ys):
    step = max(1, math.ceil(len(x) / MAX_EXPORT_POINTS))
    return (x[::step],) + tuple(y[::step] for y in ys)


def _new_figure(opts):
    return Figure(figsize=(opts.width_cm / 2.54, opts.height_cm / 2.54), dpi=opts.dpi,
                  facecolor='white', layout='constrained')


def window(trace, t_range=None):
    """Index mask of samples in t_range (seconds from the first sample), and those times."""
    t = trace.array('t') - trace.t[0]
    if t_range is None:
        return np.ones(len(t), bool), t
    return (t >= t_range[0]) & (t <= t_range[1]), t


def session_figure(trace, sp, band, opts, t_range=None, x_origin=0.0, spans=()):
    """IMU (+MCU) with setpoint band, then optional duty and VCC_IN panels.
    t_range and spans are in seconds from the first sample; x_origin is
    subtracted from the time axis (a segment start gives 'time from heater on')."""
    lab = LABELS[opts.lang]
    sel, t = window(trace, t_range)
    x = t[sel] - x_origin
    if not len(x):
        raise ValueError('no samples in the chosen time range')
    minutes = x_origin == 0.0 and x[-1] - x[0] > 600
    k = 60.0 if minutes else 1.0
    panels = ['temp'] + (['duty'] if opts.show_duty else []) + (['vbat'] if opts.show_vbat else [])
    with matplotlib.rc_context(_rc(opts)):
        fig = _new_figure(opts)
        ratios = {'temp': 3.0, 'duty': 1.2, 'vbat': 1.0}
        axes = fig.subplots(len(panels), 1, sharex=True, squeeze=False,
                            gridspec_kw={'height_ratios': [ratios[p] for p in panels]})[:, 0]
        ax = axes[0]
        xs, temp, mcu, duty, vbat = _thin(x / k, trace.array('temp')[sel], trace.array('mcu')[sel],
                                          trace.array('duty')[sel], trace.array('vbat')[sel])
        for a, b in spans:
            if t_range is None or (b >= t_range[0] and a <= t_range[1]):
                ax.axvspan((a - x_origin) / k, (b - x_origin) / k, color=COLORS['heat'], alpha=0.08, lw=0)
        if opts.show_band:
            ax.axhspan(sp - band, sp + band, color=COLORS['band'], alpha=0.12, lw=0, label=lab['band'].format(b=band))
        ax.axhline(sp, color=COLORS['sp'], lw=0.8, ls=':', label=lab['sp'])
        if opts.show_mcu and np.isfinite(mcu).any():
            ax.plot(xs, mcu, color=COLORS['mcu'], lw=0.6, alpha=0.7, label=lab['mcu'])
        ax.plot(xs, temp, color=COLORS['temp'], lw=1.1, label=lab['imu'], drawstyle='steps-post')
        ax.set_ylabel(lab['temp'])
        ax.legend(loc='best', frameon=True, framealpha=0.9, edgecolor='none')
        for name, a in zip(panels[1:], axes[1:]):
            if name == 'duty':
                a.plot(xs, duty, color=COLORS['duty'], drawstyle='steps-post')
                a.set_ylabel(lab['duty'])
                a.set_ylim(bottom=0)
            else:
                a.plot(xs, vbat, color=COLORS['vbat'], lw=0.8)
                a.set_ylabel(lab['vbat'])
        axes[-1].set_xlabel(lab['since'] if x_origin else lab['time_min' if minutes else 'time_s'])
        for a in axes:
            _style(a)
        if opts.title:
            fig.suptitle(opts.title)
    return fig


def compare_figure(items, opts):
    """Overlay of segments, each {'label', 't' (from heater on), 'y', 'sp', 'band'}."""
    if not items:
        raise ValueError('nothing to compare')
    lab = LABELS[opts.lang]
    with matplotlib.rc_context(_rc(opts)):
        fig = _new_figure(opts)
        ax = fig.add_subplot(111)
        sp, band = items[0]['sp'], items[0]['band']
        if opts.show_band:
            ax.axhspan(sp - band, sp + band, color=COLORS['band'], alpha=0.12, lw=0, label=lab['band'].format(b=band))
        ax.axhline(sp, color=COLORS['sp'], lw=0.8, ls=':', label=lab['sp'])
        for n, item in enumerate(items):
            t, y = _thin(np.asarray(item['t']), np.asarray(item['y']))
            ax.plot(t, y, color=SERIES[n % len(SERIES)], lw=1.1, drawstyle='steps-post', label=item['label'])
        ax.set_xlabel(lab['since'])
        ax.set_ylabel(lab['temp'])
        ax.legend(loc='best', frameon=True, framealpha=0.9, edgecolor='none')
        _style(ax)
        if opts.title:
            ax.set_title(opts.title)
    return fig


def save(fig, path, opts):
    path = Path(path)
    fig.savefig(path, dpi=opts.dpi, format=path.suffix.lstrip('.').lower() or opts.fmt, facecolor='white')
    return path


def write_series_csv(path, trace, t_range=None, x_origin=0.0):
    sel, t = window(trace, t_range)
    cols = [('t_s', t - x_origin), ('temp_c', trace.array('temp')), ('mcu_c', trace.array('mcu')),
            ('duty_pct', trace.array('duty')), ('vbat_v', trace.array('vbat')), ('fan', trace.array('fan')),
            ('mode', trace.array('mode')), ('faults', trace.array('faults')), ('cycle', trace.array('cycle'))]
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow([c for c, _ in cols] + ['phase'])
        for i in np.flatnonzero(sel):
            w.writerow([f'{v[i]:.4f}' if c == 't_s' else f'{v[i]:g}' for c, v in cols] + [trace.phase[i]])
    return Path(path)


def heating_spans_s(trace, segments):
    """(start, end) of each heating segment in seconds from the first sample."""
    t = trace.array('t') - trace.t[0]
    return [(t[m['i0']], t[m['i1']]) for m in segments if m['i1'] < len(t)]


def export_session(session, path, opts, mode='all', view=None, segments=None, before_s=5.0, after_s=30.0):
    """Write figure(s) (+ CSV) for a log session. mode: 'all', 'view' (view = (t0, t1)
    in seconds from the first sample) or 'segments' (one file per segment, x from
    heater on, before_s/after_s around it). Returns the written paths."""
    trace = session.trace
    if not len(trace):
        raise ValueError('the log has no samples yet')
    path = Path(path)
    if path.suffix.lower().lstrip('.') not in FORMATS:
        path = path.with_suffix('.' + opts.fmt)
    sp, band = session.setpoint(), session.band()
    all_segments = session.segments()
    spans = heating_spans_s(trace, all_segments)
    t = trace.array('t') - trace.t[0]
    jobs = []
    if mode == 'segments':
        chosen = segments if segments is not None else all_segments
        for m in chosen:
            start, end = t[m['i0']], t[m['i1']]
            jobs.append((path.with_name(f"{path.stem}_seg{m['segment']:02d}{path.suffix}"),
                         (start - before_s, end + after_s), start))
    else:
        jobs.append((path, view if mode == 'view' else None, 0.0))
    written = []
    for out, t_range, origin in jobs:
        fig = session_figure(trace, sp, band, opts, t_range, origin, spans)
        written.append(save(fig, out, opts))
        if opts.with_csv:
            written.append(write_series_csv(out.with_suffix('.csv'), trace, t_range, origin))
    return written


def export_compare(items, path, opts):
    path = Path(path)
    if path.suffix.lower().lstrip('.') not in FORMATS:
        path = path.with_suffix('.' + opts.fmt)
    written = [save(compare_figure(items, opts), path, opts)]
    if opts.with_csv:
        out = path.with_suffix('.csv')
        with open(out, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['label', 't_from_heater_on_s', 'temp_c'])
            for item in items:
                for ti, yi in zip(item['t'], item['y']):
                    w.writerow([item['label'], f'{ti:.4f}', f'{yi:g}'])
        written.append(out)
    return written
