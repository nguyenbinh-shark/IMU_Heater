# IMU heater simulation results

Plant parameters identified on the board: `../data/identified/20261022_231653/identified_params.json`.

Tuning scenarios: cold_start_25, battery_sag, airflow. Test-only scenarios: cold_start_15, cold_start_30, ambient_drop, cold_low_battery.

No fast start: every controller starts from u = 0.

Calibration gate: 10 readings (12.8 s) within ±0.5 K of the setpoint and within 0.125 K of each other.

## Nominal plant

### cold_start_25

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.292 | 0.556 | — | 0.036 | — | — | 8 |
| PI | 8.64 | 0.0874 | 0.0513 | 0.0522 | — | 0.0373 | 20.5 | 2.77 | 0.136 |
| PI+FF | 7.68 | 0.0861 | 0.0507 | 0.0517 | — | 0.0373 | 24.3 | 1.11 | 0.134 |
| Fuzzy | 58.9 | 0 | -0.0798 | 0.0839 | — | 0.0359 | 71.7 | 1.17 | 0.12 |
| Fuzzy+FF | 38.1 | 0 | -0.0775 | 0.0812 | — | 0.0363 | 56.3 | 0.0201 | 0.1 |
| HAC | 45.4 | 0 | -0.0699 | 0.0757 | — | 0.0362 | 58.9 | 1.22 | 0.144 |
| HAC+FF | 42.2 | 0 | -0.0648 | 0.0708 | — | 0.036 | 70.4 | 0.282 | 0.133 |

### battery_sag

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 600 | 2.1 | -0.342 | 0.676 | 1.06 | 0.0596 | 1.47e+03 | — | 9.56 |
| PI | 7.04 | 0.086 | 0.0517 | 0.0533 | 0.478 | 0.062 | 23 | 1.85 | 0.163 |
| PI+FF | 7.68 | 0.0861 | 0.0488 | 0.0512 | 0.0712 | 0.0621 | 24.3 | 1.11 | 0.16 |
| Fuzzy | 57.3 | 0 | -0.0757 | 0.0801 | 0.645 | 0.0602 | 78.1 | 0.545 | 0.123 |
| Fuzzy+FF | 38.1 | 0 | -0.0692 | 0.0731 | 0.127 | 0.0607 | 56.3 | 0.0201 | 0.106 |
| HAC | 44.2 | 0.00767 | -0.0653 | 0.0719 | 0.645 | 0.0605 | 64 | 0.93 | 0.143 |
| HAC+FF | 42.2 | 0 | -0.0596 | 0.0657 | 0.126 | 0.0605 | 70.4 | 0.282 | 0.134 |

### airflow

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.341 | 0.68 | 1.94 | 0.0828 | — | — | 9.6 |
| PI | 8.64 | 0.0874 | 0.0519 | 0.0538 | 1.17 | 0.086 | 20.5 | 2.68 | 0.178 |
| PI+FF | 7.68 | 0.0861 | 0.0488 | 0.0512 | 1.12 | 0.086 | 24.3 | 1.07 | 0.16 |
| Fuzzy | 58.9 | 0 | -0.0713 | 0.0759 | 1.36 | 0.0845 | 71.7 | 1.04 | 0.128 |
| Fuzzy+FF | 38.1 | 0 | -0.0692 | 0.0731 | 1.5 | 0.0848 | 56.3 | 0.3 | 0.106 |
| HAC | 45.4 | 0 | -0.0598 | 0.0661 | 1.35 | 0.0847 | 58.9 | 1.11 | 0.144 |
| HAC+FF | 42.2 | 0 | -0.0596 | 0.0657 | 1.68 | 0.0844 | 70.4 | 0.626 | 0.134 |

### cold_start_15

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 899 | 0.983 | -0.592 | 1.13 | — | 0.0666 | — | — | 16.2 |
| PI | 15.7 | 0.0961 | 0.0518 | 0.0531 | — | 0.0691 | 26.9 | 3.21 | 0.156 |
| PI+FF | 13.8 | 0.096 | 0.0517 | 0.053 | — | 0.0691 | 26.9 | 1.85 | 0.153 |
| Fuzzy | 86.1 | 0.0874 | 0.0172 | 0.0364 | — | 0.0663 | 102 | 1.5 | 0.0266 |
| Fuzzy+FF | 51.2 | 0.0837 | -0.0431 | 0.0627 | — | 0.0675 | 69.1 | 0.561 | 0.0611 |
| HAC | 64 | 0.0831 | -0.0661 | 0.0721 | — | 0.067 | 80.6 | 0.712 | 0.145 |
| HAC+FF | 66.9 | 0.0812 | -0.0645 | 0.0701 | — | 0.0663 | 79.4 | 1.58 | 0.137 |

