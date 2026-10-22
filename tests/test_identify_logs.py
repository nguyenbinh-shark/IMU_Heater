"""bench/identify_logs.py on synthetic data: a known three-node plant, BMI088
sampling (1.28 s, 0.125 K steps), boost-and-hold cycles like the bench runs.
The fast heater-to-die path must come back within a few percent; the slow board
path is only checked through what the data constrain (steady gain, prediction).
Also checks the stale-reading filter and the modal simulator against the sim."""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'bench'))
sys.path.insert(0, str(ROOT / 'sim'))
import identify_logs as il  # noqa: E402
from plant import PlantParams, ThermalPlant  # noqa: E402

TRUE = dict(c_h=0.26, c_b=25.0, r_hi=18.5, r_ha=150.0, r_hb=60.0, r_ba=27.0)


def synthetic(q=TRUE, minutes=24, delay=0.3, base=33.0, seed=0, cycle_s=140.0):
    """Cycles of 5 % for 2.3 s, 0.7 % hold for 8 s, then cooling; readings every
    1.28 s (random phase), quantised; heater power on the identification grid."""
    rng = np.random.default_rng(seed)
    g = np.arange(0.0, minutes * 60.0, il.DT)
    duty = np.zeros_like(g)
    starts = np.arange(30.0, g[-1] - cycle_s, cycle_s)
    for s in starts:
        duty[(g >= s) & (g < s + 2.3)] = 0.05
        duty[(g >= s + 2.3) & (g < s + 10.3)] = 0.007
    p = duty * il.V_NOM ** 2 / il.R_NOM
    st = il.STRUCTURES[2]
    a, b, out = st.matrices(q)
    y_true = il.respond(a, b, out, st.initial(base, base, 0.0), p) + base
    tm = np.arange(rng.uniform(0, 1.28), g[-1] - 2.0, 1.28)
    y = np.round(np.interp(tm - delay, g, y_true) / il.QUANT) * il.QUANT
    spans = [(s, s + 10.3) for s in starts]
    return il.Dataset('synthetic', g, p, tm, y, spans, True)


class ModelTests(unittest.TestCase):
    def test_modal_simulation_matches_the_sim_plant(self):
        params = il.plant_params(TRUE)
        plant = ThermalPlant(params)
        p = np.r_[np.zeros(50), np.full(500, 1.0), np.zeros(1500)]
        x = np.full(3, 30.0)
        ref = []
        for pk in p:
            ref.append(x[1])
            x = plant.step(x, pk, 30.0, 1.0, il.DT)
        st = il.STRUCTURES[2]
        a, b, out = st.matrices(TRUE)
        mine = il.respond(a, b, out, np.zeros(3), p) + 30.0
        self.assertLess(np.abs(np.array(ref) - mine).max(), 1e-9)

    def test_stale_repeat_rule(self):
        y = np.array([33.0, 33.375, 33.375, 39.125, 39.125, 39.25, 40.0, 40.0])
        stale = np.r_[False, np.diff(y) == 0] & np.r_[np.abs(np.diff(y)) > 4 * il.QUANT, False]
        self.assertEqual(np.flatnonzero(stale).tolist(), [2])   # only the repeat before the 5.75 K jump


class RunPlanFormatTests(unittest.TestCase):
    def test_run_folder_reads_c_readings_and_g_duty(self):
        import csv
        import tempfile
        ds = synthetic(minutes=4)
        duty = ds.p / (il.V_NOM ** 2 / il.R_NOM)
        with tempfile.TemporaryDirectory() as temp:
            run = Path(temp) / '00_step_r0'
            run.mkdir()
            with (run / 'G.csv').open('w', newline='') as f:
                w = csv.writer(f)
                w.writerow(['host_t', 't_ms', 'gx', 'gy', 'gz', 'n', 'traw', 'vbat_mV', 'mcu_mC',
                            'duty_cnt', 'fan_pm', 'mode', 'faults'])
                for k in range(0, len(ds.g), 1):          # 20 ms, like the firmware's G lines
                    w.writerow([0, 5000 + round(ds.g[k] * 1000), 0, 0, 0, 20, 88, 24000, 33000,
                                round(duty[k] * 10000), 0, 1 if duty[k] > 0 else 0, 0])
            with (run / 'C.csv').open('w', newline='') as f:
                w = csv.writer(f)
                w.writerow(['host_t', 't_ms', 'seq', 'traw', 'trig', 'mode', 'ctrl', 'ff', 'sp_mK', 'u_ppm',
                            'duty_cnt', 'vbat_mV', 'cycles'])
                for k, (tk, yk) in enumerate(zip(ds.tm, ds.y)):
                    w.writerow([0, 5000 + round(tk * 1000), k, round((yk - 23) / 0.125), 0, 1, 0, 0, 40000, 0, 0,
                                24000, 0])
            loaded = il.load(run, il.R_NOM)
        self.assertEqual(len(loaded.y) + loaded.stale, len(ds.y))
        self.assertAlmostEqual(loaded.tm[0], 0.0)
        # same energy as the source (20 ms G lines on the 20 ms grid)
        self.assertAlmostEqual(loaded.p.sum() * il.DT, ds.p[:len(loaded.p)].sum() * il.DT, delta=0.02)


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fit_ds = synthetic(seed=1)
        cls.fit = il.fit_structure(il.STRUCTURES[2], [cls.fit_ds], il.R_NOM)

    def test_fast_path_recovered(self):
        q = self.fit.q
        for name in ('c_h', 'r_hi'):
            with self.subTest(name=name):
                self.assertAlmostEqual(q[name] / TRUE[name], 1.0, delta=0.08)
        self.assertAlmostEqual(self.fit.delay, 0.3, delta=0.15)
        d_true = il._derived_values(il.STRUCTURES[2], TRUE, il.R_NOM)
        d_fit = il.derived(self.fit, il.R_NOM)
        self.assertAlmostEqual(d_fit['taus'][1] / d_true[1], 1.0, delta=0.05)    # tau_2, heater zone
        lo, hi = d_fit['tau_ci'][1]
        self.assertTrue(lo <= d_true[1] <= hi)

    def test_validation_on_other_noise_and_phase(self):
        ds = synthetic(seed=7, minutes=12)
        offsets = il.fit_session_offsets(self.fit, ds)
        s = il.scores(ds, il.predict(self.fit.st, self.fit.q, self.fit.delay, ds, *offsets))
        self.assertGreater(s['fit_pct'], 95.0)
        self.assertLess(s['rmse_K'], 0.08)          # quantisation alone is 0.036 K
        self.assertLess(s['peak_err_K'], 0.15)

    def test_report_flags_what_the_data_cannot_tell(self):
        # Steady gain is constrained even when single slow-path parameters are not.
        k_true = il._derived_values(il.STRUCTURES[2], TRUE, il.R_NOM)[-1]
        d = il.derived(self.fit, il.R_NOM)
        lo, hi = d['k_1pct_ci']
        self.assertTrue(math.isnan(lo) or lo <= k_true <= hi)


if __name__ == '__main__':
    unittest.main()
