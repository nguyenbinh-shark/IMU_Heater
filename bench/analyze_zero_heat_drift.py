"""Summarize completed zero-duty diagnostic; no hardware access."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd


def summarize(session):
    results, hashes = [], {}
    for run in sorted(session.glob('*_r0')):
        meta = json.loads((run / 'meta.json').read_text(encoding='utf-8'))
        frames = {}
        for name in ('meta.json', 'G.csv', 'C.csv', 'events.csv'):
            path = run / name
            hashes[str(path.relative_to(session))] = hashlib.sha256(path.read_bytes()).hexdigest()
            if name in ('G.csv', 'C.csv'):
                frame = pd.read_csv(path)
                time = frame.t_ms / 1000 - meta['device_t0_s']
                frames[name] = frame.loc[(time >= 0) & (time <= meta['device_t1_s'] - meta['device_t0_s'])].copy()
                frames[name]['elapsed_s'] = time.loc[frames[name].index]
        g, c = frames['G.csv'], frames['C.csv']
        if g.empty or c.empty:
            raise ValueError(f'{run}: missing in-run telemetry')
        g['imu_c'] = 23 + g.traw / 8
        g['mcu_c'] = g.mcu_mC / 1000
        seconds = g.groupby(g.elapsed_s.astype(int))[['elapsed_s', 'imu_c', 'mcu_c']].mean()
        results.append({
            'run': run.name, 'status': meta['status'], 'mode': meta['mode'],
            'duration_s': meta['device_t1_s'] - meta['device_t0_s'],
            'g_samples': len(g), 'c_samples': len(c),
            'g_max_gap_s': float(g.elapsed_s.diff().max()),
            'c_max_gap_s': float(c.elapsed_s.diff().max()),
            'g_coverage_s': [float(g.elapsed_s.min()), float(g.elapsed_s.max())],
            'c_coverage_s': [float(c.elapsed_s.min()), float(c.elapsed_s.max())],
            'duty_max': int(max(g.duty_cnt.max(), c.duty_cnt.max())),
            'fan_max': int(g.fan_pm.max()), 'faults_max': int(g.faults.max()),
            'voltage_range_V': [float(g.vbat_mV.min()/1000), float(g.vbat_mV.max()/1000)],
            'observed_modes': sorted(int(v) for v in g['mode'].unique()),
            'first_120s_mean_C': g.loc[g.elapsed_s < 120, ['imu_c', 'mcu_c']].mean().to_dict(),
            'last_120s_mean_C': g.loc[g.elapsed_s > g.elapsed_s.max()-120, ['imu_c', 'mcu_c']].mean().to_dict(),
            'linear_slope_C_per_min': {col: float(np.polyfit(seconds.elapsed_s, seconds[col], 1)[0]*60) for col in ('imu_c', 'mcu_c')},
        })
    if len(results) != 3:
        raise ValueError('Expected exactly three completed diagnostic runs')
    return {'session': str(session.resolve()), 'runs': results, 'source_sha256': hashes,
            'interpretation_limit': 'Sequential unrandomized IDLE/OPEN0/IDLE diagnostic, without independent ambient thermometer. Slopes are descriptive, not proof of a mode effect or ambient drift. Not a controller comparison.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = summarize(args.session)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print(json.dumps(result['runs'], indent=2, ensure_ascii=False))
