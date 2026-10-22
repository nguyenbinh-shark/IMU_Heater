"""Run bench/heat_cycles.run_cycles end to end without hardware, then the
offline analysis. The fake board keeps the firmware behaviour the runner
relies on (command queue, R fields, TIM3 compare) and uses the real C fast
start and controllers; the plant is the first-order fit from the board.
Time is virtual: sleep() advances the fake board.

    python tests/test_heat_cycles_offline.py      (needs gcc on PATH)
"""
import ctypes
import json
import shutil
import struct
import sys
import tempfile
import time
import unittest
from collections import deque
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT / 'bench'))
sys.path.insert(0, str(TESTS))
import analyze_heat_cycles
import heat_cycles
from test_boost_c import OFF, Boost, build_lib, model

FAN_CCR = 0x4000003C
FIELDS = {'ff': (0x10, 'i'), 'sp': (0x14, 'f'), 'ctrl.kind': (0x18, 'I'),
          'boost.enabled': (0x20, 'B'), 'boost.gain': (0x24, 'f'), 'boost.tau': (0x28, 'f'),
          'boost.margin': (0x2C, 'f'), 'boost.settle_ms': (0x30, 'I'), 'boost.u_hold': (0x34, 'f'),
          'boost.full_ms': (0x38, 'I'), 'boost.t_full_end': (0x3C, 'I')}


def quant(temp):
    return round((temp - 23.0) / 0.125) * 0.125 + 23.0


class FakeBoard:
    R = 0x24000000

    def __init__(self, lib, base=34.0, has_boost=True):
        self.lib, self.base = lib, base
        self.gain, self.tau = model()
        self.boost = Boost()
        self.ctrl = ctypes.create_string_buffer(lib.ctrl_sizeof())
        lib.ctrl_configure(self.ctrl, 0, None, 0)
        self.kind, self.mode, self.ff, self.sp = 0, 0, 0, 40.0
        self.duty_open = self.u = self.duty = 0.0
        self.tick, self.seq = 100000, 0
        self.temp = base
        self.y = quant(base)
        self.next_refresh = self.tick + 370
        self.lag = deque([0.0] * 1270)   # fitted effective delay, all as transport delay
        self.symbols = {'R': self.R}
        self.fields = {k: v[0] for k, v in FIELDS.items() if has_boost or not k.startswith('boost.')}
        self.max_duty_count = 0

    # ---- what heat_cycles calls -------------------------------------------
    def command(self, line):
        w = line.split()
        b = ctypes.byref(self.boost)
        if w[0] == 'MODE':
            self.mode = {'IDLE': 0, 'OPEN': 1, 'CTRL': 3}[w[1]]
            self.boost.phase = OFF
            self.duty_open = 0.0
            if self.mode == 3:
                self.lib.ctrl_reset(self.ctrl, self.sp)
                self.u = 0.0
                if self.boost.enabled and self.lib.boost_start(b, self.sp, self.y, self.tick) == OFF:
                    self.lib.ctrl_preload(self.ctrl, self.boost.u_hold)
                    self.u = self.boost.u_hold
        elif w[0] == 'DUTY':
            self.duty_open = float(w[1])
        elif w[0] == 'FF':
            self.ff = int(w[1])
        elif w[0] == 'SP':
            self.sp = float(w[1])
        elif w[0] == 'CTRL':
            params = (ctypes.c_float * 2)(*map(float, w[2:]))
            assert self.lib.ctrl_configure(self.ctrl, int(w[1]), params, len(w) - 2) == 0
            self.kind = int(w[1])
        elif w[0] == 'BOOST' and 'boost.gain' in self.fields:
            assert self.lib.boost_configure(b, *map(float, w[1:])) == 0
        self.apply()

    def sample(self):
        return dict(tick_ms=self.tick, temp_c=self.y, have_temp=1, temp_fail=0, vbat_v=24.07,
                    mcu_c=34.0, seq=self.seq, mode=self.mode, faults=0,
                    duty_count=round(self.duty * 10000))

    def read(self, addr, count, width=8):
        if addr == FAN_CCR:
            return [0]
        name = next(k for k, v in FIELDS.items() if self.R + v[0] == addr)
        value = {'ff': self.ff, 'sp': self.sp, 'ctrl.kind': self.kind}.get(name)
        if value is None:
            value = getattr(self.boost, name.split('.')[1])
        return list(struct.pack('<' + FIELDS[name][1], value))[:count]

    # ---- firmware tick + plant ----------------------------------------------
    def apply(self):
        if self.mode == 1:
            self.duty = min(max(self.duty_open, 0.0), 0.05)
        elif self.mode == 3:
            u = self.lib.boost_u(ctypes.byref(self.boost)) if self.boost.phase != OFF else self.u
            self.duty = u * 0.05   # FF 0 at the nominal supply
        else:
            self.duty = 0.0
        self.max_duty_count = max(self.max_duty_count, round(self.duty * 10000))

    def advance(self, seconds):
        for _ in range(round(seconds * 1000)):
            self.tick += 1
            if self.tick >= self.next_refresh:
                self.next_refresh += 1280
                self.y = quant(self.temp)
                self.seq += 1
                if self.mode == 3 and self.boost.phase == OFF and self.kind != 0:
                    self.u = self.lib.ctrl_update(self.ctrl, self.y, 1)
            if self.mode == 3 and self.boost.phase != OFF:
                if self.lib.boost_update(ctypes.byref(self.boost), self.tick) == OFF:
                    self.lib.ctrl_preload(self.ctrl, self.boost.u_hold)
                    self.u = self.boost.u_hold
            self.apply()
            self.lag.append(self.duty / 0.05)
            self.temp += 0.001 * (self.gain * self.lag.popleft() - (self.temp - self.base)) / self.tau


