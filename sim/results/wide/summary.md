# IMU heater simulation results

Plant parameters identified on the board: `../data/identified/20261022_231653/identified_params.json`.

Tuning scenarios: cold_start_25, battery_sag, airflow. Test-only scenarios: cold_start_15, cold_start_30, ambient_drop, cold_low_battery.

No fast start: every controller starts from u = 0.

Calibration gate: 10 readings (12.8 s) within ±0.5 K of the setpoint and within 0.125 K of each other.

Tuning cost: normalised ITAE + overshoot counted above setpoint + 0 K.

## Nominal plant

### cold_start_25

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.292 | 0.556 | — | 0.036 | — | — | 8 |
| PI | 8.96 | 0.0858 | 0.052 | 0.0529 | — | 0.0373 | 21.8 | 2.27 | 0.134 |
| PI+FF | 7.68 | 0.0861 | 0.0504 | 0.0514 | — | 0.0373 | 23 | 1.19 | 0.13 |
| Fuzzy | 41.9 | 0 | -0.0716 | 0.0776 | — | 0.0366 | 61.4 | 0.163 | 0.134 |
| Fuzzy+FF | 46.7 | 0.00075 | -0.0613 | 0.0679 | — | 0.0363 | 69.1 | 0.0668 | 0.135 |
| HAC | 51.8 | 0.000328 | -0.075 | 0.0819 | — | 0.0363 | 65.3 | 1.41 | 0.157 |
| HAC+FF | 32.3 | 0 | -0.0652 | 0.072 | — | 0.0366 | 47.4 | 0.714 | 0.147 |

### battery_sag

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 600 | 2.1 | -0.342 | 0.676 | 1.06 | 0.0596 | 1.47e+03 | — | 9.56 |
| PI | 7.36 | 0.0842 | 0.0516 | 0.0531 | 0.502 | 0.062 | 23 | 1.73 | 0.15 |
| PI+FF | 7.68 | 0.0861 | 0.0493 | 0.0516 | 0.0704 | 0.0621 | 23 | 1.19 | 0.167 |
| Fuzzy | 40.6 | 0 | -0.0651 | 0.0719 | 0.642 | 0.0609 | 69.1 | 0.332 | 0.133 |
| Fuzzy+FF | 46.7 | 0.00075 | -0.0576 | 0.0641 | 0.123 | 0.0608 | 69.1 | 0.0668 | 0.135 |
| HAC | 50.6 | 0 | -0.0677 | 0.0751 | 0.666 | 0.0606 | 64 | 1.24 | 0.16 |
| HAC+FF | 32.3 | 0 | -0.0608 | 0.068 | 0.133 | 0.061 | 47.4 | 0.714 | 0.142 |

### airflow

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.341 | 0.68 | 1.94 | 0.0828 | — | — | 9.6 |
| PI | 8.96 | 0.0858 | 0.0515 | 0.0534 | 1.19 | 0.086 | 21.8 | 2.19 | 0.153 |
| PI+FF | 7.68 | 0.0861 | 0.0493 | 0.0516 | 1.13 | 0.086 | 23 | 1.15 | 0.167 |
| Fuzzy | 41.9 | 0 | -0.0625 | 0.0683 | 1.38 | 0.0851 | 61.4 | 0.153 | 0.137 |
| Fuzzy+FF | 46.7 | 0.00075 | -0.0576 | 0.0641 | 1.55 | 0.0847 | 69.1 | 0.427 | 0.135 |
| HAC | 51.8 | 0.000328 | -0.0639 | 0.0712 | 1.34 | 0.0847 | 65.3 | 1.26 | 0.162 |
| HAC+FF | 32.3 | 0 | -0.0608 | 0.068 | 1.84 | 0.085 | 47.4 | 0.661 | 0.142 |

### cold_start_15

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 899 | 0.983 | -0.592 | 1.13 | — | 0.0666 | — | — | 16.2 |
| PI | 16 | 0.0982 | 0.0524 | 0.0535 | — | 0.0691 | 29.4 | 2.33 | 0.145 |
| PI+FF | 13.8 | 0.0965 | 0.0514 | 0.0526 | — | 0.0691 | 26.9 | 1.7 | 0.157 |
| Fuzzy | 58.2 | 0.0815 | -0.0707 | 0.0765 | — | 0.0683 | 85.8 | 0.109 | 0.134 |
| Fuzzy+FF | 68.8 | 0.0808 | -0.0638 | 0.0696 | — | 0.067 | 90.9 | 0.362 | 0.139 |
| HAC | 67.8 | 0.079 | -0.0699 | 0.0767 | — | 0.0673 | 84.5 | 1.71 | 0.162 |
| HAC+FF | 42.6 | 0.0832 | -0.0648 | 0.0718 | — | 0.068 | 57.6 | 0.65 | 0.144 |

