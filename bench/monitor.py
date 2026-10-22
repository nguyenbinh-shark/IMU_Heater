"""Live viewer and controller scorer for the IMU heater logs.

    python bench/monitor.py                       # newest log under data/, follows new sessions
    python bench/monitor.py data/heat/20261022_145715
    python bench/monitor.py --data D:/other/data
    python bench/monitor.py data/heat/20261022_145715 --export fig.pdf --range segments --lang en

Reads the CSV/JSON files the bench scripts write (bench/live_log.py); it never
talks to the board, so it is safe to leave open during a run. Tabs:
  Chỉ tiêu  metrics of every heating segment (same definitions as analyze_runs.py)
  So sánh   segments collected from any sessions, overlaid from their start
  Sự kiện   session status and the latest event lines
"Xuất đồ thị…" (and --export) writes report figures via bench/plot_export.py.
Packaged as an exe by build_monitor_app.cmd.
"""
import argparse
import csv
import json
import math
import os
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import matplotlib
matplotlib.use('TkAgg')
import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

import plot_export as px
from live_log import MODE_NAMES, Session, decode_faults, find_sources, source_for

FROZEN = getattr(sys, 'frozen', False)          # running as the packaged exe
ROOT = Path(__file__).resolve().parents[1]      # source tree (meaningless when frozen)
SETTINGS = Path(os.environ.get('APPDATA') or Path.home()) / 'IMU_Heater_Monitor' / 'settings.json'
POLL_MS = 500
PLOT_EVERY_S = 1.0
SLOW_EVERY_S = 2.0            # metrics, events, source list
CHUNK_BYTES = 4_000_000       # per poll while catching up on a long log
MAX_POINTS = 5000             # per plotted line
STALE_S = 5.0
WINDOWS = {'Tất cả': None, '1 phút': 60, '5 phút': 300, '15 phút': 900, '1 giờ': 3600}
COLORS = dict(temp='#2a78d6', mcu='#8a8984', sp='#1f1f1f', band='#1baf7a', heat='#eb6834',
              duty='#eb6834', vbat='#7b52c4')
COMPARE_COLORS = ['#2a78d6', '#eb6834', '#1baf7a', '#c4387a', '#7b52c4', '#b8860b', '#3a9fbf', '#52514e']
METRIC_COLS = [('segment', '#', 40), ('cycle', 'Chu kỳ', 55), ('controller', 'Bộ điều khiển', 170),
               ('start_c', 'T đầu °C', 70), ('reach_s', 'Vào dải s', 75), ('settle_s', 'Xác lập s', 75),
               ('overshoot_K', 'Vọt lố K', 70), ('peak_c', 'Đỉnh °C', 65), ('ss_mean_K', 'e TB K', 65),
               ('ss_rms_K', 'e RMS K', 65), ('dist_max_K', 'Nhiễu max K', 80),
               ('in_band_s', 'Trong dải s', 80), ('iae_Ks', 'IAE K·s', 70),
               ('duty_mean_pct', 'Duty TB %', 75), ('energy_J', 'Năng lượng J', 85), ('duration_s', 'Dài s', 60)]
EXPORT_KEYS = ['source', 'segment', 'cycle', 'controller', 'start_s', 'duration_s', 'start_c', 'reach_s',
               'settle_s', 'overshoot_K', 'peak_c', 'end_c', 'ss_mean_K', 'ss_rms_K', 'dist_max_K',
               'dist_rms_K', 'in_band_s', 'iae_Ks',
               'itae_Ks2', 'duty_mean_pct', 'duty_V2_s', 'energy_J']