def offline_run(board, cycles, firmware_boost):
    """run_cycles with hardware, clock and output root replaced. Returns the session dir."""
    temp = Path(tempfile.mkdtemp())
    fit = Path('data/stlink_20261022_115648/first_order_fit.json')
    (temp / fit).parent.mkdir(parents=True)
    shutil.copy(ROOT / fit, temp / fit)
    (temp / 'firmware/build').mkdir(parents=True)
    (temp / 'firmware/build/imu_heater_rig.elf').write_bytes(b'fake elf')
    (temp / 'bench').mkdir()
    shutil.copy(ROOT / 'bench/heat_safety.py', temp / 'bench/heat_safety.py')
    clock = SimpleNamespace(t=0.0)

    def sleep(seconds):
        board.advance(seconds)
        clock.t += seconds

    fake_time = SimpleNamespace(sleep=sleep, monotonic=lambda: clock.t, time=lambda: 1.79e9 + clock.t,
                                strftime=time.strftime)

    @contextmanager
    def connected(out):
        try:
            yield board
        finally:
            board.command('MODE IDLE')
            final = {**board.sample(), 'fan_count': 0}
            (out / 'final_off.json').write_text(json.dumps(final, indent=2))

    with patch.object(heat_cycles, 'ROOT', temp), patch.object(heat_cycles, 'time', fake_time), \
            patch.object(heat_cycles, 'connected', connected), patch.object(heat_cycles, 'ctypes', Mock()):
        return temp, heat_cycles.run_cycles(cycles, firmware_boost)


class OfflineRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = build_lib()
        cls.temps = []

    @classmethod
    def tearDownClass(cls):
        for temp in cls.temps:
            shutil.rmtree(temp, ignore_errors=True)

    def run_and_analyze(self, firmware_boost):
        board = FakeBoard(self.lib)
        with patch('builtins.print'):
            temp, out = offline_run(board, 2, firmware_boost)
            self.temps.append(temp)
            with patch.object(sys, 'argv', ['analyze_heat_cycles.py', str(out)]):
                analyze_heat_cycles.main()
        return board, out

    def test_firmware_boost_session_completes_and_validates(self):
        board, out = self.run_and_analyze(True)
        session = json.loads((out / 'session.json').read_text())
        config = json.loads((out / 'config.json').read_text())
        self.assertEqual(session['status'], 'completed')
        self.assertEqual(config['heat_mode'], 3)
        self.assertEqual(session['firmware_boost']['ctrl_kind'], 1)
        for cycle in session['cycles']:
            plan = cycle['heat_plan']
            self.assertGreater(plan['full_power_ms'], 1000)
            self.assertEqual(cycle['heat']['start_tick_ms'], plan['start_tick_ms'])
            self.assertLessEqual(cycle['heat']['max_temp_c'], 40.5)
        self.assertEqual(board.max_duty_count, 500)
        self.assertTrue(json.loads((out / 'metrics.json').read_text())['validated'])

    def test_pc_boost_session_still_completes(self):
        _, out = self.run_and_analyze(False)
        session = json.loads((out / 'session.json').read_text())
        self.assertEqual(session['status'], 'completed')
        self.assertEqual(json.loads((out / 'config.json').read_text())['heat_mode'], 1)
        self.assertTrue(json.loads((out / 'metrics.json').read_text())['validated'])

    def test_old_firmware_is_refused_before_heating(self):
        board = FakeBoard(self.lib, has_boost=False)
        with patch('builtins.print'), self.assertRaisesRegex(RuntimeError, 'no fast start'):
            offline_run(board, 1, True)
        self.assertEqual(board.max_duty_count, 0)
        self.assertEqual(board.mode, 0)


if __name__ == '__main__':
    unittest.main()
