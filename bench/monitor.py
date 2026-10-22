"""Live viewer and controller scorer for the IMU heater logs.

    python bench/monitor.py                       # newest log under data/, follows new sessions
    python bench/monitor.py data/heat/20261022_145715
    python bench/monitor.py --data D:/other/data

Reads the CSV/JSON files the bench scripts write (bench/live_log.py); it never
talks to the board, so it is safe to leave open during a run. Tabs:
  Chỉ tiêu  metrics of every heating segment (same definitions as analyze_runs.py)
  So sánh   segments collected from any sessions, overlaid from their start
  Sự kiện   session status and the latest event lines
"""
import argparse
import csv
import math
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

from live_log import MODE_NAMES, Session, decode_faults, find_sources, source_for

ROOT = Path(__file__).resolve().parents[1]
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
            self.open_source(source_for(path))
        except FileNotFoundError as exc:
            messagebox.showerror('Không mở được', str(exc))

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

    def close(self):
        if self._job:
            self.root.after_cancel(self._job)
        self.root.destroy()


def extra_cols(extra):
    return [('source', 'Phiên', 190)] if 'source' in extra else []


def write_metrics_csv(path, rows, source=''):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=EXPORT_KEYS, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow({'source': source, **row})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder', nargs='?', help='log folder to open (default: newest under --data)')
    ap.add_argument('--data', default=str(ROOT / 'data'), help='data root to list sessions from')
    ap.add_argument('--no-follow', action='store_true', help='do not jump to new sessions')
    args = ap.parse_args()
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
