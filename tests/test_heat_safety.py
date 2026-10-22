"""Exercise fault boundaries and the real shutdown context using a fake link."""
import json
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'bench'))
import cooldown_trial
from heat_safety import SafetyMonitor, SafetyTrip, exclusive_rig

CONFIG = dict(abort_temperature_c=42, abort_mcu_temperature_c=75,
              supply_min_v=23, supply_max_v=25, boost_max_duty=.05)
INITIAL = dict(tick_ms=1000, seq=1)
GOOD = dict(tick_ms=1200, seq=2, temp_c=40, mcu_c=34, vbat_v=24,
            have_temp=1, temp_fail=0, faults=0, duty_count=50, fan_count=0,
            phase='hold', mode=1)


class SafetyTests(unittest.TestCase):
    def test_accept_normal_and_voltage_boundaries(self):
        for voltage in (23, 24, 25):
            SafetyMonitor(INITIAL, CONFIG).check({**GOOD, 'vbat_v': voltage})

    def test_fault_boundaries(self):
        cases = [
            ({'temp_c': 42}, 'IMU_OVERTEMP'),
            ({'mcu_c': 75}, 'MCU_OVERTEMP'),
            ({'vbat_v': 22.999}, 'UNDERVOLTAGE'),
            ({'vbat_v': 25.001}, 'OVERVOLTAGE'),
            ({'vbat_v': float('nan')}, 'INVALID_MEASUREMENT'),
            ({'temp_c': float('inf')}, 'INVALID_MEASUREMENT'),
            ({'have_temp': 0}, 'SENSOR_ERROR'),
            ({'temp_fail': 1}, 'SENSOR_ERROR'),
            ({'faults': 4}, 'FIRMWARE_FAULT'),
            ({'tick_ms': 20}, 'MCU_TIMING'),
            ({'tick_ms': 3501}, 'MCU_TIMING'),
            ({'duty_count': 501}, 'PWM_LIMIT'),
            ({'fan_count': 1}, 'UNEXPECTED_FAN'),
            ({'phase': 'cooldown', 'mode': 0, 'duty_count': 1}, 'HEATER_NOT_OFF'),
            ({'mode': 0}, 'UNEXPECTED_MODE'),
        ]
        for changed, code in cases:
            with self.subTest(code=code, changed=changed):
                with self.assertRaises(SafetyTrip) as caught:
                    SafetyMonitor(INITIAL, CONFIG).check({**GOOD, **changed})
                self.assertEqual(caught.exception.code, code)
                self.assertEqual(caught.exception.sample['tick_ms'], changed.get('tick_ms', GOOD['tick_ms']))

    def test_stale_sequence_with_live_mcu(self):
        guard = SafetyMonitor(INITIAL, CONFIG)
        for tick in (2000, 3000, 4000):
            guard.check({**GOOD, 'tick_ms': tick, 'seq': 1})
        with self.assertRaisesRegex(SafetyTrip, 'STALE_TELEMETRY'):
            guard.check({**GOOD, 'tick_ms': 4200, 'seq': 1})

    def test_busy_debugger_rejected_without_connection(self):
        with tempfile.TemporaryDirectory() as temp, socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen()
            port = listener.getsockname()[1]
            with self.assertRaisesRegex(RuntimeError, 'occupied'):
                with exclusive_rig(Path(temp)/'test.lock', port):
                    self.fail('Entered hardware section with occupied debugger port')

    def test_lock_rejects_second_runner_and_releases_after_exception(self):
        with tempfile.TemporaryDirectory() as temp:
            lock = Path(temp)/'test.lock'
            with self.assertRaisesRegex(ValueError, 'simulated'):
                with exclusive_rig(lock, port=0):
                    with self.assertRaisesRegex(RuntimeError, 'owns the rig'):
                        with exclusive_rig(lock, port=0):
                            self.fail('Two runners acquired the same rig')
                    raise ValueError('simulated exception')
            with exclusive_rig(lock, port=0):
                pass

    def test_real_connected_cleanup_turns_off_on_fault(self):
        for changed, code in [({'temp_c': 42}, 'IMU_OVERTEMP'),
                              ({'vbat_v': 25.001}, 'OVERVOLTAGE'),
                              ({'vbat_v': 4}, 'UNDERVOLTAGE')]:
            with self.subTest(code=code):
                self.check_connected_cleanup(changed, code)

    def check_connected_cleanup(self, changed, code):
        # Execute connected() itself; replace only hardware/ELF dependencies.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'firmware/build').mkdir(parents=True)
            (root/'firmware/build/imu_heater_rig.elf').write_bytes(b'fake')
            link = Mock()
            state = dict(mode=0, duty_count=0, fan_count=0, faults=0)

            def command(line):
                if line == 'MODE IDLE':
                    state.update(mode=0, duty_count=0)
                elif line == 'MODE OPEN':
                    state.update(mode=1)
                elif line == 'DUTY 0.05':
                    state['duty_count'] = 500
                elif line == 'FAN 0':
                    state['fan_count'] = 0

            link.command.side_effect = command
            link.sample.side_effect = lambda: dict(state)
            link.read.side_effect = lambda *args: [state['fan_count']]
            proc = Mock()
            proc.poll.return_value = None
            elf = Mock()
            elf.iter_sections.return_value = []
            with patch.object(cooldown_trial, 'ROOT', root), \
                    patch.object(cooldown_trial, 'layout', return_value=({}, {})), \
                    patch.object(cooldown_trial.subprocess, 'Popen', return_value=proc), \
                    patch.object(cooldown_trial.socket, 'create_connection', return_value=Mock()), \
                    patch.object(cooldown_trial, 'ELFFile', return_value=elf), \
                    patch.object(cooldown_trial, 'Link', return_value=link), \
                    patch.object(cooldown_trial.time, 'sleep'):
                with self.assertRaisesRegex(SafetyTrip, code):
                    with cooldown_trial.connected(root) as active:
                        active.command('MODE OPEN')
                        active.command('DUTY 0.05')
                        self.assertEqual(state['duty_count'], 500)
                        SafetyMonitor(INITIAL, CONFIG).check({**GOOD, **changed})
            self.assertEqual(state['mode'], 0)
            self.assertEqual(state['duty_count'], 0)
            self.assertEqual(json.loads((root/'final_off.json').read_text())['duty_count'], 0)
            self.assertFalse((root/'shutdown_error.txt').exists())
            proc.terminate.assert_called_once()


if __name__ == '__main__':
    unittest.main()