### cold_start_30

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 738 | 2.6 | -0.138 | 0.279 | — | 0.0206 | — | — | 3.98 |
| PI | 7.36 | 0.0892 | 0.0518 | 0.0525 | — | 0.0213 | 20.5 | 1.52 | 0.12 |
| PI+FF | 5.76 | 0.143 | 0.0493 | 0.0504 | — | 0.0213 | 23 | 0.884 | 0.114 |
| Fuzzy | 39.4 | 0.00147 | -0.0712 | 0.077 | — | 0.0207 | 67.8 | 0.256 | 0.136 |
| Fuzzy+FF | 35.5 | 0 | -0.0636 | 0.0699 | — | 0.0206 | 52.5 | 0.575 | 0.136 |
| HAC | 42.2 | 0.00535 | -0.0753 | 0.0822 | — | 0.0206 | 52.5 | 2.15 | 0.156 |
| HAC+FF | 27.8 | 0.0049 | -0.0652 | 0.0729 | — | 0.0207 | 44.8 | 0.566 | 0.143 |

### ambient_drop

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.341 | 0.68 | 1.77 | 0.0842 | — | — | 9.6 |
| PI | 8.96 | 0.0858 | 0.0515 | 0.0534 | 0.0863 | 0.0866 | 21.8 | 2.26 | 0.153 |
| PI+FF | 7.68 | 0.0861 | 0.0493 | 0.0516 | 0.0831 | 0.0866 | 23 | 1.18 | 0.167 |
| Fuzzy | 41.9 | 0 | -0.0625 | 0.0683 | 0.152 | 0.086 | 61.4 | 0.155 | 0.137 |
| Fuzzy+FF | 46.7 | 0.00075 | -0.0576 | 0.0641 | 0.138 | 0.0857 | 69.1 | 0.093 | 0.135 |
| HAC | 51.8 | 0.000328 | -0.0639 | 0.0712 | 0.166 | 0.0856 | 65.3 | 1.38 | 0.162 |
| HAC+FF | 32.3 | 0 | -0.0608 | 0.068 | 0.153 | 0.0859 | 47.4 | 0.697 | 0.142 |

### cold_low_battery

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0 | -0.958 | 0.98 | — | 0.0653 | — | — | 4.6 |
| PI | 27.2 | 0.0919 | 0.0547 | 0.0555 | — | 0.0689 | 44.8 | 1.37 | 0.164 |
| PI+FF | 13.8 | 0.0965 | 0.0514 | 0.0526 | — | 0.0691 | 26.9 | 1.7 | 0.157 |
| Fuzzy | 36.5 | 0.0875 | -0.0502 | 0.0632 | — | 0.0684 | 49.9 | 1.34 | 0.105 |
| Fuzzy+FF | 68.8 | 0.0808 | -0.0638 | 0.0696 | — | 0.067 | 90.9 | 0.362 | 0.139 |
| HAC | 72 | 0.0842 | -0.0403 | 0.0587 | — | 0.0672 | 87 | 1.91 | 0.0995 |
| HAC+FF | 42.6 | 0.0832 | -0.0648 | 0.0718 | — | 0.068 | 57.6 | 0.65 | 0.144 |

## Monte Carlo: 30 plants, every parameter ±20 %, random sensor phase

Pooled over all scenarios. `settled` = share of runs that entered and stayed in ±0.5 K; `ready` = share that passed the calibration gate. Yaw drift is averaged only over the runs (plant, scenario) where every config has a value, so no config skips the hard cases.

| config | settled | settle_s median | ready | ready_s median | ss_rms_K mean | ss_rms_K p95 | dist_max_K p95 | yaw_drift_deg mean | yaw_drift_deg p95 | u_tv_per_min mean |
|---|---|---|---|---|---|---|---|---|---|---|
| Vendor | 49% | 600 | 14% | 936 | 0.72 | 1.25 | 2.16 | 0.64 | 1.6 | 8.91 |
| PI | 100% | 10.2 | 100% | 25.9 | 0.0535 | 0.0572 | 1.35 | 0.837 | 1.62 | 0.142 |
| PI+FF | 100% | 9.92 | 100% | 25.6 | 0.0515 | 0.0548 | 1.28 | 0.923 | 1.84 | 0.146 |
| Fuzzy | 100% | 40.3 | 100% | 58.6 | 0.0925 | 0.0838 | 1.57 | 0.697 | 1.14 | 0.168 |
| Fuzzy+FF | 100% | 46.1 | 100% | 63.4 | 0.068 | 0.0752 | 1.78 | 0.344 | 0.524 | 0.137 |
| HAC | 100% | 50.9 | 100% | 66.2 | 0.0733 | 0.089 | 1.49 | 1.56 | 1.9 | 0.141 |
| HAC+FF | 100% | 32 | 100% | 48.5 | 0.072 | 0.081 | 1.87 | 0.906 | 2.15 | 0.146 |

Yaw drift over 15 of 210 (plant, scenario) runs.

## Controller update cost (Python, indicative only)

Python timings do not transfer to the STM32; measure the C port with the DWT cycle counter.

| controller | µs per update |
|---|---|
| Vendor | 1.9 |
| PI | 1.3 |
| Fuzzy | 24.7 |
| HAC | 11.4 |
