"""Validate and plot a completed cooldown_trial.py run (no hardware access)."""
import argparse
import csv
import json
from collections import deque
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from cooldown_trial import window_stats


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('run', type=Path)
    args = parser.parse_args()
    out = args.run
    summary = json.loads((out / 'summary.json').read_text())
    assert summary['status'] == 'completed', summary['status']
    raw = list(csv.DictReader((out / 'samples.csv').open()))
    rows = [{k: (v if k == 'phase' else float(v)) for k, v in r.items()} for r in raw]
    cool = [r for r in rows if r['phase'] == 'cooldown']
    assert all(r['faults'] == 0 and r['temp_fail'] == 0 and r['fan_count'] == 0 for r in rows)
    assert all(r['mode'] == 0 and r['duty_count'] == 0 for r in cool)
    final = json.loads((out / 'final_off.json').read_text())
    assert final['mode'] == final['duty_count'] == final['fan_count'] == 0
    baseline = summary['baseline']['mean_c']
    window = deque()
    first_stable = None
    first_matching = None
    for row in cool:
        stats = window_stats(window, row)
        if stats['span_s'] >= 60 and stats['range_c'] <= .25:
            if first_stable is None:
                first_stable = row['phase_s']
            if stats['min_c'] >= baseline-.25 and stats['max_c'] <= baseline+.25 and first_matching is None:
                first_matching = row['phase_s']
    assert abs(first_stable-summary['first_stable_window']['confirmed_after_off_s']) < .001
    assert abs(first_matching-summary['cooldown']['confirmed_after_off_s']) < .001
    metrics = {'first_below_threshold_s': {
        str(target): next((r['phase_s'] for r in cool if r['temp_c'] <= target), None)
        for target in [39, 38, 37, 36, 35, 34.5, 34]},
        'first_stable_confirmation_s': first_stable,
        'first_stable_window_start_s': first_stable-summary['first_stable_window']['span_s'],
        'near_baseline_stable_confirmation_s': first_matching,
        'csv_samples': len(rows), 'cooldown_samples': len(cool),
        'cooldown_mcu_min_c': min(r['mcu_c'] for r in cool),
        'cooldown_mcu_max_c': max(r['mcu_c'] for r in cool),
        'vbat_min_v': min(r['vbat_v'] for r in rows),
        'vbat_max_v': max(r['vbat_v'] for r in rows)}
    (out / 'metrics.json').write_text(json.dumps(metrics, indent=2))
    t = [r['phase_s'] for r in cool]
    y = [r['temp_c'] for r in cool]
    first = summary['first_stable_window']
    last = summary['cooldown']
    fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    for ax in axes:
        ax.step([0]+t, [summary['temperature_before_off_c']]+y, where='post',
                color='#d35400', label='BMI088 temperature')
        ax.axhspan(baseline-.25, baseline+.25, color='#2ca02c', alpha=.13,
                   label=f'Idle baseline {baseline:.2f} C +/- 0.25 C')
        ax.axhline(baseline, color='#2ca02c', ls='--', lw=1)
        ax.axvspan(first_stable-first['span_s'], first_stable, alpha=.10,
                   color='#2471a3', label='First stable 60 s window')
        ax.axvspan(last['stable_window_start_after_off_s'], first_matching, alpha=.08,
                   color='#7d3c98', label='Stable 60 s window within baseline band')
        ax.axvline(first_stable, color='#2471a3', ls='--', lw=1)
        ax.axvline(first_matching, color='#7d3c98', ls='--', lw=1)
        ax.set_ylabel('Temperature (C)')
        ax.grid(alpha=.25)
    axes[0].set_title('Natural cooldown from 40 C; heater and fan off, board powered at ~24 V')
    axes[0].legend(fontsize=8)
    axes[1].set_ylim(baseline-.35, baseline+.8)
    axes[1].set_title(f'Near-baseline detail: stability confirmed at {first_stable:.1f} s; stricter check at {first_matching:.1f} s')
    axes[1].set_xlabel('Time after heater-off verification (s)')
    fig.tight_layout()
    fig.savefig(out / 'cooldown_response.png', dpi=160)
    print(json.dumps(metrics, indent=2))


if __name__ == '__main__':
    main()
