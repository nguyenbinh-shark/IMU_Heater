"""Read-only hardware observation; never connects to a debug server or board."""
import base64
import collections
import csv
import ctypes
from ctypes import wintypes
import datetime as dt
import json
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def handle_alive(pid):
    if not pid:
        return False
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x100000 | 0x1000, False, pid)
    if not handle:
        return False
    try:
        return kernel.WaitForSingleObject(handle, 0) == 258
    finally:
        kernel.CloseHandle(handle)


def tail(path, count=65536):
    with path.open('rb') as stream:
        stream.seek(max(0, path.stat().st_size - count))
        return stream.read().decode('utf-8', errors='replace')


def debug_row(path):
    chunks = []
    for line in tail(path).splitlines():
        tokens = re.findall(r'0x([0-9a-fA-F]+)', line)
        if len(tokens) > 10 and all(int(x, 16) <= 255 for x in tokens):
            chunks.append(bytes(int(x, 16) for x in tokens))
    rows = re.findall(r'(?:^|\n)(G,(?:-?\d+,){11}-?\d+)\r?\n',
                      b''.join(chunks).decode('ascii', errors='ignore'))
    return rows[-1] if rows else None


def main():
    pointer = ROOT / 'tmp/current_hac_live_pilot.json'
    current = json.loads(pointer.read_text(encoding='utf-8'))
    out = Path(current['out'])
    state = json.loads((out / 'state.json').read_text())
    quality_path = out / 'live_quality.json'
    quality = json.loads(quality_path.read_text()) if quality_path.exists() else {}
    now = dt.datetime.now().astimezone()
    script = 'Get-CimInstance Win32_Process | Select-Object ProcessId,Name,CommandLine | ConvertTo-Json -Compress'
    encoded = base64.b64encode(script.encode('utf-16le')).decode()
    result = subprocess.run(['powershell', '-NoProfile', '-EncodedCommand', encoded],
                            capture_output=True, text=True, timeout=20,
                            creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    processes = json.loads(result.stdout)
    owner = next((p for p in processes if p['ProcessId'] == current.get('supervisor_pid')), None)
    command = (owner or {}).get('CommandLine') or ''
    identity = bool(owner and owner['Name'].lower() == 'python.exe'
                    and str(out).lower() in command.lower()
                    and 'hac_direct_parameter_pilot.py' in command)
    alive = identity and handle_alive(current.get('supervisor_pid'))
    report = {
        'checked_at': now.isoformat(), 'out': str(out), 'state': state['status'],
        'stage': state.get('stage'), 'owner_identity_verified': identity,
        'owner_handle_alive': alive, 'child_handle_alive': handle_alive(state.get('pid')),
        'quality_watcher_handle_alive': handle_alive(current.get('quality_watcher', {}).get('pid')),
        'recorded_trials': quality.get('recorded_trials', 0),
        'quality_passed_trials': quality.get('quality_passed_trials', 0),
        'quality_failed_trials': quality.get('quality_failed_trials', 0),
        'quality_failures': [r for r in quality.get('results', []) if not r['quality_passed']],
        'quality_age_s': (now - dt.datetime.fromisoformat(quality['checked_at'])).total_seconds()
                         if quality.get('checked_at') else None,
    }
    candidates = []
    for path in out.glob('rest_before_*_live.csv'):
        with path.open(encoding='utf-8') as stream:
            rows = list(csv.DictReader(stream))
        if rows:
            last = rows[-1]
            candidates.append((dt.datetime.fromisoformat(last['host_time']).timestamp(), {
                'host_time': last['host_time'], 'device_t_s': float(last['t_s']),
                **{k: float(last[k]) for k in ['imu_c', 'mcu_c', 'vbat', 'duty_cnt', 'fan_pm', 'mode', 'faults']},
                'source': str(path), 'source_kind': 'live CSV',
            }))
            if state.get('stage') == path.name.removesuffix('_live.csv'):
                report['rest_minutes'] = (float(last['t_s']) - float(rows[0]['t_s'])) / 60
                log = out / (state['stage'] + '.log')
                events = [json.loads(line) for line in tail(log).splitlines()
                          if line.startswith('{')]
                report['last_rest_event'] = events[-1] if events else None
                report['rest_SWD_errors'] = log.read_text(encoding='utf-8', errors='replace').count('[board] E,HOST_SWD,')
    # The owning debugger already logs its byte-read responses. Decode those
    # saved bytes to observe cooldown without starting another SWD connection.
    logs = list(out.glob('*openocd*.log*'))
    if logs:
        path = max(logs, key=lambda p: p.stat().st_mtime)
        first = debug_row(path)
        time.sleep(.35)
        second = debug_row(path)
        advancing = bool(first and second and int(second.split(',')[1]) > int(first.split(',')[1]))
        report['debug_telemetry_advancing_between_reads'] = advancing
        if advancing:
            values = list(map(int, second.split(',')[1:]))
            candidates.append((dt.datetime.now().astimezone().timestamp(), {
                'device_t_s': values[0] / 1000, 'imu_c': 23 + values[5] / 8,
                'vbat': values[6] / 1000, 'mcu_c': values[7] / 1000,
                **dict(zip(['duty_cnt', 'fan_pm', 'mode', 'faults'], values[8:])),
                'source': str(path), 'source_kind': 'passive decode of owning OpenOCD log',
                'raw_G': second,
            }))
    now = dt.datetime.now().astimezone()
    report['checked_at'] = now.isoformat()
    if candidates:
        timestamp, sample = max(candidates, key=lambda value: value[0])
        report['latest_telemetry'] = sample
        report['telemetry_age_s'] = now.timestamp() - timestamp
        report['fresh_telemetry'] = -2 <= report['telemetry_age_s'] <= 10
        report['current_heater_off_verified'] = report['fresh_telemetry'] and all(sample[k] == 0 for k in ['mode', 'duty_cnt', 'faults'])
        report['current_fan_off_verified'] = report['fresh_telemetry'] and sample['fan_pm'] == 0
    report['turn_classification'] = 'verified_wait' if alive else 'terminal_or_unverified_owner'
    (out / 'live_status_snapshot.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    # Keep volatile pointer fields tied to this observation time, including when
    # the physical output changes from idle to active closed-loop heating.
    current.update(
        last_checked=report['checked_at'], supervisor_alive=alive,
        active_owner_pid=current.get('supervisor_pid') if alive else None,
        active_child_pid=state.get('pid'),
        live_status_snapshot=str(out / 'live_status_snapshot.json'),
        latest_telemetry=report.get('latest_telemetry'),
        telemetry_age_s=report.get('telemetry_age_s'),
        current_heater_off_verified=report.get('current_heater_off_verified', False),
        current_fan_off_verified=report.get('current_fan_off_verified', False),
        completed_validation_runs=report['recorded_trials'],
        qualified_validation_runs=report['quality_passed_trials'],
    )
    pointer.write_text(json.dumps(current, indent=2), encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
