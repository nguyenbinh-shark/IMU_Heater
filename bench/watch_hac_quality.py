"""Audit completed hardware trials while their owning campaign runs.

Reads saved data only. Never opens ST-Link or sends board commands. Performance
comparisons and the final root review remain separate from this quality check.
"""
import argparse
import ctypes
from ctypes import wintypes
import datetime as dt
import hashlib
import json
from pathlib import Path
import time

import pandas as pd

from review_hac_session import check_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--campaign', type=Path, required=True)
    parser.add_argument('--pid', type=int, required=True)
    parser.add_argument('--interval', type=float, default=15)
    parser.add_argument('--once', action='store_true', help='one quality scan; incomplete is not complete')
    args = parser.parse_args()
    if args.interval < 1:
        parser.error('interval must be at least one second')
    campaign = args.campaign.resolve()
    plan_file = campaign / 'validation_plan.json'
    plan_bytes = plan_file.read_bytes()
    plan = json.loads(plan_bytes)
    watcher_sha256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    expected_count = len(plan['runs']) * plan['repeats']
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x100000 | 0x1000, False, args.pid)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    # Keep the original process handle: a later reuse of its PID cannot make a
    # terminated campaign appear alive.
    results = {}
    try:
        while True:
            wait = kernel.WaitForSingleObject(handle, 0)
            if wait not in (0, 258):
                raise ctypes.WinError(ctypes.get_last_error())
            alive = wait == 258
            if plan_file.read_bytes() != plan_bytes:
                raise RuntimeError('frozen validation plan changed')
            sessions = sorted(campaign.glob('*_E5_directSQM_validation/session.json'))
            if len(sessions) > 1:
                raise RuntimeError('ambiguous validation sessions')
            for session_file in sessions:
                info = json.loads(session_file.read_text())
                if info.get('fake') is not False or info.get('transport') != 'stlink':
                    raise RuntimeError('expected explicit measured ST-Link session')
                if info['plan'] != plan:
                    raise RuntimeError('saved session plan differs')
                for meta_path in sorted(session_file.parent.glob('*/meta.json')):
                    key = str(meta_path.parent)
                    if key in results:
                        continue
                    result = {'trial': key, 'quality_passed': False}
                    try:
                        meta = json.loads(meta_path.read_text())
                        if meta.get('status') != 'ok' or meta.get('precondition_met') is not True:
                            raise RuntimeError('trial status or thermal precondition failed')
                        configured = next(r for r in plan['runs'] if r['id'] == meta['run']['id'])
                        if meta['run'] != configured:
                            raise RuntimeError('trial configuration differs from frozen plan')
                        extra, _ = check_rows(
                            pd.read_csv(meta_path.parent / 'G.csv'),
                            pd.read_csv(meta_path.parent / 'C.csv'),
                            configured, meta, plan['host_limits'])
                        result.update(quality_passed=True, checks=extra)
                    except Exception as exc:
                        if isinstance(exc, json.JSONDecodeError) and alive:
                            # The runner writes metadata at trial completion;
                            # defer a read that overlaps that short file write.
                            continue
                        result['error'] = repr(exc)
                    results[key] = result
                    print(json.dumps(result), flush=True)
            passed = sum(r['quality_passed'] for r in results.values())
            report = {
                'checked_at': dt.datetime.now().astimezone().isoformat(),
                'owner_pid': args.pid, 'owner_handle_alive': alive,
                'expected_trials': expected_count, 'recorded_trials': len(results),
                'quality_passed_trials': passed,
                'quality_failed_trials': len(results) - passed,
                'all_expected_trials_quality_passed': len(results) == expected_count == passed,
                'results': list(results.values()),
                'plan_sha256': hashlib.sha256(plan_bytes).hexdigest(),
                'watcher_sha256': watcher_sha256,
                'scope': 'Completed-trial data quality only; final root review still required',
            }
            target = campaign / 'live_quality.json'
            temporary = target.with_suffix('.tmp')
            temporary.write_text(json.dumps(report, indent=2), encoding='utf-8')
            temporary.replace(target)
            if args.once:
                return 1 if report['quality_failed_trials'] else 0
            if not alive:
                return 0 if report['all_expected_trials_quality_passed'] else 1
            time.sleep(args.interval)
    finally:
        kernel.CloseHandle(handle)


if __name__ == '__main__':
    raise SystemExit(main())