### cold_start_30

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 738 | 2.6 | -0.138 | 0.279 | — | 0.0206 | — | — | 3.98 |
| PI | 6.72 | 0.0896 | 0.0505 | 0.0513 | — | 0.0213 | 19.2 | 1.78 | 0.123 |
| PI+FF | 5.76 | 0.125 | 0.0487 | 0.0498 | — | 0.0213 | 21.8 | 0.719 | 0.116 |
| Fuzzy | 43.2 | 0 | -0.0803 | 0.0846 | — | 0.0204 | 61.4 | 0.417 | 0.116 |
| Fuzzy+FF | 29.1 | 0 | -0.0782 | 0.0818 | — | 0.0206 | 47.4 | 0.177 | 0.102 |
| HAC | 36.8 | 0.00139 | -0.0683 | 0.0742 | — | 0.0206 | 53.8 | 0.306 | 0.143 |
| HAC+FF | 30.1 | 0 | -0.0677 | 0.0737 | — | 0.0205 | 42.2 | 1.84 | 0.134 |

### ambient_drop

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.341 | 0.68 | 1.77 | 0.0842 | — | — | 9.6 |
| PI | 8.64 | 0.0874 | 0.0519 | 0.0538 | 0.0844 | 0.0866 | 20.5 | 2.76 | 0.178 |
| PI+FF | 7.68 | 0.0861 | 0.0488 | 0.0512 | 0.0838 | 0.0866 | 24.3 | 1.09 | 0.16 |
| Fuzzy | 58.9 | 0 | -0.0713 | 0.0759 | 0.166 | 0.0852 | 71.7 | 1.13 | 0.128 |
| Fuzzy+FF | 38.1 | 0 | -0.0692 | 0.0731 | 0.178 | 0.0856 | 56.3 | 0.0317 | 0.106 |
| HAC | 45.4 | 0 | -0.0598 | 0.0661 | 0.156 | 0.0856 | 58.9 | 1.2 | 0.144 |
| HAC+FF | 42.2 | 0 | -0.0596 | 0.0657 | 0.142 | 0.0854 | 70.4 | 0.309 | 0.134 |

### cold_low_battery

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0 | -0.958 | 0.98 | — | 0.0653 | — | — | 4.6 |
| PI | 28.2 | 0.0953 | 0.0537 | 0.0548 | — | 0.0689 | 46.1 | 1.36 | 0.166 |
| PI+FF | 13.8 | 0.096 | 0.0517 | 0.053 | — | 0.0691 | 26.9 | 1.85 | 0.153 |
| Fuzzy | 89.3 | 0.0813 | 0.0256 | 0.0339 | — | 0.0661 | 108 | 0.896 | 0.0325 |
| Fuzzy+FF | 51.2 | 0.0837 | -0.0431 | 0.0627 | — | 0.0675 | 69.1 | 0.561 | 0.0611 |
| HAC | 68.2 | 0.091 | -0.0617 | 0.0656 | — | 0.0667 | 87 | 0.826 | 0.138 |
| HAC+FF | 66.9 | 0.0812 | -0.0645 | 0.0701 | — | 0.0663 | 79.4 | 1.58 | 0.137 |

## Monte Carlo: 30 plants, every parameter ±20 %, random sensor phase

Pooled over all scenarios. `settled` = share of runs that entered and stayed in ±0.5 K; `ready` = share that passed the calibration gate. Yaw drift is averaged only over the runs (plant, scenario) where every config has a value, so no config skips the hard cases.

| config | settled | settle_s median | ready | ready_s median | ss_rms_K mean | ss_rms_K p95 | dist_max_K p95 | yaw_drift_deg mean | yaw_drift_deg p95 | u_tv_per_min mean |
|---|---|---|---|---|---|---|---|---|---|---|
| Vendor | 49% | 600 | 14% | 936 | 0.72 | 1.25 | 2.16 | 0.64 | 1.6 | 8.91 |
| PI | 100% | 9.76 | 100% | 26.2 | 0.053 | 0.0566 | 1.32 | 0.753 | 1.77 | 0.149 |
| PI+FF | 100% | 9.92 | 100% | 25.6 | 0.0516 | 0.0548 | 1.29 | 0.928 | 1.58 | 0.147 |
| Fuzzy | 100% | 57.6 | 100% | 75.8 | 0.053 | 0.0916 | 1.53 | 0.851 | 1.23 | 0.0615 |
| Fuzzy+FF | 100% | 37.4 | 100% | 56.3 | 0.0638 | 0.087 | 1.67 | 1.02 | 2.37 | 0.0707 |
| HAC | 100% | 44.5 | 100% | 62.7 | 0.0707 | 0.0809 | 1.65 | 0.936 | 1.39 | 0.14 |
| HAC+FF | 100% | 43.8 | 100% | 62.1 | 0.0701 | 0.0779 | 1.84 | 0.984 | 1.96 | 0.135 |

Yaw drift over 15 of 210 (plant, scenario) runs.

## Controller update cost (Python, indicative only)

Python timings do not transfer to the STM32; measure the C port with the DWT cycle counter.

| controller | µs per update |
|---|---|
| Vendor | 1.1 |
| PI | 1.0 |
| Fuzzy | 26.1 |
| HAC | 10.7 |
