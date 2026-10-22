"""Record 20 real 40 C / five-second-hold / natural-cooldown cycles.

Uses ST-Link without changing firmware. A completed cycle includes a full
60-second stable cooldown window. All observations remain in the master CSV
and individual cycle CSVs; incomplete attempts are never counted as complete.
"""
import argparse
import csv
import ctypes
import hashlib
import json
import math
import os
import statistics
import time
from collections import deque
from datetime import datetime, timezone

from cooldown_trial import connected, window_stats
from stlink_smoke import ROOT


def save_json(path, obj):
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(obj, indent=2), encoding='utf-8')
    temp.replace(path)


def stable_room(stats):
    # User defines room/idle temperature by a small range over one minute.
    # Baseline drift is recorded, not used to reject an otherwise stable window.
    return stats['span_s'] >= 60 and stats['range_c'] <= .25


class HoldTracker:
    def __init__(self):
        self.start_tick = None
        self.minimum = None
        self.maximum = None

    def update(self, tick, temp):
        # Start only once the reported temperature actually reaches ~40 C.
        if not 39.5 <= temp <= 40.5:
            self.start_tick = None
            self.minimum = self.maximum = None
        elif self.start_tick is None and temp >= 39.875:
            self.start_tick = tick
            self.minimum = self.maximum = temp
        elif self.start_tick is not None:
            self.minimum = min(self.minimum, temp)
            self.maximum = max(self.maximum, temp)
        return self.start_tick is not None and tick-self.start_tick >= 5000


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cycles', type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.cycles <= 20:
        parser.error('cycles must be between 1 and 20')
    out = ROOT / 'data/heat' / time.strftime('%Y%m%d_%H%M%S')
    out.mkdir(parents=True, exist_ok=False)
    model_path = ROOT / 'data/stlink_20261022_115648/first_order_fit.json'
    model = json.loads(model_path.read_text())
    gain = model['rise_at_one_percent_steady_c']/.01
    tau = model['tau_s']
    config = dict(requested_cycles=args.cycles, setpoint_c=40, hold_tolerance_c=.5,
                  hold_start_min_c=39.875, continuous_hold_s=5,
                  room_definition='Powered idle BMI088 temperature; no independent air thermometer',
                  stable_window_s=60, stable_range_c=.25, baseline_band_c=.25,
                  cooldown_acceptance='stable_window_only',
                  baseline_reference='Previous completed idle window, recorded for every cycle',
                  fan_duty=0, baseline_timeout_s=900, heat_timeout_s=180,
                  cooldown_timeout_s=1800, abort_temperature_c=42,
                  supply_min_v=23, supply_max_v=25, boost_max_duty=.05,
                  hold_max_duty=.015, poll_heat_s=.10, poll_idle_s=.20,
                  model=model,
                  firmware_elf_sha256=hashlib.sha256((ROOT/'firmware/build/imu_heater_rig.elf').read_bytes()).hexdigest(),
                  script_sha256=hashlib.sha256(__import__('pathlib').Path(__file__).read_bytes()).hexdigest())
    save_json(out / 'config.json', config)
    state = dict(status='starting', started_utc=datetime.now(timezone.utc).isoformat(),
                 requested_cycles=args.cycles, completed_cycles=0, output=str(out), cycles=[])
    save_json(out/'session.json', state)
    print('OUTPUT', str(out), flush=True)
    active_cycle = None
    cycle_file = None
    event_file = None
    required_sleep = os.name == 'nt'
    if required_sleep:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    try:
        with connected(out) as link, open(out/'samples.csv', 'w', newline='') as master:
            initial = link.sample()
            state['initial'] = initial
            if initial['mode'] or initial['duty_count'] or not 23 <= initial['vbat_v'] <= 25 or not 15 <= initial['temp_c'] < 38:
                raise RuntimeError('Initial state/supply/temperature check failed')
            session_start = initial['tick_ms']
            phase_start = session_start
            last_tick = session_start
            last_seq = initial['seq']
            seq_tick = last_tick
            last_print = -20000
            phase = 'baseline'
            cycle_index = 0
            master_writer = None
            cycle_writer = None
            fields = None

            def event(name, **values):
                obj = dict(event=name, cycle=cycle_index, tick_ms=last_tick, **values)
                if event_file:
                    event_file.write(json.dumps(obj)+'\n')
                    event_file.flush()
                print('EVENT', json.dumps(obj), flush=True)

            def sample(delay):
                nonlocal last_tick, last_seq, seq_tick, master_writer, fields
                if (out/'STOP').exists():
                    raise InterruptedError('STOP file requested shutdown')
                link.command('HB')
                time.sleep(delay)
                raw = link.sample()
                raw['fan_count'] = link.read(0x4000003C, 1, 32)[0]
                row = dict(host_unix_s=time.time(), cycle=cycle_index, phase=phase,
                           session_s=(raw['tick_ms']-session_start)/1000,
                           phase_s=(raw['tick_ms']-phase_start)/1000,
                           new_seq=int(raw['seq'] != last_seq), **raw)
                if master_writer is None:
                    fields = list(row)
                    master_writer = csv.DictWriter(master, fieldnames=fields)
                    master_writer.writeheader()
                master_writer.writerow(row)
                master.flush()
                if cycle_writer:
                    cycle_writer.writerow(row)
                    cycle_file.flush()
                if raw['tick_ms'] <= last_tick or raw['tick_ms']-last_tick > 2500:
                    raise RuntimeError('MCU reset/stall or sampling gap exceeds 2.5 s')
                last_tick = raw['tick_ms']
                if raw['seq'] != last_seq:
                    last_seq, seq_tick = raw['seq'], last_tick
                if last_tick-seq_tick > 3000 or raw['faults'] or raw['temp_fail'] or not raw['have_temp']:
                    raise RuntimeError('Sensor/fault/freshness check failed')
                if not 23 <= raw['vbat_v'] <= 25 or not 10 < raw['temp_c'] < 42:
                    raise RuntimeError('Supply/temperature abort limit')
                if raw['fan_count'] or raw['duty_count'] > 500:
                    raise RuntimeError('Unexpected fan/PWM')
                if phase in ('baseline', 'cooldown') and (raw['mode'] or raw['duty_count']):
                    raise RuntimeError('Heater was not off during passive measurement')
                if phase in ('heat', 'hold') and raw['mode'] != 1:
                    raise RuntimeError('Unexpected heating mode')
                return row

            def progress(row, stats=None, force=False):
                nonlocal last_print
                if force or row['tick_ms']-last_print >= 15000:
                    last_print = row['tick_ms']
                    status = dict(status=state['status'], completed_cycles=state['completed_cycles'],
                                  requested_cycles=args.cycles, row=row, window=stats)
                    save_json(out/'progress.json', status)
                    print('PROGRESS', json.dumps(status), flush=True)

            state['status'] = 'baseline'
            window = deque()
            while True:
                row = sample(.20)
                stats = window_stats(window, row)
                progress(row, stats)
                if stable_room(stats):
                    state['initial_baseline'] = stats
                    baseline = stats['mean_c']
                    idle_stats = stats
                    break
                if row['phase_s'] >= 900:
                    raise RuntimeError('Baseline did not stabilize within 15 minutes')

            for cycle_index in range(1, args.cycles+1):
                cycle_out = out / f'cycle_{cycle_index:02d}'
                cycle_out.mkdir()
                cycle_file = open(cycle_out/'samples.csv', 'w', newline='')
                event_file = open(cycle_out/'events.jsonl', 'w')
                cycle_writer = csv.DictWriter(cycle_file, fieldnames=fields)
                cycle_writer.writeheader()
                active_cycle = dict(cycle=cycle_index, status='heating', baseline_c=baseline,
                                    preheat_idle_window=idle_stats)
                save_json(cycle_out/'summary.json', active_cycle)
                state['status'] = 'running'
                state['active_cycle'] = cycle_index
                save_json(out/'session.json', state)
                if not 15 <= baseline < 38:
                    raise RuntimeError('Baseline outside qualified range')
                boost_s = min(4, -tau*math.log(1-(40-baseline)/(gain*.05)))
                hold_duty = max(0, min(.015, (40-baseline)/gain))
                active_cycle['heat_plan'] = dict(boost_s=boost_s, boost_duty=.05, hold_duty=hold_duty)
                event('heat_start', baseline_c=baseline, **active_cycle['heat_plan'])
                link.command('MODE OPEN')
                time.sleep(.05)
                phase = 'heat'
                phase_start = link.sample()['tick_ms']
                heat_start_tick = phase_start
                link.command('DUTY 0.05')
                started = time.monotonic()
                previous = started
                switched = False
                integral = 0
                tracker = HoldTracker()
                maximum = baseline
                while True:
                    now = time.monotonic()
                    if not switched and now-started >= boost_s:
                        link.command(f'DUTY {hold_duty:.6f}')
                        switched = True
                        event('boost_end', elapsed_host_s=time.monotonic()-started)
                    row = sample(.10)
                    maximum = max(maximum, row['temp_c'])
                    previous_start = tracker.start_tick
                    held = tracker.update(row['tick_ms'], row['temp_c'])
                    if tracker.start_tick is not None and previous_start is None:
                        event('hold_start', temperature_c=row['temp_c'])
                    if tracker.start_tick is None and previous_start is not None:
                        event('hold_reset', temperature_c=row['temp_c'])
                    phase = 'hold' if tracker.start_tick is not None else 'heat'
                    progress(row)
                    elapsed = (row['tick_ms']-heat_start_tick)/1000
                    dt, previous = now-previous, now
                    if switched and elapsed > 7:
                        error = 40-row['temp_c']
                        integral = max(-.004, min(.004, integral+error*dt*.00005))
                        duty = max(0, min(.015, hold_duty+.00035*error+integral))
                        link.command(f'DUTY {duty:.6f}')
                    if held:
                        active_cycle['heat'] = dict(start_tick_ms=heat_start_tick,
                            hold_start_tick_ms=tracker.start_tick,
                            reach_hold_s=(tracker.start_tick-heat_start_tick)/1000,
                            continuous_hold_s=(row['tick_ms']-tracker.start_tick)/1000,
                            hold_min_c=tracker.minimum, hold_max_c=tracker.maximum,
                            max_temp_c=maximum, temperature_before_off_c=row['temp_c'])
                        break
                    if elapsed >= 180:
                        raise RuntimeError('Cannot hold 40 +/-0.5 C for five seconds within 180 s')

                before_off = row['tick_ms']
                link.command('MODE IDLE')
                time.sleep(.05)
                off = link.sample()
                if off['mode'] or off['duty_count']:
                    raise RuntimeError('Heater-off check failed')
                phase = 'cooldown'
                phase_start = off['tick_ms']
                active_cycle['off_event'] = dict(tick_before_ms=before_off, verified=off,
                                                bracket_s=(off['tick_ms']-before_off)/1000)
                active_cycle['status'] = 'cooling'
                save_json(cycle_out/'summary.json', active_cycle)
                event('heater_off', temperature_c=off['temp_c'], off_tick_ms=off['tick_ms'])
                window = deque()
                while True:
                    row = sample(.20)
                    stats = window_stats(window, row)
                    progress(row, stats)
                    if abs(row['temp_c']-baseline) <= .25 and 'first_baseline_entry_s' not in active_cycle:
                        active_cycle['first_baseline_entry_s'] = row['phase_s']
                    if stats['span_s'] >= 60 and stats['range_c'] <= .25 and 'first_stable_window' not in active_cycle:
                        active_cycle['first_stable_window'] = dict(confirm_s=row['phase_s'], **stats)
                    if stable_room(stats):
                        active_cycle['status'] = 'completed'
                        active_cycle['cooldown'] = dict(confirm_s=row['phase_s'],
                            stable_start_s=(stats['start_tick_ms']-phase_start)/1000,
                            baseline_difference_c=stats['mean_c']-baseline, **stats)
                        active_cycle['last_sample'] = row
                        save_json(cycle_out/'summary.json', active_cycle)
                        state['cycles'].append(active_cycle)
                        state['completed_cycles'] = cycle_index
                        save_json(out/'session.json', state)
                        event('cycle_completed', completed_cycles=cycle_index,
                              cooldown_confirm_s=row['phase_s'], idle_mean_c=stats['mean_c'])
                        progress(row, stats, True)
                        baseline = stats['mean_c']
                        idle_stats = stats
                        break
                    if row['phase_s'] >= 1800:
                        raise RuntimeError('Cooldown did not stabilize within 30 minutes')
                cycle_file.flush()
                os.fsync(cycle_file.fileno())
                cycle_file.close()
                event_file.close()
                cycle_file = event_file = cycle_writer = None
                active_cycle = None
            state['status'] = 'completed'
            master.flush()
            os.fsync(master.fileno())
        if (out/'shutdown_error.txt').exists():
            raise RuntimeError('Final shutdown verification failed; see shutdown_error.txt')
    except BaseException as exc:
        state['status'] = 'interrupted' if isinstance(exc, (KeyboardInterrupt, InterruptedError)) else 'error'
        state['error'] = f'{type(exc).__name__}: {exc}'
        if active_cycle:
            active_cycle['status'] = state['status']
            active_cycle['error'] = state['error']
            save_json(out/f'cycle_{active_cycle["cycle"]:02d}'/'summary.json', active_cycle)
        raise
    finally:
        if cycle_file:
            cycle_file.close()
        if event_file:
            event_file.close()
        if required_sleep:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        state['finished_utc'] = datetime.now(timezone.utc).isoformat()
        save_json(out/'session.json', state)
        print('SESSION', json.dumps(state), flush=True)
        print('SAVED', str(out), flush=True)


if __name__ == '__main__':
    main()
