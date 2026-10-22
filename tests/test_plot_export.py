"""bench/plot_export.py figures and CSVs, the --export command line and the
monitor's export dialog. Uses the logs kept in data/; no hardware."""
import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'bench'))
import plot_export as px  # noqa: E402
from live_log import Session, source_for  # noqa: E402

HEAT = ROOT / 'data/heat/20261022_145715'


def loaded(folder):
    s = Session(source_for(folder))
    s.poll()
    return s


@unittest.skipUnless(HEAT.exists(), 'firmware-boost pilot session not present')
class ExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.out = Path(self.temp.name)
        self.session = loaded(HEAT)

    def tearDown(self):
        self.temp.cleanup()

    def test_png_has_the_requested_physical_size(self):
        opts = px.ExportOptions(width_cm=8.5, height_cm=6.0, dpi=300)
        (path,) = px.export_session(self.session, self.out / 'all.png', opts)
        with Image.open(path) as img:
            self.assertAlmostEqual(img.size[0], 8.5 / 2.54 * 300, delta=2)
            self.assertAlmostEqual(img.size[1], 6.0 / 2.54 * 300, delta=2)

    def test_one_file_per_segment_with_matching_csv(self):
        opts = px.ExportOptions(with_csv=True, dpi=100)
        written = px.export_session(self.session, self.out / 'cyc.png', opts, mode='segments')
        segments = self.session.segments()
        self.assertEqual(len(written), 2 * len(segments))
        csv_path = self.out / 'cyc_seg02.csv'
        with csv_path.open(encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
        t = [float(r['t_s']) for r in rows]
        self.assertAlmostEqual(t[0], -5.0, delta=0.3)      # 5 s before heater on ...
        self.assertGreaterEqual(t[-1], segments[1]['duration_s'] + 29.5)   # ... to 30 s after
        self.assertTrue(any(float(r['duty_pct']) == 5.0 for r in rows))

    def test_view_range_limits_the_csv(self):
        opts = px.ExportOptions(with_csv=True, dpi=72)
        px.export_session(self.session, self.out / 'view.png', opts, mode='view', view=(100.0, 160.0))
        with (self.out / 'view.csv').open(encoding='utf-8') as f:
            t = [float(r['t_s']) for r in csv.DictReader(f)]
        self.assertGreaterEqual(min(t), 100.0)
        self.assertLessEqual(max(t), 160.0)

    def test_vector_formats_keep_text(self):
        opts = px.ExportOptions(lang='en', dpi=72)
        (svg,) = px.export_session(self.session, self.out / 'all.svg', opts)
        self.assertIn('Temperature', svg.read_text(encoding='utf-8'))
        (pdf,) = px.export_session(self.session, self.out / 'all.pdf', opts)
        self.assertTrue(pdf.read_bytes().startswith(b'%PDF'))

    def test_compare_export(self):
        segments = self.session.segments()
        t, y = self.session.trace.array('t'), self.session.trace.array('temp')
        items = [dict(label=f"#{m['segment']}", t=t[m['i0']:m['i1'] + 1] - t[m['i0']],
                      y=y[m['i0']:m['i1'] + 1], sp=40.0, band=0.5) for m in segments]
        written = px.export_compare(items, self.out / 'cmp', px.ExportOptions(fmt='pdf', with_csv=True, dpi=72))
        self.assertEqual([p.suffix for p in written], ['.pdf', '.csv'])
        with written[1].open(encoding='utf-8') as f:
            self.assertEqual({r['label'] for r in csv.DictReader(f)}, {f"#{m['segment']}" for m in segments})

    def test_options_round_trip_ignores_unknown_keys(self):
        opts = px.ExportOptions(width_cm=12, lang='en', show_vbat=True)
        again = px.ExportOptions.from_dict({**opts.to_dict(), 'removed_option': 1})
        self.assertEqual(again, opts)

    def test_command_line_export(self):
        out = self.out / 'cli.svg'
        result = subprocess.run([sys.executable, str(ROOT / 'bench/monitor.py'), str(HEAT), '--export', str(out),
                                 '--range', 'segments', '--lang', 'en', '--size', '12x8'],
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(list(self.out.glob('cli_seg*.svg'))), len(self.session.segments()))


@unittest.skipUnless(HEAT.exists(), 'firmware-boost pilot session not present')
class DialogTests(unittest.TestCase):
    def test_dialog_previews_and_saves_selected_segments(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception as exc:
            self.skipTest(f'Tk unavailable: {exc}')
        root.withdraw()
        import monitor
        try:
            with tempfile.TemporaryDirectory() as temp, \
                    patch.object(monitor, 'SETTINGS', Path(temp) / 'settings.json'):
                app = monitor.Monitor(root, ROOT / 'data', str(HEAT), follow=False)
                app._last_slow = 0.0
                app.tick()
                app.metric_tree.selection_set(app.metric_tree.get_children()[1])
                dialog = monitor.ExportDialog(app)
                dialog.range.set('segments')
                dialog.nums['dpi'].set('120')
                dialog.lang.set('English')
                dialog.preview()
                target = Path(temp) / 'fig.png'
                with patch.object(monitor.filedialog, 'asksaveasfilename', return_value=str(target)), \
                        patch.object(monitor.messagebox, 'showinfo') as info:
                    dialog.save()
                self.assertTrue((Path(temp) / 'fig_seg02.png').exists())
                self.assertEqual(len(list(Path(temp).glob('fig_seg*.png'))), 1)   # only the selected one
                info.assert_called_once()
                saved = json.loads((Path(temp) / 'settings.json').read_text(encoding='utf-8'))
                self.assertEqual(saved['export']['lang'], 'en')
                self.assertEqual(saved['export_range'], 'segments')
                dialog.nums['width_cm'].set('abc')
                with patch.object(monitor.messagebox, 'showerror') as err:
                    dialog.save()
                err.assert_called_once()
                app.close()
        finally:
            try:
                root.destroy()
            except Exception:
                pass


if __name__ == '__main__':
    unittest.main()
