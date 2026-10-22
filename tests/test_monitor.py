"""bench/live_log.py (log reading + segment metrics) and a smoke run of the
bench/monitor.py window. No hardware; uses the logs kept in data/ and temp files."""
import csv
import json
import math
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'bench'))
import live_log  # noqa: E402
from live_log import CsvTail, Session, find_sources, open_shared, source_for  # noqa: E402

HEAT = ROOT / 'data/heat/20261022_145715'
HEAT_PC = ROOT / 'data/heat/20261022_133418'


class TailTests(unittest.TestCase):
    def test_partial_lines_wait_and_rows_come_once(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'samples.csv'
            path.write_bytes(b'tick_ms,temp_c\n1000,33.5\n2000,3')
            tail = CsvTail(path)
            self.assertEqual(tail.read(), [{'tick_ms': '1000', 'temp_c': '33.5'}])
            with path.open('ab') as f:
                f.write(b'4.0\r\n3000,34.5\n')
            self.assertEqual([r['temp_c'] for r in tail.read()], ['34.0', '34.5'])
            self.assertEqual(tail.read(), [])

    def test_truncated_file_is_reread(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'samples.csv'
            path.write_text('a,b\n1,2\n3,4\n')
            tail = CsvTail(path)
            self.assertEqual(len(tail.read()), 2)
            path.write_text('a,b\n5,6\n')
            self.assertEqual(tail.read(), [{'a': '5', 'b': '6'}])

    def test_backlog_split_by_max_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'samples.csv'
            path.write_text('a\n' + ''.join(f'{i}\n' for i in range(1000)))
            tail = CsvTail(path)
            rows = []
            while tail.offset < tail.size():
                rows += tail.read(max_bytes=500)
            self.assertEqual([int(r['a']) for r in rows], list(range(1000)))

    def test_writer_replace_survives_a_reader_holding_the_file(self):
        # Windows refuses replace() while any handle is open, even with FILE_SHARE_DELETE.
        # The viewer holds a file only for one read; heat_cycles.save_json retries for 0.5 s.
        import threading
        from heat_cycles import save_json
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / 'progress.json'
            target.write_text('{"a": 1}')
            opened = threading.Event()

            def hold():
                with open_shared(target) as reader:
                    reader.read()
                    opened.set()
                    time.sleep(0.15)

            thread = threading.Thread(target=hold)
            thread.start()
            opened.wait()
            save_json(target, {'a': 2})
            thread.join()
            self.assertEqual(live_log.read_json(target), {'a': 2})


class SessionTests(unittest.TestCase):
    def test_sources_cover_every_log_kind(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'heat/s1/cycle_01').mkdir(parents=True)
            for p in ('heat/s1/samples.csv', 'heat/s1/cycle_01/samples.csv'):
                (root / p).write_text('tick_ms\n')
            (root / 'heat/s1/session.json').write_text('{}')
            (root / 'stlink_x').mkdir()
            (root / 'stlink_x/samples.csv').write_text('tick_ms\n')
            (root / 'sess/00_PI_r0').mkdir(parents=True)
            (root / 'sess/00_PI_r0/G.csv').write_text('host_t\n')
            kinds = sorted((s.path.relative_to(root).as_posix(), s.kind) for s in find_sources(root))
            self.assertEqual(kinds, [('heat/s1', 'heat'), ('sess/00_PI_r0', 'run'), ('stlink_x', 'samples')])

    @unittest.skipUnless(HEAT.exists(), 'firmware-boost pilot session not present')
    def test_heat_session_segments_match_cycle_summaries(self):
        s = Session(source_for(HEAT))
        s.poll()
        state = json.loads((HEAT / 'session.json').read_text())
        segs = s.segments()
        self.assertEqual(len(segs), state['completed_cycles'])
        self.assertTrue(s.controller_label().startswith('FW boost'))
        for seg, cycle in zip(segs, state['cycles']):
            self.assertEqual(seg['cycle'], cycle['cycle'])
            self.assertAlmostEqual(seg['peak_c'], cycle['heat']['max_temp_c'])
            # Segment starts at the first logged sample in CTRL, at most one poll after the firmware start.
            start_tick = s.trace.t[seg['i0']] * 1000
            self.assertLess(start_tick - cycle['heat']['start_tick_ms'], 400)
            self.assertLessEqual(seg['reach_s'], cycle['heat']['reach_hold_s'])

    @unittest.skipUnless(HEAT_PC.exists(), 'PC-boost session not present')
    def test_overshoot_reflects_band_exits(self):
        s = Session(source_for(HEAT_PC))
        s.poll()
        segs = s.segments()
        self.assertEqual(len(segs), 12)
        late = [m['cycle'] for m in segs if m['settle_s'] > m['reach_s'] + 1e-9]
        self.assertEqual(late, [2, 6, 8])      # the cycles that peaked at 40.625 C
        self.assertTrue(all(math.isclose(m['overshoot_K'], m['peak_c'] - 40.0) for m in segs))
        self.assertIn('error', s.status_text())

    def test_run_folder_uses_g_and_c_files(self):
        with tempfile.TemporaryDirectory() as temp:
            run = Path(temp) / '00_PI_r0'
            run.mkdir()
            g_head = ['host_t', 't_ms', 'gx', 'gy', 'gz', 'n', 'traw', 'vbat_mV', 'mcu_mC',
                      'duty_cnt', 'fan_pm', 'mode', 'faults']
            with (run / 'G.csv').open('w', newline='') as f:
                w = csv.writer(f)
                w.writerow(g_head)
                for k in range(200):
                    temp_c = min(34 + k * 0.1, 40.0)
                    w.writerow([0, 1000 + 20 * k * 5, 0, 0, 0, 20, round((temp_c - 23) / 0.125),
                                24000, 33000, 250 if k < 60 else 80, 0, 3, 0])
            with (run / 'C.csv').open('w', newline='') as f:
                w = csv.writer(f)
                w.writerow(['host_t', 't_ms', 'seq', 'traw', 'trig', 'mode', 'ctrl', 'ff', 'sp_mK',
                            'u_ppm', 'duty_cnt', 'vbat_mV', 'cycles'])
                w.writerow([0, 1000, 1, 88, 0, 3, 1, 1, 40000, 500000, 250, 24000, 900])
            s = Session(source_for(run))
            self.assertEqual(s.source.kind, 'run')
            s.poll()
            self.assertEqual(s.setpoint(), 40.0)
            (m,) = s.segments(r_heater=28.8)
            self.assertAlmostEqual(m['start_c'], 34.0)
            self.assertAlmostEqual(m['reach_s'], 55 * 0.1, delta=0.11)
            self.assertAlmostEqual(m['energy_J'], m['duty_V2_s'] / 28.8)
            self.assertTrue(m['ongoing'])


class MonitorWindowTests(unittest.TestCase):
    def test_window_loads_a_session_and_compares(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception as exc:       # no display
            self.skipTest(f'Tk unavailable: {exc}')
        root.withdraw()
        import monitor
        try:
            with tempfile.TemporaryDirectory() as temp:
                folder = Path(temp) / 'heat/live'
                folder.mkdir(parents=True)
                (folder / 'session.json').write_text(json.dumps({'status': 'running', 'completed_cycles': 0,
                                                                 'requested_cycles': 1}))
                (folder / 'config.json').write_text(json.dumps({'setpoint_c': 40, 'hold_tolerance_c': .5}))
                csv_path = folder / 'samples.csv'
                header = 'tick_ms,cycle,phase,temp_c,vbat_v,mcu_c,mode,faults,duty_count,fan_count\n'
                csv_path.write_text(header)
                app = monitor.Monitor(root, temp, follow=True)
                self.assertIsNotNone(app.session)
                for k in range(120):           # a live writer appending while the window polls
                    temp_c = min(33.5 + 0.125 * k, 40.0)
                    mode, duty = (1, 500 if k < 40 else 70) if 10 <= k < 100 else (0, 0)
                    with csv_path.open('a') as f:
                        f.write(f'{1000 + 100 * k},1,heat,{temp_c},24.07,34.0,{mode},0,{duty},0\n')
                    if k % 20 == 0:
                        app._last_slow = 0.0
                        app.tick()
                app._last_slow = 0.0
                app.tick()
                root.update()
                self.assertEqual(app.cards['state'].value.cget('text'), '● LIVE')
                os.utime(csv_path, (time.time() - 60, time.time() - 60))   # writer stopped a minute ago
                app.update_cards()
                self.assertEqual(app.cards['state'].value.cget('text'), 'đã dừng ghi')
                self.assertEqual(len(app.metric_tree.get_children()), 1)
                app.metric_tree.selection_set(app.metric_tree.get_children()[0])
                app.add_to_compare()
                self.assertEqual(len(app.compare), 1)
                out = Path(temp) / 'm.csv'
                monitor.write_metrics_csv(out, [c['metrics'] for c in app.compare], 'x')
                self.assertIn('reach_s', out.read_text().splitlines()[0])
                app.close()
        finally:
            try:
                root.destroy()
            except Exception:
                pass


if __name__ == '__main__':
    unittest.main()
