"""Heat to 40 C, turn off, and measure return to the powered idle baseline.

Natural cooling (fan commanded off), no firmware changes. All times use the
MCU tick. Stability requires a complete 60 s window with <=0.25 C peak-to-peak.
This measures an operational idle temperature, not independent room air.
"""
import csv
import json
import math
import socket
import statistics
import subprocess
import time
from collections import deque
from contextlib import contextmanager

from elftools.elf.elffile import ELFFile
from stlink_smoke import Link, ROOT, OCD, layout


@contextmanager
def connected(out):
    symbols, fields = layout(ROOT / 'firmware/build/imu_heater_rig.elf')
    sock = None
    link = None
    with open(out / 'openocd.log', 'w') as log:
        proc = subprocess.Popen([
            str(OCD / 'bin/openocd.exe'), '-s', str(OCD / 'scripts'),
            '-f', 'interface/stlink.cfg', '-f', 'target/stm32h7x.cfg',
            '-c', 'adapter speed 1000', '-c', 'bindto 127.0.0.1',
            '-c', 'tcl_port 16666', '-c', 'telnet_port disabled',
            '-c', 'gdb_port disabled', '-c', 'init'],
            stdout=log, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            for _ in range(50):
                if proc.poll() is not None:
                    raise RuntimeError((out / 'openocd.log').read_text())
                try:
                    sock = socket.create_connection(('127.0.0.1', 16666), timeout=2)
                    break
                except OSError:
                    time.sleep(.1)
            if sock is None:
                raise RuntimeError('OpenOCD did not start')
            candidate = Link(sock, symbols, fields)
            with open(ROOT / 'firmware/build/imu_heater_rig.elf', 'rb') as f:
                elf = ELFFile(f)
                for section in elf.iter_sections():
                    if not section['sh_flags'] & 2 or section['sh_type'] == 'SHT_NOBITS' or not section['sh_size']:
                        continue
                    seg = next(s for s in elf.iter_segments()
                               if s['p_type'] == 'PT_LOAD' and s.section_in_segment(section))
                    addr = seg['p_paddr'] + section['sh_offset'] - seg['p_offset']
                    if not 0x08000000 <= addr < 0x08100000:
                        continue
                    expected = section.data()
                    for offset in range(0, len(expected), 1024):
                        chunk = expected[offset:offset+1024]
                        if bytes(candidate.read(addr+offset, len(chunk))) != chunk:
                            raise RuntimeError('Flash differs from ELF; no RAM writes sent')
            link = candidate
            link.command('MODE IDLE')
            link.command('FAN 0')
            time.sleep(.2)
            yield link
        finally:
            if link:
                try:
                    link.command('MODE IDLE')
                    link.command('FAN 0')
                    time.sleep(.2)
                    final = link.sample()
                    final['fan_count'] = link.read(0x4000003C, 1, 32)[0]
                    (out / 'final_off.json').write_text(json.dumps(final, indent=2))
                    print('FINAL_OFF', json.dumps(final), flush=True)
                    if final['mode'] or final['duty_count'] or final['fan_count']:
                        raise RuntimeError('Final outputs are not off')
                except Exception as e:
                    (out / 'shutdown_error.txt').write_text(str(e))
                    print('SHUTDOWN_ERROR', str(e), flush=True)
            if sock:
                sock.close()
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def window_stats(window, row, seconds=60):
    window.append(row)
    cutoff = row['tick_ms'] - seconds*1000
    while len(window) > 1 and window[1]['tick_ms'] <= cutoff:
        window.popleft()
    temps = [r['temp_c'] for r in window]
    return {'span_s': (row['tick_ms']-window[0]['tick_ms'])/1000,
            'mean_c': statistics.mean(temps), 'min_c': min(temps),
            'max_c': max(temps), 'range_c': max(temps)-min(temps),
            'start_tick_ms': window[0]['tick_ms'], 'samples': len(window)}


def run():
    out = ROOT / 'data' / time.strftime('cooldown_%Y%m%d_%H%M%S')
    out.mkdir(parents=True, exist_ok=False)
    config = dict(setpoint_c=40, heat_band_c=.5, hold_in_band_s=30,
                  stable_window_s=60, stable_range_c=.25, baseline_match_c=.25,
                  fan=0, baseline_timeout_s=900, heat_timeout_s=180,
                  cooldown_timeout_s=1800, abort_temperature_c=42)
    (out / 'config.json').write_text(json.dumps(config, indent=2))
    summary = {'status': 'running', 'config': config}
    print('OUTPUT', str(out), flush=True)
    try:
        with connected(out) as link, open(out / 'samples.csv', 'w', newline='') as f:
            initial = link.sample()
            summary['initial'] = initial
            if initial['mode'] or initial['duty_count']:
                raise RuntimeError('Initial heater-off check failed')
            if not 23 <= initial['vbat_v'] <= 25 or not 15 <= initial['temp_c'] < 38:
                raise RuntimeError('Need 23-25 V supply and starting IMU temperature 15-38 C')
            writer = None
            last_tick = initial['tick_ms']
            last_seq = initial['seq']
            seq_changed_at = last_tick
            last_print = -10000
            phase = 'baseline'
            phase_start = last_tick

            def sample(delay):
                nonlocal writer, last_tick, last_seq, seq_changed_at
                link.command('HB')
                time.sleep(delay)
                row = link.sample()
                row['fan_count'] = link.read(0x4000003C, 1, 32)[0]
                row = dict(host_time=time.time(), phase=phase,
                           phase_s=(row['tick_ms']-phase_start)/1000, **row)
                if writer is None:
                    writer = csv.DictWriter(f, fieldnames=list(row))
                    writer.writeheader()
                writer.writerow(row)
                f.flush()
                if row['tick_ms'] <= last_tick or row['tick_ms']-last_tick > 2500:
                    raise RuntimeError('MCU reset, stall or sampling gap')
                last_tick = row['tick_ms']
                if row['seq'] != last_seq:
                    last_seq, seq_changed_at = row['seq'], row['tick_ms']
                if row['tick_ms']-seq_changed_at > 3000 or row['faults'] or row['temp_fail'] or not row['have_temp']:
                    raise RuntimeError('Temperature freshness/sensor/fault check failed')
                if not 23 <= row['vbat_v'] <= 25 or not 10 < row['temp_c'] < 42:
                    raise RuntimeError('Supply or temperature limit')
                if row['fan_count'] or row['duty_count'] > 500:
                    raise RuntimeError('Unexpected fan or heater PWM')
                if phase in ('baseline', 'cooldown') and (row['mode'] or row['duty_count']):
                    raise RuntimeError('Heater must be off for baseline/cooling')
                if phase == 'heat' and row['mode'] != 1:
                    raise RuntimeError('Unexpected heater mode')
                return row

            def progress(row, stats=None, force=False):
                nonlocal last_print
                if force or row['tick_ms']-last_print >= 10000:
                    last_print = row['tick_ms']
                    state = dict(row=row, window=stats)
                    (out / 'live_status.json').write_text(json.dumps(state, indent=2))
                    print('PROGRESS', json.dumps(state), flush=True)

            window = deque()
            while True:
                row = sample(.5)
                stats = window_stats(window, row)
                progress(row, stats)
                if stats['span_s'] >= 60 and stats['range_c'] <= .25:
                    summary['baseline'] = stats
                    baseline = stats['mean_c']
                    print('BASELINE', json.dumps(stats), flush=True)
                    break
                if row['phase_s'] > 900:
                    raise RuntimeError('No stable baseline within 15 minutes; no heat applied')

            model = json.loads((ROOT / 'data/stlink_20261022_115648/first_order_fit.json').read_text())
            gain = model['rise_at_one_percent_steady_c']/.01
            tau = model['tau_s']
            boost = .05
            boost_s = min(4, -tau*math.log(1-(40-baseline)/(gain*boost)))
            hold = max(0, min(.015, (40-baseline)/gain))
            summary['heat_plan'] = dict(boost_duty=boost, boost_s=boost_s, hold_duty=hold)
            phase = 'heat'
            link.command('MODE OPEN')
            time.sleep(.05)
            phase_start = link.sample()['tick_ms']
            link.command('DUTY 0.05')
            host_start = time.monotonic()
            prev_host = host_start
            switched = False
            integral = 0
            hold_window = deque()
            while True:
                now = time.monotonic()
                if not switched and now-host_start >= boost_s:
                    link.command(f'DUTY {hold:.6f}')
                    switched = True
                row = sample(.10)
                progress(row)
                dt, prev_host = now-prev_host, now
                if switched and row['phase_s'] > 7:
                    error = 40-row['temp_c']
                    integral = max(-.004, min(.004, integral+error*dt*.00005))
                    duty = max(0, min(.015, hold+.00035*error+integral))
                    link.command(f'DUTY {duty:.6f}')
                stats = window_stats(hold_window, row, 30)
                if stats['span_s'] >= 30 and stats['min_c'] >= 39.5 and stats['max_c'] <= 40.5 and abs(row['temp_c']-40) <= .125:
                    summary['heat_hold'] = stats
                    summary['temperature_before_off_c'] = row['temp_c']
                    break
                if row['phase_s'] > 180:
                    raise RuntimeError('40 C hold did not stabilize within 180 seconds')

            off_tick_before = row['tick_ms']
            link.command('MODE IDLE')
            time.sleep(.05)
            off = link.sample()
            if off['mode'] or off['duty_count']:
                raise RuntimeError('Heater-off verification failed')
            summary['off_event'] = {'tick_before_ms': off_tick_before, 'verified': off,
                                    'timing_bracket_s': (off['tick_ms']-off_tick_before)/1000}
            phase = 'cooldown'
            phase_start = off['tick_ms']
            print('HEATER_OFF', json.dumps(summary['off_event']), flush=True)
            window = deque()
            first_near = None
            while True:
                row = sample(.5)
                stats = window_stats(window, row)
                progress(row, stats)
                near = abs(row['temp_c']-baseline) <= .25
                if near and first_near is None:
                    first_near = row['phase_s']
                    summary['first_baseline_band_entry_s'] = first_near
                    print('FIRST_BASELINE_BAND_ENTRY', first_near, flush=True)
                stable = stats['span_s'] >= 60 and stats['range_c'] <= .25
                if stable and 'first_stable_window' not in summary:
                    summary['first_stable_window'] = dict(confirmed_after_off_s=row['phase_s'], **stats)
                in_baseline_band = stats['min_c'] >= baseline-.25 and stats['max_c'] <= baseline+.25
                if stable and in_baseline_band:
                    summary['status'] = 'completed'
                    summary['cooldown'] = dict(confirmed_after_off_s=row['phase_s'],
                        stable_window_start_after_off_s=(stats['start_tick_ms']-phase_start)/1000,
                        baseline_mean_difference_c=stats['mean_c']-baseline, **stats)
                    summary['last_sample'] = row
                    progress(row, stats, True)
                    break
                if row['phase_s'] > 1800:
                    summary['status'] = 'cooldown_timeout'
                    summary['last_sample'] = row
                    summary['last_window'] = stats
                    break
    except Exception as e:
        summary['status'] = 'error'
        summary['error'] = str(e)
        raise
    finally:
        (out / 'summary.json').write_text(json.dumps(summary, indent=2))
        print('SUMMARY', json.dumps(summary), flush=True)
        print('SAVED', str(out), flush=True)


if __name__ == '__main__':
    run()
