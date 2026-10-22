"""Host-side interlocks for the 24 V heater experiment (no current sensor)."""
import math
import os
import socket
from contextlib import contextmanager


class SafetyTrip(RuntimeError):
    def __init__(self, code, message, sample):
        super().__init__(f'{code}: {message}')
        self.code = code
        self.sample = dict(sample)


class SafetyMonitor:
    def __init__(self, initial, config):
        self.config = config
        self.tick = initial['tick_ms']
        self.seq = initial['seq']
        self.seq_tick = self.tick

    def check(self, row):
        cfg = self.config

        def trip(code, message):
            raise SafetyTrip(code, message, row)

        for field in ('temp_c', 'vbat_v', 'mcu_c'):
            if not math.isfinite(row[field]):
                trip('INVALID_MEASUREMENT', f'{field} is not finite')
        if row['temp_c'] >= cfg['abort_temperature_c']:
            trip('IMU_OVERTEMP', f'IMU {row["temp_c"]:.3f} C')
        if row['mcu_c'] >= cfg['abort_mcu_temperature_c']:
            trip('MCU_OVERTEMP', f'MCU {row["mcu_c"]:.3f} C')
        if row['vbat_v'] < cfg['supply_min_v']:
            trip('UNDERVOLTAGE', f'VCC_IN {row["vbat_v"]:.3f} V')
        if row['vbat_v'] > cfg['supply_max_v']:
            trip('OVERVOLTAGE', f'VCC_IN {row["vbat_v"]:.3f} V')
        if row['temp_c'] <= 10 or not row['have_temp'] or row['temp_fail']:
            trip('SENSOR_ERROR', 'Missing, failed or implausible IMU temperature')
        if row['faults']:
            trip('FIRMWARE_FAULT', f'Firmware fault mask {row["faults"]}')
        if not 0 < row['tick_ms']-self.tick <= 2500:
            trip('MCU_TIMING', 'MCU reset/stall or sampling gap exceeds 2.5 s')
        if row['seq'] != self.seq:
            self.seq, self.seq_tick = row['seq'], row['tick_ms']
        if row['tick_ms']-self.seq_tick > 3000:
            trip('STALE_TELEMETRY', 'Temperature sequence stopped for over 3 s')
        if not 0 <= row['duty_count'] <= cfg['boost_max_duty']*10000:
            trip('PWM_LIMIT', f'Unexpected heater PWM {row["duty_count"]}')
        if row['fan_count']:
            trip('UNEXPECTED_FAN', 'Fan must remain off in this natural-cooling test')
        if row['phase'] in ('baseline', 'cooldown') and (row['mode'] or row['duty_count']):
            trip('HEATER_NOT_OFF', 'Heater active during passive measurement')
        # OPEN (1) for the PC-timed boost, CTRL (3) for the firmware fast start.
        if row['phase'] in ('heat', 'hold') and row['mode'] != cfg.get('heat_mode', 1):
            trip('UNEXPECTED_MODE', 'Heating mode changed unexpectedly')
        self.tick = row['tick_ms']


@contextmanager
def exclusive_rig(lock_path, port=16666):
    """Lock this test and reject an existing OpenOCD before any board access."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open('a+b') as lock:
        lock.seek(0, 2)
        if not lock.tell():
            lock.write(b'0')
            lock.flush()
        lock.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError('Another heater test owns the rig; no board access attempted') from exc
        try:
            # Also catches older runners/debuggers which do not use our lock.
            with socket.socket() as probe:
                if os.name == 'nt':
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                try:
                    probe.bind(('127.0.0.1', port))
                except OSError as exc:
                    raise RuntimeError(f'OpenOCD port {port} is occupied; no board access attempted') from exc
            yield
        finally:
            lock.seek(0)
            if os.name == 'nt':
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
