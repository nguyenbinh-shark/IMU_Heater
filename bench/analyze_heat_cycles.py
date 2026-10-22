"""Check a completed heat_cycles run against raw CSVs and export plots.

Offline only: this program does not connect to the board or change raw data.
"""
import argparse
import bisect
import csv
import hashlib
import json
import statistics
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_csv(path):
    with path.open(newline='', encoding='utf-8') as source:
        raw = list(csv.DictReader(source))
    rows = [{key: value if key == 'phase' else float(value)
             for key, value in row.items()} for row in raw]
    return raw, rows


def distribution(values):
    return dict(min=min(values), median=statistics.median(values),
                mean=statistics.mean(values), max=max(values))


def validate_cycle(summary, rows, config):
    index = summary['cycle']
    label = f'Cycle {index}'
    require(summary['status'] == 'completed', f'{label}: incomplete')
    heat = [r for r in rows if r['phase'] in ('heat', 'hold')]
    cool = [r for r in rows if r['phase'] == 'cooldown']
    require(heat and cool, f'{label}: missing phases')
    hold_start = summary['heat']['hold_start_tick_ms']
    held = [r for r in heat if r['tick_ms'] >= hold_start]
    require(held and held[0]['tick_ms'] == hold_start, f'{label}: missing hold start')
    duration = (held[-1]['tick_ms'] - held[0]['tick_ms']) / 1000
    require(duration >= config['continuous_hold_s'], f'{label}: short hold')
    require(held[0]['temp_c'] >= config['hold_start_min_c'], f'{label}: early hold')
    require(all(abs(r['temp_c'] - config['setpoint_c']) <= config['hold_tolerance_c']
                for r in held), f'{label}: temperature left hold band')
    require(abs(duration-summary['heat']['continuous_hold_s']) < 1e-6,
            f'{label}: hold summary mismatch')
    require(all(r['mode'] == config.get('heat_mode', 1) for r in heat), f'{label}: wrong heat mode')
    require(all(r['mode'] == r['duty_count'] == 0 for r in cool),
            f'{label}: nonzero heater during cooldown')
    off = summary['off_event']['verified']
    require(off['mode'] == off['duty_count'] == 0, f'{label}: off not verified')
    require(all(abs((r['tick_ms']-off['tick_ms'])/1000-r['phase_s']) < 1e-6
                for r in cool), f'{label}: cooldown time mismatch')

    # Independently rebuild the earliest full 60-second window, including the
    # observation immediately at/before its left edge (same documented span).
    ticks = [r['tick_ms'] for r in cool]
    first_stable = first_accepted = None
    final_window = None
    baseline = summary['baseline_c']
    for end, row in enumerate(cool):
        start = max(0, bisect.bisect_right(ticks, row['tick_ms']-60000, 0, end+1)-1)
        values = [r['temp_c'] for r in cool[start:end+1]]
        span = (row['tick_ms']-ticks[start])/1000
        if span < config['stable_window_s'] or max(values)-min(values) > config['stable_range_c']:
            continue
        if first_stable is None:
            first_stable = row['phase_s']
        if (config.get('cooldown_acceptance') == 'stable_window_only'
                or (min(values) >= baseline-config['baseline_band_c']
                    and max(values) <= baseline+config['baseline_band_c'])):
            if first_accepted is None:
                first_accepted = row['phase_s']
            final_window = dict(start_s=(ticks[start]-off['tick_ms'])/1000,
                                mean_c=statistics.mean(values),
                                min_c=min(values), max_c=max(values), span_s=span)
    require(first_accepted is not None, f'{label}: no accepted cooldown window')
    require(abs(first_stable-summary['first_stable_window']['confirm_s']) < 1e-6,
            f'{label}: stable-window summary mismatch')
    require(abs(first_accepted-summary['cooldown']['confirm_s']) < 1e-6,
            f'{label}: cooldown summary mismatch')
    require(abs(first_accepted-cool[-1]['phase_s']) < 1e-6,
            f'{label}: cycle does not end at accepted window')
    require(abs(final_window['mean_c']-summary['cooldown']['mean_c']) < 1e-6,
            f'{label}: baseline mean mismatch')
    return dict(cycle=index, samples=len(rows), baseline_c=baseline,
                reach_hold_s=(hold_start-summary['heat']['start_tick_ms'])/1000,
                hold_s=duration, hold_min_c=min(r['temp_c'] for r in held),
                hold_max_c=max(r['temp_c'] for r in held),
                peak_c=max(r['temp_c'] for r in rows), off_temp_c=off['temp_c'],
                first_baseline_entry_s=summary.get('first_baseline_entry_s'),
                first_stable_confirm_s=first_stable,
                cooldown_confirm_s=first_accepted,
                final_stable_start_s=final_window['start_s'],
                final_stable_span_s=final_window['span_s'],
                final_mean_c=final_window['mean_c'],
                final_min_c=final_window['min_c'], final_max_c=final_window['max_c'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    args = parser.parse_args()
    out = args.run
    state = json.loads((out/'session.json').read_text(encoding='utf-8'))
    config = json.loads((out/'config.json').read_text(encoding='utf-8'))
    require(state['status'] == 'completed', 'Session is not completed')
    require(state['completed_cycles'] == state['requested_cycles'] == config['requested_cycles'],
            'Requested and completed cycle counts differ')
    raw, rows = read_csv(out/'samples.csv')
    require(rows, 'Empty CSV')
    require(all(0 < b['tick_ms']-a['tick_ms'] <= 2500 for a, b in zip(rows, rows[1:])),
            'MCU reset, nonmonotonic ticks or excessive sampling gap')
    require(all(r['faults'] == r['temp_fail'] == r['fan_count'] == 0 and r['have_temp'] == 1
                for r in rows), 'Fault, sensor or fan check failed')
    require(all(config['supply_min_v'] <= r['vbat_v'] <= config['supply_max_v']
                and 10 < r['temp_c'] < config['abort_temperature_c']
                and 0 <= r['duty_count'] <= 10000*config['boost_max_duty']
                for r in rows), 'Supply, temperature or PWM outside limits')
    if 'abort_mcu_temperature_c' in config:
        require(all(r['mcu_c'] < config['abort_mcu_temperature_c'] for r in rows),
                'MCU temperature outside configured limit')
    baseline_rows = [r for r in rows if r['cycle'] == 0]
    require(all(r['mode'] == r['duty_count'] == 0 for r in baseline_rows),
            'Initial baseline heater not off')
    results = []
    groups = {}
    previous_baseline = state['initial_baseline']['mean_c']
    for summary in state['cycles']:
        index = summary['cycle']
        cycle_path = out/f'cycle_{index:02d}'
        cycle_raw, cycle_rows = read_csv(cycle_path/'samples.csv')
        require(cycle_raw == [r for r in raw if int(r['cycle']) == index],
                f'Cycle {index}: individual CSV differs from master')
        require(json.loads((cycle_path/'summary.json').read_text()) == summary,
                f'Cycle {index}: summary differs from session')
        require(abs(summary['baseline_c']-previous_baseline) < 1e-6,
                f'Cycle {index}: baseline chain mismatch')
        results.append(validate_cycle(summary, cycle_rows, config))
        previous_baseline = summary['cooldown']['mean_c']
        groups[index] = cycle_rows
    require([r['cycle'] for r in results] == list(range(1, config['requested_cycles']+1)),
            'Missing, repeated or out-of-order cycles')
    require(len(rows) == len(baseline_rows)+sum(r['samples'] for r in results),
            'Unassigned CSV samples')
    final = json.loads((out/'final_off.json').read_text())
    require(final['mode'] == final['duty_count'] == final['fan_count'] == final['faults'] == 0,
            'Final outputs not verified off or final fault')
    require(not (out/'shutdown_error.txt').exists(), 'Shutdown error present')

    metrics = dict(validated=True, completed_cycles=len(results), csv_samples=len(rows),
                   recorded_duration_s=rows[-1]['session_s'],
                   reach_hold_s=distribution([r['reach_hold_s'] for r in results]),
                   continuous_hold_s=distribution([r['hold_s'] for r in results]),
                   cooldown_confirmation_s=distribution([r['cooldown_confirm_s'] for r in results]),
                   first_stable_confirmation_s=distribution([r['first_stable_confirm_s'] for r in results]),
                   initial_baseline_c=state['initial_baseline']['mean_c'],
                   final_baseline_c=results[-1]['final_mean_c'],
                   hold_min_c=min(r['hold_min_c'] for r in results),
                   hold_max_c=max(r['hold_max_c'] for r in results),
                   overall_peak_c=max(r['temp_c'] for r in rows),
                   vbat_min_v=min(r['vbat_v'] for r in rows),
                   vbat_max_v=max(r['vbat_v'] for r in rows),
                   max_sampling_gap_s=max(b['tick_ms']-a['tick_ms'] for a, b in zip(rows, rows[1:]))/1000,
                   heater_and_fan_final_off=True)
    (out/'metrics.json').write_text(json.dumps(metrics, indent=2), encoding='utf-8')
    with (out/'cycle_summary.csv').open('w', newline='', encoding='utf-8') as dest:
        writer = csv.DictWriter(dest, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)

    fig, axes = plt.subplots(2, 1, figsize=(14, 7), sharex=True,
                             gridspec_kw={'height_ratios': [3, 1]})
    minutes = [r['session_s']/60 for r in rows]
    axes[0].step(minutes, [r['temp_c'] for r in rows], where='post', color='#d35400',
                 linewidth=.9, label='BMI088 IMU')
    axes[0].plot(minutes, [r['mcu_c'] for r in rows], color='#777777', alpha=.35,
                 linewidth=.6, label='MCU internal temperature')
    axes[0].axhspan(39.5, 40.5, color='#e67e22', alpha=.13, label='40 +/- 0.5 C')
    for result, summary in zip(results, state['cycles']):
        x = (summary['heat']['start_tick_ms']-state['initial']['tick_ms'])/60000
        axes[0].annotate(str(result['cycle']), (x, 40.7), fontsize=8, ha='center')
        last = summary['last_sample']['session_s']/60
        axes[0].plot([x, last], [result['baseline_c']]*2, color='#238b45', linewidth=.8)
    axes[0].set_ylim(min(r['temp_c'] for r in rows)-.6, max(41.6, metrics['overall_peak_c']+.6))
    axes[0].set_ylabel('Temperature (C)')
    axes[0].set_title(f'{len(results)} measured cycles: 40 C, hold >=5 s, natural cooldown')
    axes[0].legend(loc='upper right', fontsize=8)
    axes[1].step(minutes, [r['duty_count']/100 for r in rows], where='post',
                 linewidth=.8, color='#2471a3')
    axes[1].set_ylabel('Heater duty (%)')
    axes[1].set_xlabel('Time from first measurement (minutes)')
    for ax in axes:
        ax.grid(alpha=.2)
    fig.tight_layout()
    fig.savefig(out/'temperature_all_cycles.png', dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    colors = plt.colormaps['viridis']
    for position, result in enumerate(results):
        color = colors(position/max(1, len(results)-1))
        cycle_rows = groups[result['cycle']]
        heat = [r for r in cycle_rows if r['phase'] in ('heat', 'hold')]
        cool = [r for r in cycle_rows if r['phase'] == 'cooldown']
        axes[0].step([r['phase_s'] for r in heat], [r['temp_c'] for r in heat],
                     where='post', color=color, alpha=.8, linewidth=.8)
        axes[1].step([r['phase_s'] for r in cool], [r['temp_c'] for r in cool],
                     where='post', color=color, alpha=.8, linewidth=.8)
    axes[0].axhspan(39.5, 40.5, color='#e67e22', alpha=.12)
    axes[0].set(title='Heating + continuous hold', xlabel='Time from heating start (s)',
                ylabel='IMU temperature (C)')
    axes[1].set(title='Natural cooling; fan and heater off', xlabel='Time after heater off (s)',
                ylabel='IMU temperature (C)')
    indices = [r['cycle'] for r in results]
    axes[2].bar(indices, [r['cooldown_confirm_s'] for r in results], color='#2471a3',
                label='Cooldown confirmation')
    axes[2].scatter(indices, [r['final_stable_start_s'] for r in results], color='#f39c12',
                    s=16, label='Start of accepted 60 s window', zorder=3)
    axes[2].set(title='Time to accepted idle baseline', xlabel='Cycle', ylabel='Time (s)',
                xticks=indices[::2])
    axes[2].legend(fontsize=7)
    for ax in axes:
        ax.grid(alpha=.2)
    fig.tight_layout()
    fig.savefig(out/'cycle_comparison.png', dpi=160)
    plt.close(fig)
    files = sorted(path for path in out.rglob('*') if path.is_file()
                   and path.name not in ('SHA256SUMS.txt', 'STOP'))
    (out/'SHA256SUMS.txt').write_text(''.join(
        f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(out).as_posix()}\n'
        for path in files), encoding='utf-8')
    print(json.dumps(metrics, indent=2))


if __name__ == '__main__':
    main()