def load_settings():
    try:
        return json.loads(SETTINGS.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def save_settings(**values):
    try:
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS.write_text(json.dumps({**load_settings(), **values}, indent=2), encoding='utf-8')
    except OSError:
        pass


def default_data_root():
    """The repo's data/: beside the source tree, or above the packaged exe
    (dist/IMU_Heater_Monitor/), else the last one chosen in the window."""
    if not FROZEN:
        return ROOT / 'data'
    here = Path(sys.executable).resolve().parent
    for folder in [here, *here.parents][:5]:
        if (folder / 'data').is_dir():
            return folder / 'data'
    saved = load_settings().get('data_root')
    return Path(saved) if saved and Path(saved).is_dir() else here / 'data'


def fmt(value, digits=2):
    if isinstance(value, str):
        return value
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return '—'
    return f'{value:.{digits}f}'


def thin(x, *ys):
    """Every k-th point so a line never carries more than MAX_POINTS."""
    step = max(1, math.ceil(len(x) / MAX_POINTS))
    return (x[::step],) + tuple(y[::step] for y in ys)


class Card(ttk.Frame):
    def __init__(self, parent, title):
        super().__init__(parent, padding=(8, 4))
        ttk.Label(self, text=title, style='CardTitle.TLabel').pack(anchor='w')
        self.value = ttk.Label(self, text='—', style='CardValue.TLabel')
        self.value.pack(anchor='w')

    def set(self, text, style='CardValue.TLabel'):
        self.value.configure(text=text, style=style)


class Monitor:
    def __init__(self, root, data_root, initial=None, follow=True):
        self.root, self.data_root = root, Path(data_root)
        self.session = None
        self.sources = []
        self.compare = []           # dicts: label, t, y, sp, band, metrics
        self.segments = []
        self._last_plot = self._last_slow = 0.0
        self._dirty = True
        self._job = None
        self.settings = load_settings()
        self.export_opts = px.ExportOptions.from_dict(self.settings.get('export'))
        root.title('IMU Heater Monitor')
        self.scale = root.winfo_fpixels('1i') / 96.0     # >1 on a scaled (125-200 %) display
        root.geometry(f'{int(root.winfo_screenwidth() * .9)}x{int(root.winfo_screenheight() * .85)}+20+20')
        try:
            root.state('zoomed')
        except tk.TclError:
            pass
        root.protocol('WM_DELETE_WINDOW', self.close)
        self._styles()
        self.follow = tk.BooleanVar(value=follow and initial is None)
        self.autoscroll = tk.BooleanVar(value=True)
        self.window = tk.StringVar(value='Tất cả')
        self.r_heater = tk.StringVar(value='')
        self._build()
        self.refresh_sources()
        if initial:
            self.open_path(initial)
        elif self.sources:
            self.open_source(self.sources[0])
        self._job = root.after(100, self.tick)

    # ---- layout ------------------------------------------------------------------
    def _styles(self):
        s = ttk.Style()
        s.configure('CardTitle.TLabel', foreground='#6b6a66', font=('Segoe UI', 9))
        s.configure('CardValue.TLabel', font=('Segoe UI', 15, 'bold'))
        s.configure('Good.TLabel', font=('Segoe UI', 15, 'bold'), foreground='#1b8a5a')
        s.configure('Warn.TLabel', font=('Segoe UI', 15, 'bold'), foreground='#c27c0e')
        s.configure('Bad.TLabel', font=('Segoe UI', 15, 'bold'), foreground='#c62828')
        s.configure('Treeview', rowheight=int(20 * self.scale))

    def _build(self):
        top = ttk.Frame(self.root, padding=6)
        top.pack(fill='x')
        ttk.Label(top, text='Nguồn log:').pack(side='left')
        self.source_box = ttk.Combobox(top, state='readonly', width=62)
        self.source_box.pack(side='left', padx=4)
        self.source_box.bind('<<ComboboxSelected>>', self._pick_source)
        ttk.Button(top, text='Làm mới', command=self.refresh_sources).pack(side='left')
        ttk.Button(top, text='Mở thư mục…', command=self._browse).pack(side='left', padx=4)
        ttk.Button(top, text='Xuất đồ thị…', command=lambda: ExportDialog(self)).pack(side='left')
        ttk.Checkbutton(top, text='Theo phiên mới nhất', variable=self.follow).pack(side='left', padx=6)
        ttk.Label(top, text='Cửa sổ:').pack(side='left')
        box = ttk.Combobox(top, state='readonly', width=8, values=list(WINDOWS), textvariable=self.window)
        box.pack(side='left', padx=2)
        box.bind('<<ComboboxSelected>>', lambda e: self._mark_dirty())
        ttk.Checkbutton(top, text='Tự cuộn', variable=self.autoscroll,
                        command=self._mark_dirty).pack(side='left', padx=6)
        ttk.Label(top, text='R sấy Ω:').pack(side='left')
        ttk.Entry(top, textvariable=self.r_heater, width=6).pack(side='left')

        cards = ttk.Frame(self.root, padding=(6, 0))
        cards.pack(fill='x')
        self.cards = {}
        for key, title in (('state', 'Trạng thái'), ('temp', 'IMU °C'), ('err', 'Sai số K'),
                           ('duty', 'Duty sấy'), ('vbat', 'VCC_IN'), ('mcu', 'MCU °C'),
                           ('mode', 'Chế độ / pha'), ('faults', 'Lỗi firmware'), ('time', 'Thời gian')):
            card = Card(cards, title)
            card.pack(side='left', fill='x', expand=True)
            self.cards[key] = card

        panes = ttk.PanedWindow(self.root, orient='vertical')
        panes.pack(fill='both', expand=True, padx=6, pady=6)
        # Requested sizes would give the table most of the height: once the window has
        # its real size, start at ~62 % plots. The user can drag the sash afterwards.
        def first_layout(event):
            if event.height > 300:
                panes.unbind('<Configure>')
                panes.sashpos(0, int(event.height * 0.62))
        panes.bind('<Configure>', first_layout)
        plot_frame = ttk.Frame(panes)
        panes.add(plot_frame, weight=3)
        self.fig = Figure(figsize=(8, 3.6), dpi=96 * self.scale, facecolor='#fcfcfb', layout='constrained')
        gs = self.fig.add_gridspec(3, 1, height_ratios=[3, 1.3, 1])
        self.ax_t = self.fig.add_subplot(gs[0])
        self.ax_d = self.fig.add_subplot(gs[1], sharex=self.ax_t)
        self.ax_v = self.fig.add_subplot(gs[2], sharex=self.ax_t)
        self.line_t, = self.ax_t.plot([], [], color=COLORS['temp'], lw=1.4, label='IMU (BMI088)')
        self.line_m, = self.ax_t.plot([], [], color=COLORS['mcu'], lw=0.7, alpha=0.55, label='MCU')
        self.line_sp = self.ax_t.axhline(40, color=COLORS['sp'], lw=0.9, ls=':', label='Điểm đặt')
        self.line_d, = self.ax_d.plot([], [], color=COLORS['duty'], lw=1.1, drawstyle='steps-post')
        self.line_v, = self.ax_v.plot([], [], color=COLORS['vbat'], lw=1.0)
        self.band_patch = None
        self.spans = []
        self.ax_t.set_ylabel('Nhiệt độ °C')
        self.ax_d.set_ylabel('Duty %')
        self.ax_v.set_ylabel('VCC_IN V')
        self.ax_v.set_xlabel('Thời gian từ mẫu đầu (s)')
        self.ax_t.legend(loc='upper right', fontsize=8, ncol=3, framealpha=0.85, edgecolor='none')
        for ax in (self.ax_t, self.ax_d, self.ax_v):
            ax.grid(True, color='#e4e3df', lw=0.6)
            for side in ('top', 'right'):
                ax.spines[side].set_visible(False)
        for ax in (self.ax_t, self.ax_d):
            ax.tick_params(labelbottom=False)
        self.canvas = FigureCanvasTkAgg(self.fig, master=plot_frame)
        self.toolbar = NavigationToolbar2Tk(self.canvas, plot_frame)
        self.toolbar.update()
        self.canvas.get_tk_widget().pack(fill='both', expand=True)

        self.tabs = tabs = ttk.Notebook(panes)
        panes.add(tabs, weight=2)
        self._build_metrics_tab(tabs)
        self._build_compare_tab(tabs)
        self._build_events_tab(tabs)

    def _tree(self, parent, extra=()):
        cols = list(extra) + [c[0] for c in METRIC_COLS]
        tree = ttk.Treeview(parent, columns=cols, show='headings', height=7, selectmode='extended')
        for key, title, width in extra_cols(extra) + METRIC_COLS:
            tree.heading(key, text=title)
            tree.column(key, width=int(width * self.scale), stretch=False,
                        anchor='e' if key not in ('controller', 'source') else 'w')
        ys = ttk.Scrollbar(parent, orient='vertical', command=tree.yview)
        xs = ttk.Scrollbar(parent, orient='horizontal', command=tree.xview)
        tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        tree.grid(row=0, column=0, sticky='nsew')
        ys.grid(row=0, column=1, sticky='ns')
        xs.grid(row=1, column=0, sticky='ew')
        parent.rowconfigure(0, weight=1)
        parent.columnconfigure(0, weight=1)
        return tree

    def _build_metrics_tab(self, tabs):
        tab = ttk.Frame(tabs, padding=4)
        tabs.add(tab, text='Chỉ tiêu')
        bar = ttk.Frame(tab)
        bar.pack(fill='x')
        ttk.Button(bar, text='Thêm dòng đã chọn vào so sánh', command=self.add_to_compare).pack(side='left')
        ttk.Button(bar, text='Xuất CSV…', command=lambda: self.export(self.segments, self.session_name())).pack(side='left', padx=4)
        ttk.Label(bar, text='Mỗi dòng là một đoạn sấy (chế độ ≠ IDLE), thời gian tính từ mẫu đầu tiên có sấy. '
                            'Xác lập/vọt lố/nhiễu như analyze_runs.py; e TB, e RMS: từ lúc xác lập, tối đa 300 s trước nhiễu.',
                  foreground='#6b6a66').pack(side='left', padx=8)
        frame = ttk.Frame(tab)
        frame.pack(fill='both', expand=True, pady=(4, 0))
        self.metric_tree = self._tree(frame)

    def _build_compare_tab(self, tabs):
        tab = ttk.Frame(tabs, padding=4)
        tabs.add(tab, text='So sánh')
        split = ttk.PanedWindow(tab, orient='horizontal')
        split.pack(fill='both', expand=True)
        left, right = ttk.Frame(split), ttk.Frame(split)
        split.add(left, weight=1)
        split.add(right, weight=1)

        def first_layout(event):
            if event.width > 300:
                split.unbind('<Configure>')
                split.sashpos(0, int(event.width * 0.48))
        split.bind('<Configure>', first_layout)
        bar = ttk.Frame(left)
        bar.pack(fill='x')
        ttk.Button(bar, text='Bỏ dòng đã chọn', command=self.remove_compare).pack(side='left')
        ttk.Button(bar, text='Xóa hết', command=self.clear_compare).pack(side='left', padx=4)
        ttk.Button(bar, text='Xuất CSV…', command=lambda: self.export([c['metrics'] for c in self.compare], 'so_sanh')).pack(side='left')
        frame = ttk.Frame(left)
        frame.pack(fill='both', expand=True, pady=(4, 0))
        self.compare_tree = self._tree(frame, extra=('source',))
        self.cfig = Figure(figsize=(4.5, 2.4), dpi=96 * self.scale, facecolor='#fcfcfb', layout='constrained')
        self.cax = self.cfig.add_subplot(111)
        self.ccanvas = FigureCanvasTkAgg(self.cfig, master=right)
        self.ccanvas.get_tk_widget().pack(fill='both', expand=True)
        self.draw_compare()

    def _build_events_tab(self, tabs):
        tab = ttk.Frame(tabs, padding=4)
        tabs.add(tab, text='Sự kiện')
        self.status_label = ttk.Label(tab, text='', font=('Segoe UI', 10, 'bold'))
        self.status_label.pack(anchor='w')
        self.events_text = tk.Text(tab, height=8, font=('Consolas', 9), wrap='none')
        self.events_text.pack(fill='both', expand=True)

    # ---- sources ---------------------------------------------------------------------
    def refresh_sources(self):
        self.sources = find_sources(self.data_root) if self.data_root.exists() else []
        self.source_box['values'] = [s.label(self.data_root) for s in self.sources]
        if self.session:
            for i, s in enumerate(self.sources):
                if s.path == self.session.source.path:
                    self.source_box.current(i)

    def _pick_source(self, _event):
        i = self.source_box.current()
        if 0 <= i < len(self.sources):
            self.follow.set(False)
            self.open_source(self.sources[i])

    def _browse(self):
        path = filedialog.askdirectory(initialdir=self.data_root, title='Chọn thư mục log')
        if path:
            self.follow.set(False)
            self.open_path(path)

    def open_path(self, path):
        try:
            source = source_for(path)
        except FileNotFoundError as exc:
            messagebox.showerror('Không mở được', str(exc))
            return
        # A folder from another data/ tree: list that tree from now on, and remember it.
        data = next((p for p in source.path.parents if p.name.lower() == 'data'), None)
        if data and data.resolve() != self.data_root.resolve():
            self.data_root = data
            save_settings(data_root=str(data))
        self.open_source(source)

    def open_source(self, source):
        self.session = Session(source)
        self.segments = []
        self._last_slow = 0.0
        self.root.title(f'IMU Heater Monitor — {self.session_name()}')
        self.refresh_sources()
        self._mark_dirty()

    def session_name(self):
        if not self.session:
            return ''
        try:
            return self.session.source.path.relative_to(self.data_root).as_posix()
        except ValueError:
            return self.session.source.path.name

    def _follow_latest(self):
        newest = self.sources[0] if self.sources else None
        if newest and (not self.session or newest.path != self.session.source.path) \
                and time.time() - newest.mtime < 15:
            self.open_source(newest)

    # ---- periodic update --------------------------------------------------------
    def tick(self):
        try:
            if self.session:
                if self.session.poll(CHUNK_BYTES):
                    self._dirty = True
                now = time.time()
                self.update_cards()
                if now - self._last_slow >= SLOW_EVERY_S:
                    self._last_slow = now
                    self.refresh_sources()
                    if self.follow.get():
                        self._follow_latest()
                    self.update_metrics()
                    self.update_events()
                if self._dirty and now - self._last_plot >= PLOT_EVERY_S:
                    self._last_plot = now
                    self._dirty = False
                    self.draw()
            elif self.follow.get():
                self.refresh_sources()
                self._follow_latest()
        finally:
            self._job = self.root.after(50 if self.session and self.session.behind() else POLL_MS, self.tick)

    def _mark_dirty(self):
        self._dirty = True
        self._last_plot = 0.0

    def update_cards(self):
        s = self.session
        last = s.trace.last()
        if last is None:
            self.cards['state'].set('chờ dữ liệu', 'Warn.TLabel')
            return
        sp = s.setpoint()
        age = s.age_s()
        if s.behind():
            self.cards['state'].set(f'đang tải {len(s.trace)}', 'Warn.TLabel')
        elif age is not None and age < STALE_S:
            self.cards['state'].set('● LIVE', 'Good.TLabel')
        else:
            self.cards['state'].set('đã dừng ghi', 'CardValue.TLabel')
        err = last['temp'] - sp
        self.cards['temp'].set(f"{last['temp']:.3f}")
        self.cards['err'].set(f'{err:+.3f}', 'Good.TLabel' if abs(err) <= s.band() else 'Warn.TLabel')
        self.cards['duty'].set(f"{last['duty']:.2f} %", 'Warn.TLabel' if last['duty'] > 0 else 'CardValue.TLabel')
        self.cards['vbat'].set(fmt(last['vbat'], 2) + ' V')
        self.cards['mcu'].set(fmt(last['mcu'], 1))
        mode = MODE_NAMES.get(int(last['mode']), str(int(last['mode'])))
        phase = f" / {last['phase']}" if last['phase'] else ''
        cycle = f" #{int(last['cycle'])}" if last['cycle'] else ''
        self.cards['mode'].set(f'{mode}{phase}{cycle}')
        faults = decode_faults(last['faults'])
        self.cards['faults'].set(faults, 'Bad.TLabel' if last['faults'] else 'Good.TLabel')
        span = last['t'] - s.trace.t[0]
        self.cards['time'].set(f'{int(span // 60)}:{span % 60:04.1f}')

    def draw(self):
        tr = self.session.trace if self.session else None
        if not tr or not len(tr):
            self.canvas.draw_idle()
            return
        t = tr.array('t') - tr.t[0]
        x, temp, mcu, duty, vbat = thin(t, tr.array('temp'), tr.array('mcu'), tr.array('duty'), tr.array('vbat'))
        self.line_t.set_data(x, temp)
        self.line_m.set_data(x, mcu)
        self.line_d.set_data(x, duty)
        self.line_v.set_data(x, vbat)
        sp, band = self.session.setpoint(), self.session.band()
        self.line_sp.set_ydata([sp, sp])
        if self.band_patch:
            self.band_patch.remove()
        self.band_patch = self.ax_t.axhspan(sp - band, sp + band, color=COLORS['band'], alpha=0.10, lw=0)
        for patch in self.spans:
            patch.remove()
        self.spans = [self.ax_t.axvspan(t[m['i0']], t[m['i1']], color=COLORS['heat'], alpha=0.07, lw=0)
                      for m in self.segments if m['i1'] < len(t)]
        # Zoom/pan active in the toolbar: leave the view alone until it is released.
        if self.autoscroll.get() and not self.toolbar.mode:
            win = WINDOWS[self.window.get()]
            x1 = t[-1] if t[-1] > 0 else 1.0
            x0 = max(0.0, x1 - win) if win else 0.0
            pad = (x1 - x0) * 0.02 or 1.0
            self.ax_t.set_xlim(x0, x1 + pad)
            vis = t >= x0
            ys = np.concatenate([tr.array('temp')[vis], tr.array('mcu')[vis], [sp - band, sp + band]])
            ys = ys[np.isfinite(ys)]
            self.ax_t.set_ylim(ys.min() - 0.5, ys.max() + 0.5)
            dmax = np.nanmax(tr.array('duty')[vis]) if vis.any() else 0.0
            self.ax_d.set_ylim(-0.2, max(1.0, dmax * 1.15))
            v = tr.array('vbat')[vis]
            v = v[np.isfinite(v)]
            if v.size:
                self.ax_v.set_ylim(v.min() - 0.1, v.max() + 0.1)
        self.canvas.draw_idle()

    def update_metrics(self):
        if not self.session:
            return
        try:
            r = float(self.r_heater.get()) if self.r_heater.get().strip() else None
        except ValueError:
            r = None
        self.segments = self.session.segments(r)
        self._fill(self.metric_tree, self.segments)
        self._mark_dirty()

    def _fill(self, tree, rows, extra=()):
        selected = {tree.item(i, 'values')[0] for i in tree.selection()} if not extra else set()
        tree.delete(*tree.get_children())
        for row in rows:
            values = [row.get(k, '') for k in extra] + [fmt(row.get(key), 3 if key.endswith('_K') else 2)
                                                        if key not in ('segment', 'cycle', 'controller')
                                                        else row.get(key, '') for key, _, _ in METRIC_COLS]
            if row.get('ongoing'):
                values[len(extra) + 2] = f"{row['controller']} (đang chạy)"
            item = tree.insert('', 'end', values=values)
            if str(row.get('segment')) in selected:
                tree.selection_add(item)

    def update_events(self):
        if not self.session:
            return
        self.status_label.configure(text=f'{self.session_name()}   {self.session.status_text()}')
        lines = self.session.events()
        self.events_text.delete('1.0', 'end')
        self.events_text.insert('end', '\n'.join(lines))
        self.events_text.see('end')

    # ---- comparison ---------------------------------------------------------------
    def add_to_compare(self):
        if not self.session:
            return
        tr = self.session.trace
        t, y = tr.array('t'), tr.array('temp')
        chosen = {int(self.metric_tree.item(i, 'values')[0]) for i in self.metric_tree.selection()}
        if not chosen:
            messagebox.showinfo('So sánh', 'Chọn một hoặc nhiều dòng trong bảng Chỉ tiêu trước.')
            return
        for m in self.segments:
            if m['segment'] in chosen:
                i0, i1 = m['i0'], m['i1']
                self.compare.append(dict(label=f"{self.session_name()} #{m['segment']} · {m['controller']}",
                                         t=t[i0:i1 + 1] - t[i0], y=y[i0:i1 + 1].copy(),
                                         sp=self.session.setpoint(), band=self.session.band(),
                                         metrics={**m, 'source': self.session_name()}))
        self.refresh_compare()

    def remove_compare(self):
        drop = {self.compare_tree.index(i) for i in self.compare_tree.selection()}
        self.compare = [c for k, c in enumerate(self.compare) if k not in drop]
        self.refresh_compare()

    def clear_compare(self):
        self.compare = []
        self.refresh_compare()

    def refresh_compare(self):
        self._fill(self.compare_tree, [c['metrics'] for c in self.compare], extra=('source',))
        self.draw_compare()

    def draw_compare(self):
        ax = self.cax
        ax.clear()
        for k, c in enumerate(self.compare):
            ax.plot(c['t'], c['y'], lw=1.3, color=COMPARE_COLORS[k % len(COMPARE_COLORS)], label=c['label'])
        if self.compare:
            sp, band = self.compare[0]['sp'], self.compare[0]['band']
            ax.axhspan(sp - band, sp + band, color=COLORS['band'], alpha=0.12, lw=0)
            ax.axhline(sp, color=COLORS['sp'], lw=0.8, ls=':')
            ax.legend(fontsize=7, frameon=False, loc='lower right')
        else:
            ax.text(0.5, 0.5, 'Chọn dòng ở tab Chỉ tiêu →\n"Thêm dòng đã chọn vào so sánh"',
                    ha='center', va='center', transform=ax.transAxes, color='#8a8984')
        ax.set_xlabel('Thời gian từ lúc bắt đầu sấy (s)')
        ax.set_ylabel('IMU °C')
        ax.grid(True, color='#e4e3df', lw=0.6)
        for side in ('top', 'right'):
            ax.spines[side].set_visible(False)
        self.ccanvas.draw_idle()

    def export(self, rows, name):
        if not rows:
            messagebox.showinfo('Xuất CSV', 'Không có dòng nào.')
            return
        path = filedialog.asksaveasfilename(defaultextension='.csv', initialfile=f"{name.replace('/', '_')}_metrics.csv",
                                            filetypes=[('CSV', '*.csv')])
        if path:
            write_metrics_csv(path, rows, self.session_name())

    def selected_segments(self):
        chosen = {int(self.metric_tree.item(i, 'values')[0]) for i in self.metric_tree.selection()}
        return [m for m in self.segments if m['segment'] in chosen]

    def view_range(self):
        """Time range shown on screen, seconds from the first sample."""
        return tuple(self.ax_t.get_xlim())

    def close(self):
        if self._job:
            self.root.after_cancel(self._job)
        self.root.destroy()


class ExportDialog:
    """Report figures: what, which time range, look, size and format; preview, then save."""

    RANGES = [('all', 'Toàn phiên'), ('view', 'Khung đang xem trên màn hình'),
              ('segments', 'Từng đoạn sấy chọn ở tab Chỉ tiêu (mỗi đoạn một file; không chọn = tất cả)')]

    def __init__(self, app):
        self.app = app
        o = app.export_opts
        self.win = win = tk.Toplevel(app.root)
        win.title('Xuất đồ thị')
        win.transient(app.root)
        win.resizable(False, False)
        self.what = tk.StringVar(value='session' if app.session or not app.compare else 'compare')
        self.range = tk.StringVar(value=app.settings.get('export_range', 'all'))
        self.flags = {k: tk.BooleanVar(value=getattr(o, k))
                      for k in ('show_mcu', 'show_duty', 'show_vbat', 'show_band', 'with_csv')}
        self.nums = {k: tk.StringVar(value=f'{getattr(o, k):g}') for k in ('width_cm', 'height_cm', 'dpi', 'font_pt')}
        self.lang = tk.StringVar(value={'vi': 'Tiếng Việt', 'en': 'English'}[o.lang])
        self.fmt = tk.StringVar(value=o.fmt.upper())
        self.title = tk.StringVar(value=o.title)

        f = ttk.Frame(win, padding=12)
        f.pack(fill='both')
        r = 0

        def head(text):
            nonlocal r
            ttk.Label(f, text=text, font=('Segoe UI', 9, 'bold')).grid(row=r, column=0, columnspan=4,
                                                                      sticky='w', pady=(10 if r else 0, 2))
            r += 1

        head('Nội dung')
        for value, text in (('session', f'Phiên đang mở: {app.session_name() or "—"}'),
                            ('compare', f'Bảng so sánh ({len(app.compare)} đoạn)')):
            ttk.Radiobutton(f, text=text, value=value, variable=self.what).grid(row=r, column=0, columnspan=4, sticky='w')
            r += 1
        head('Phạm vi thời gian (với phiên)')
        for value, text in self.RANGES:
            ttk.Radiobutton(f, text=text, value=value, variable=self.range).grid(row=r, column=0, columnspan=4, sticky='w')
            r += 1
        head('Hiển thị')
        for k, (key, text) in enumerate((('show_mcu', 'Nhiệt MCU'), ('show_duty', 'Panel duty'),
                                         ('show_vbat', 'Panel VCC_IN'), ('show_band', 'Dải ±0,5 °C'))):
            ttk.Checkbutton(f, text=text, variable=self.flags[key]).grid(row=r, column=k, sticky='w', padx=(0, 10))
        r += 1
        head('Định dạng')
        ttk.Label(f, text='Nhãn').grid(row=r, column=0, sticky='w')
        ttk.Combobox(f, values=['Tiếng Việt', 'English'], textvariable=self.lang, state='readonly',
                     width=11).grid(row=r, column=1, sticky='w')
        ttk.Label(f, text='Kiểu file').grid(row=r, column=2, sticky='w')
        ttk.Combobox(f, values=[x.upper() for x in px.FORMATS], textvariable=self.fmt, state='readonly',
                     width=6).grid(row=r, column=3, sticky='w')
        r += 1
        for k, (key, text) in enumerate((('width_cm', 'Rộng (cm)'), ('height_cm', 'Cao (cm)'),
                                         ('dpi', 'DPI'), ('font_pt', 'Cỡ chữ (pt)'))):
            ttk.Label(f, text=text).grid(row=r + k // 2, column=(k % 2) * 2, sticky='w', pady=1)
            ttk.Entry(f, textvariable=self.nums[key], width=8).grid(row=r + k // 2, column=(k % 2) * 2 + 1, sticky='w')
        r += 2
        ttk.Label(f, text='Tiêu đề').grid(row=r, column=0, sticky='w')
        ttk.Entry(f, textvariable=self.title, width=44).grid(row=r, column=1, columnspan=3, sticky='we')
        r += 1
        ttk.Checkbutton(f, text='Kèm file CSV dữ liệu của đúng khoảng đã vẽ', variable=self.flags['with_csv']).grid(
            row=r, column=0, columnspan=4, sticky='w', pady=(6, 0))
        r += 1
        bar = ttk.Frame(f)
        bar.grid(row=r, column=0, columnspan=4, sticky='e', pady=(12, 0))
        ttk.Button(bar, text='Xem trước', command=self.preview).pack(side='left')
        ttk.Button(bar, text='Lưu…', command=self.save).pack(side='left', padx=6)
        ttk.Button(bar, text='Đóng', command=win.destroy).pack(side='left')

    def options(self):
        try:
            nums = {k: float(v.get().replace(',', '.')) for k, v in self.nums.items()}
        except ValueError:
            raise ValueError('Kích thước, DPI và cỡ chữ phải là số.')
        if not (2 <= nums['width_cm'] <= 60 and 2 <= nums['height_cm'] <= 60 and 50 <= nums['dpi'] <= 1200
                and 4 <= nums['font_pt'] <= 24):
            raise ValueError('Rộng/cao 2–60 cm, DPI 50–1200, cỡ chữ 4–24 pt.')
        return px.ExportOptions(width_cm=nums['width_cm'], height_cm=nums['height_cm'], dpi=int(nums['dpi']),
                                font_pt=nums['font_pt'], lang='en' if self.lang.get() == 'English' else 'vi',
                                fmt=self.fmt.get().lower(), title=self.title.get().strip(),
                                **{k: v.get() for k, v in self.flags.items()})

    def _check(self):
        if self.what.get() == 'compare' and not self.app.compare:
            raise ValueError('Bảng so sánh đang trống: thêm đoạn từ tab Chỉ tiêu trước.')
        if self.what.get() == 'session' and not (self.app.session and len(self.app.session.trace)):
            raise ValueError('Chưa mở phiên nào có dữ liệu.')

    def _figure(self, opts):
        """The first figure the save would write (preview)."""
        app = self.app
        if self.what.get() == 'compare':
            return px.compare_figure(app.compare, opts)
        s = app.session
        spans = px.heating_spans_s(s.trace, app.segments)
        if self.range.get() == 'segments':
            segs = app.selected_segments() or app.segments
            if not segs:
                raise ValueError('Phiên chưa có đoạn sấy nào.')
            t = s.trace.array('t') - s.trace.t[0]
            start, end = t[segs[0]['i0']], t[segs[0]['i1']]
            return px.session_figure(s.trace, s.setpoint(), s.band(), opts, (start - 5, end + 30), start, spans)
        view = app.view_range() if self.range.get() == 'view' else None
        return px.session_figure(s.trace, s.setpoint(), s.band(), opts, view, 0.0, spans)

    def preview(self):
        try:
            self._check()
            opts = self.options()
            opts.dpi = int(96 * self.app.scale)       # true physical size on this screen
            fig = self._figure(opts)
        except ValueError as exc:
            messagebox.showerror('Xuất đồ thị', str(exc), parent=self.win)
            return
        top = tk.Toplevel(self.win)
        top.title(f'Xem trước — {opts.width_cm:g} × {opts.height_cm:g} cm')
        canvas = FigureCanvasTkAgg(fig, master=top)
        canvas.draw()
        canvas.get_tk_widget().pack()

    def save(self):
        app = self.app
        try:
            self._check()
            opts = self.options()
        except ValueError as exc:
            messagebox.showerror('Xuất đồ thị', str(exc), parent=self.win)
            return
        what, mode = self.what.get(), self.range.get()
        stem = 'so_sanh' if what == 'compare' else f"{app.session_name().replace('/', '_')}_{mode}"
        path = filedialog.asksaveasfilename(parent=self.win, defaultextension='.' + opts.fmt,
                                            initialdir=app.settings.get('export_dir') or str(app.data_root),
                                            initialfile=f'{stem}.{opts.fmt}',
                                            filetypes=[(x.upper(), '*.' + x) for x in px.FORMATS])
        if not path:
            return
        try:
            if what == 'compare':
                written = px.export_compare(app.compare, path, opts)
            else:
                written = px.export_session(app.session, path, opts, mode, view=app.view_range(),
                                            segments=app.selected_segments() or None)
        except (OSError, ValueError) as exc:
            messagebox.showerror('Xuất đồ thị', str(exc), parent=self.win)
            return
        app.export_opts = opts
        app.settings.update(export=opts.to_dict(), export_dir=str(Path(path).parent), export_range=mode)
        save_settings(export=opts.to_dict(), export_dir=str(Path(path).parent), export_range=mode)
        names = '\n'.join(p.name for p in written[:12]) + ('\n…' if len(written) > 12 else '')
        messagebox.showinfo('Xuất đồ thị', f'Đã lưu {len(written)} file vào\n{Path(path).parent}\n\n{names}',
                            parent=self.win)


def extra_cols(extra):
    return [('source', 'Phiên', 190)] if 'source' in extra else []


def write_metrics_csv(path, rows, source=''):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=EXPORT_KEYS, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow({'source': source, **row})


def export_cli(args):
    """--export: figure(s) of one log folder, no window. Prints the written paths."""
    session = Session(source_for(args.folder))
    session.poll(CHUNK_BYTES)
    while session.behind():
        session.poll(CHUNK_BYTES)
    try:
        width, height = (float(v) for v in args.size.lower().split('x'))
    except ValueError:
        raise SystemExit(f'--size {args.size}: expected WIDTHxHEIGHT in cm, e.g. 16x10')
    suffix = Path(args.export).suffix.lower().lstrip('.')
    opts = px.ExportOptions(width_cm=width, height_cm=height, dpi=args.dpi, font_pt=args.font, lang=args.lang,
                            fmt=suffix if suffix in px.FORMATS else 'png', show_mcu=args.mcu,
                            show_duty=not args.no_duty, show_vbat=args.vbat, title=args.title, with_csv=args.csv)
    for path in px.export_session(session, args.export, opts, mode=args.range):
        print(path)
    return 0


def main():
    # The windowed exe has no console: give print/argparse somewhere to write.
    for name in ('stdout', 'stderr'):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, 'w', encoding='utf-8'))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder', nargs='?', help='log folder to open (default: newest under --data)')
    ap.add_argument('--data', default=str(default_data_root()), help='data root to list sessions from')
    ap.add_argument('--no-follow', action='store_true', help='do not jump to new sessions')
    g = ap.add_argument_group('export without a window')
    g.add_argument('--export', metavar='FILE', help='write FOLDER as a .png/.pdf/.svg figure and exit')
    g.add_argument('--range', choices=['all', 'segments'], default='all',
                   help="'segments': one file per heating segment, x from heater on")
    g.add_argument('--size', default='16x10', help='width x height in cm (default 16x10)')
    g.add_argument('--dpi', type=int, default=300)
    g.add_argument('--font', type=float, default=9.0, help='font size in pt')
    g.add_argument('--lang', choices=['vi', 'en'], default='vi', help='axis labels')
    g.add_argument('--title', default='')
    g.add_argument('--vbat', action='store_true', help='add the VCC_IN panel')
    g.add_argument('--mcu', action='store_true', help='add the MCU temperature (noisy, off by default)')
    g.add_argument('--no-duty', action='store_true')
    g.add_argument('--csv', action='store_true', help='also write the plotted samples as CSV')
    args = ap.parse_args()
    if args.export:
        if not args.folder:
            ap.error('--export needs a log FOLDER')
        return export_cli(args)
    if sys.platform == 'win32':
        try:   # sharp text on scaled displays instead of a bitmap-stretched window
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    Monitor(root, args.data, args.folder, follow=not args.no_follow)
    root.mainloop()


if __name__ == '__main__':
    sys.exit(main())
