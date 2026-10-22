"""Read the rig's logs while they are being written, and score heating segments.

Covers every log the bench writes:
  heat     data/heat/<stamp>/samples.csv (+ session.json, config.json, cycle_*/)
  samples  ST-Link one-offs: data/stlink_*, data/fast_settle_*, data/cooldown_*
  run      run_plan.py runs: <session>/<NN>_<id>_r<k>/G.csv, C.csv, meta.json

Each read opens the file (sharing read/write/delete on Windows) and closes it
straight away. Windows still refuses a replace() onto a file that is open at
that instant, so heat_cycles.save_json retries for 0.5 s; a read of a JSON
file here takes well under 1 ms. No hardware access.
"""
import csv
import json
import math
import os
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from metrics import STEADY_WINDOW, temp_metrics
from protocol import FAULTS, MODES

MODE_NAMES = {v: k for k, v in MODES.items()}
FAN_ARR = 7680            # TIM2 period: fan_count / FAN_ARR = fan fraction
LIVE_S = 15.0             # a source modified this recently counts as being written


def open_shared(path):
    """Binary read handle that lets the writer append, rename or replace the file."""
    if os.name != 'nt':
        return open(path, 'rb')
    import ctypes
    import msvcrt
    from ctypes import wintypes
    create = ctypes.windll.kernel32.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    # GENERIC_READ, share read|write|delete, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL
    handle = create(str(path), 0x80000000, 7, None, 3, 0x80, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        raise FileNotFoundError(str(path))
    return os.fdopen(msvcrt.open_osfhandle(handle, os.O_RDONLY), 'rb')


def read_json(path):
    try:
        with open_shared(path) as f:
            return json.loads(f.read().decode('utf-8'))
    except (OSError, ValueError):
        return None


class CsvTail:
    """Incremental CSV reader: each read() returns only rows completed since the last."""

    def __init__(self, path):
        self.path = Path(path)
        self.offset = 0
        self.header = None
        self.partial = b''

    def size(self):
        try:
            return self.path.stat().st_size
        except OSError:
            return 0

    def read(self, max_bytes=None):
        """max_bytes splits a large backlog over several calls (keeps a GUI responsive)."""
        size = self.size()
        if size < self.offset:            # truncated or replaced: start over
            self.offset, self.header, self.partial = 0, None, b''
        if size == self.offset:
            return []
        try:
            with open_shared(self.path) as f:
                f.seek(self.offset)
                data = f.read(min(size - self.offset, max_bytes or size))
        except OSError:
            return []
        self.offset += len(data)
        lines = (self.partial + data).split(b'\n')
        self.partial = lines.pop()        # unfinished last line waits for the next read
        rows = []
        for raw in lines:
            line = raw.decode('utf-8', 'replace').rstrip('\r')
            if not line:
                continue
            fields = next(csv.reader([line]))
            if self.header is None:
                self.header = fields
            elif len(fields) == len(self.header):
                rows.append(dict(zip(self.header, fields)))
        return rows


def _num(row, *names, scale=1.0, default=math.nan):
    for name in names:
        value = row.get(name)
        if value not in (None, ''):
            try:
                return float(value) * scale
            except ValueError:
                return default
    return default


class Trace:
    """Normalised samples: device time (s), IMU/MCU degC, duty %, VCC_IN V, mode, faults.
    seq is the firmware's temperature-sample counter (ST-Link logs; NaN in G.csv)."""

    FIELDS = ('t', 'temp', 'duty', 'vbat', 'mcu', 'mode', 'faults', 'fan', 'cycle', 'seq')

    def __init__(self):
        for name in self.FIELDS:
            setattr(self, name, [])
        self.phase = []
        self.ct, self.sp, self.u = [], [], []   # C.csv: controller samples
        self.ctemp = []                         # C.csv: the reading of each sensor update
        self._cache = {}

    def __len__(self):
        return len(self.t)

    def add(self, row):
        if 'tick_ms' in row:
            t = _num(row, 'tick_ms', scale=1e-3)
        else:
            t = _num(row, 't_ms', scale=1e-3)
        if math.isnan(t):
            return
        temp = _num(row, 'temp_c')
        if math.isnan(temp):
            temp = _num(row, 'traw') * 0.125 + 23.0
        fan = _num(row, 'fan_pm', scale=1e-3)
        if math.isnan(fan):
            fan = _num(row, 'fan_count', scale=1.0 / FAN_ARR, default=0.0)
        values = dict(t=t, temp=temp, duty=_num(row, 'duty_count', 'duty_cnt', scale=0.01),
                      vbat=_num(row, 'vbat_v'), mcu=_num(row, 'mcu_c'), mode=_num(row, 'mode', default=0.0),
                      faults=_num(row, 'faults', default=0.0), fan=fan, cycle=_num(row, 'cycle', default=0.0),
                      seq=_num(row, 'seq'))
        if math.isnan(values['vbat']):
            values['vbat'] = _num(row, 'vbat_mV', scale=1e-3)
        if math.isnan(values['mcu']):
            values['mcu'] = _num(row, 'mcu_mC', scale=1e-3)
        for name in self.FIELDS:
            getattr(self, name).append(values[name])
        self.phase.append(row.get('phase', ''))
        self._cache.clear()

    def add_control(self, row):
        t = _num(row, 't_ms', scale=1e-3)
        if not math.isnan(t):
            self.ct.append(t)
            self.sp.append(_num(row, 'sp_mK', scale=1e-3))
            self.u.append(_num(row, 'u_ppm', scale=1e-6))
            self.ctemp.append(_num(row, 'traw') * 0.125 + 23.0)
            self._cache.clear()

    def array(self, name):
        if name not in self._cache:
            self._cache[name] = np.asarray(getattr(self, name), dtype=float)
        return self._cache[name]

    def last(self):
        if not self.t:
            return None
        out = {name: getattr(self, name)[-1] for name in self.FIELDS}
        out['phase'] = self.phase[-1]
        return out


@dataclass
class Source:
    path: Path
    kind: str          # 'heat' | 'samples' | 'run'
    mtime: float

    def label(self, root):
        try:
            name = self.path.relative_to(root).as_posix()
        except ValueError:
            name = str(self.path)
        live = '  ● đang ghi' if time.time() - self.mtime < LIVE_S else ''
        return f'{name}  [{self.kind}]{live}'


def find_sources(root):
    """Every log folder under root, newest first."""
    root = Path(root)
    out = []
    for samples in root.rglob('samples.csv'):
        folder = samples.parent
        if folder.name.startswith('cycle_'):       # per-cycle copies of a heat session
            continue
        kind = 'heat' if (folder / 'session.json').exists() else 'samples'
        out.append(Source(folder, kind, samples.stat().st_mtime))
    for g in root.rglob('G.csv'):
        out.append(Source(g.parent, 'run', g.stat().st_mtime))
    return sorted(out, key=lambda s: s.mtime, reverse=True)


def source_for(path):
    path = Path(path)
    if (path / 'G.csv').exists():
        return Source(path, 'run', (path / 'G.csv').stat().st_mtime)
    if (path / 'samples.csv').exists():
        kind = 'heat' if (path / 'session.json').exists() else 'samples'
        return Source(path, kind, (path / 'samples.csv').stat().st_mtime)
    raise FileNotFoundError(f'{path}: no samples.csv or G.csv')


class Session:
    """One log folder followed incrementally."""

    def __init__(self, source):
        self.source = source
        self.trace = Trace()
        p = source.path
        if source.kind == 'run':
            self.tails = [(CsvTail(p / 'G.csv'), self.trace.add), (CsvTail(p / 'C.csv'), self.trace.add_control)]
        else:
            self.tails = [(CsvTail(p / 'samples.csv'), self.trace.add)]
        self.config = self.state = self.meta = None
        self._json_at = 0.0
        self.refresh_json(force=True)

    def poll(self, max_bytes=None):
        """Read what was appended since the last call. Returns the number of new samples."""
        before = len(self.trace)
        for tail, sink in self.tails:
            for row in tail.read(max_bytes):
                sink(row)
        self.refresh_json()
        return len(self.trace) - before

    def refresh_json(self, force=False):
        if not force and time.time() - self._json_at < 2.0:
            return
        self._json_at = time.time()
        p = self.source.path
        self.config = read_json(p / 'config.json') or self.config
        self.state = read_json(p / 'session.json') or self.state
        self.meta = read_json(p / 'meta.json') or self.meta

    # ---- context ---------------------------------------------------------------
    def setpoint(self):
        if self.trace.sp and not math.isnan(self.trace.sp[-1]):
            return self.trace.sp[-1]
        for d, key in ((self.config, 'setpoint_c'), (self.config, 'sp_c')):
            if d and key in d:
                return float(d[key])
        if self.meta:
            return float(self.meta.get('run', {}).get('sp', 40.0))
        return 40.0

    def band(self):
        for key in ('hold_tolerance_c', 'tolerance_c'):
            if self.config and key in self.config:
                return float(self.config[key])
        return 0.5

    def controller_label(self):
        if self.meta:
            return f"{self.meta.get('controller', '?')}{' +FF' if self.meta.get('ff') else ''} ({self.meta.get('mode', '')})"
        if self.config:
            fw = self.config.get('firmware_boost')
            if fw:
                return f"FW boost m={fw.get('margin_c', 0):.2f} + PI"
            if self.config.get('controller'):
                return self.config['controller']
            if 'boost_max_duty' in self.config:
                return 'PC boost + PI'
        return 'OPEN/khác'

    def status_text(self):
        if self.state:
            s = self.state
            text = f"{s.get('status', '?')}  {s.get('completed_cycles', 0)}/{s.get('requested_cycles', '?')} chu kỳ"
            if s.get('error'):
                text += f"  lỗi: {s['error'][:80]}"
            return text
        if self.meta:
            return f"run {self.meta.get('status', 'đang chạy?')}"
        return ''

    def events(self, limit=40):
        """Latest event lines: heat cycle events.jsonl or run events.csv."""
        p = self.source.path
        lines = []
        if self.source.kind == 'heat':
            cycles = sorted(p.glob('cycle_*/events.jsonl'))
            for path in cycles[-2:]:
                try:
                    with open_shared(path) as f:
                        lines += f.read().decode('utf-8', 'replace').splitlines()
                except OSError:
                    pass
        elif (p / 'events.csv').exists():
            try:
                with open_shared(p / 'events.csv') as f:
                    lines = f.read().decode('utf-8', 'replace').splitlines()[1:]
            except OSError:
                pass
        return lines[-limit:]

    def age_s(self):
        """Seconds since a log file last grew (by its mtime, not by when we read it)."""
        mtimes = []
        for tail, _ in self.tails:
            try:
                mtimes.append(tail.path.stat().st_mtime)
            except OSError:
                pass
        return time.time() - max(mtimes) if mtimes else None

    def behind(self):
        """True while part of a file is still unread (initial load of a long log)."""
        return any(tail.offset < tail.size() for tail, _ in self.tails)

    def disturbance_s(self):
        """First FAN>0 event of a finished run_plan run (meta.json), from the run start."""
        if not self.meta:
            return None
        fans = [float(t) for t, cmd in self.meta.get('run', {}).get('events', [])
                if cmd.split()[0] == 'FAN' and float(cmd.split()[1]) > 0]
        return min(fans) if fans else None

    def segments(self, r_heater=None):
        return segment_metrics(self.trace, self.setpoint(), self.band(), r_heater,
                               label=self.controller_label(), t_dist=self.disturbance_s())


# ---- scoring -----------------------------------------------------------------

def heating_spans(mode):
    """(i0, i1) index ranges where the heater mode is not IDLE, i1 inclusive."""
    active = np.asarray(mode) > 0
    spans, start = [], None
    for i, on in enumerate(active):
        if on and start is None:
            start = i
        elif not on and start is not None:
            spans.append((start, i - 1))
            start = None
    if start is not None:
        spans.append((start, len(active) - 1))
    return spans


def segment_metrics(trace, sp, band=0.5, r_heater=None, label='', t_dist=None):
    """Metrics per heating segment, with the definitions of analyze_runs.py
    (settling, overshoot, disturbance peak) plus reach time, time in band,
    IAE/ITAE and heater energy. Steady-state error covers the last 300 s before
    the disturbance as there, but never the warm-up: a 10 s heat-cycle hold is
    scored from its settling time on. t_dist is counted from the segment start."""
    if not len(trace):
        return []
    t, y = trace.array('t'), trace.array('temp')
    duty, vbat = trace.array('duty'), trace.array('vbat')
    cycle = trace.array('cycle')
    out = []
    for n, (i0, i1) in enumerate(heating_spans(trace.array('mode')), 1):
        ts = t[i0:i1 + 1] - t[i0]
        ys = y[i0:i1 + 1]
        if len(ts) < 2:
            continue
        e = ys - sp
        dt = np.diff(ts, append=ts[-1])
        inside = np.abs(e) <= band
        m = dict(segment=n, i0=i0, i1=i1, cycle=int(cycle[i0]) if cycle[i0] else n, controller=label,
                 start_s=float(t[i0] - t[0]), duration_s=float(ts[-1]),
                 start_c=float(ys[0]), peak_c=float(ys.max()), end_c=float(ys[-1]),
                 reach_s=float(ts[np.argmax(inside)]) if inside.any() else math.nan)
        end = t_dist if t_dist is not None and t_dist < ts[-1] else None
        m.update(temp_metrics(ts, ys, sp, end, ts[-1] + 1e-9))
        stop = end if end is not None else ts[-1] + 1e-9
        w0 = stop - STEADY_WINDOW
        if not math.isnan(m['settle_s']):
            w0 = max(w0, m['settle_s'])
        steady = (ts >= w0) & (ts < stop)
        m['ss_mean_K'] = float(e[steady].mean()) if steady.any() else math.nan
        m['ss_rms_K'] = float(np.sqrt(np.mean(e[steady] ** 2))) if steady.any() else math.nan
        m['in_band_s'] = float(np.sum(dt[inside]))
        m['iae_Ks'] = float(np.sum(np.abs(e) * dt))
        m['itae_Ks2'] = float(np.sum(ts * np.abs(e) * dt))
        d = duty[i0:i1 + 1] / 100.0
        v = vbat[i0:i1 + 1]
        m['duty_mean_pct'] = float(np.mean(d) * 100.0)
        m['duty_V2_s'] = float(np.nansum(d * v ** 2 * dt))
        m['energy_J'] = m['duty_V2_s'] / r_heater if r_heater else math.nan
        m['ongoing'] = bool(i1 == len(t) - 1 and trace.mode[-1] > 0)
        out.append(m)
    return out


def decode_faults(mask):
    mask = int(mask or 0)
    names = [name for bit, name in FAULTS.items() if mask & bit]
    return ', '.join(names) if names else 'không'
