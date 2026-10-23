# IMU heater simulation results

Plant parameters identified on the board: `../data/identified/20261022_231653/identified_params.json`.

Tuning scenarios: cold_start_25, battery_sag, airflow. Test-only scenarios: cold_start_15, cold_start_30, ambient_drop, cold_low_battery.

No fast start: every controller starts from u = 0.

Calibration gate: 10 readings (12.8 s) within ±0.5 K of the setpoint and within 0.125 K of each other.

Tuning cost: normalised ITAE + overshoot counted above setpoint + 0.0625 K.

## Nominal plant

### cold_start_25

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.292 | 0.556 | — | 0.036 | — | — | 8 |
| PI | 8.96 | 0.0858 | 0.052 | 0.0529 | — | 0.0373 | 21.8 | 2.27 | 0.134 |
| PI+FF | 7.68 | 0.086 | 0.0505 | 0.0515 | — | 0.0373 | 20.5 | 1.29 | 0.129 |
| Fuzzy | 36.8 | 0.0783 | 0.016 | 0.0315 | — | 0.0368 | 53.8 | 1.32 | 0.0228 |
| Fuzzy+FF | 43.8 | 0.0754 | 0.0114 | 0.0292 | — | 0.0369 | 58.9 | 1.2 | 0.0163 |
| HAC | 65.9 | 0.0741 | 0.0195 | 0.0328 | — | 0.0364 | 89.6 | 1.08 | 0.0332 |
| HAC+FF | 26.9 | 0.0739 | 0.0109 | 0.0326 | — | 0.0369 | 41 | 0.531 | 0.0271 |

### battery_sag

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 600 | 2.1 | -0.342 | 0.676 | 1.06 | 0.0596 | 1.47e+03 | — | 9.56 |
| PI | 7.36 | 0.0842 | 0.0516 | 0.0531 | 0.502 | 0.062 | 23 | 1.73 | 0.15 |
| PI+FF | 7.68 | 0.086 | 0.0507 | 0.0527 | 0.0701 | 0.0621 | 20.5 | 1.29 | 0.177 |
| Fuzzy | 36.5 | 0.0737 | 0.0193 | 0.032 | 0.512 | 0.0614 | 58.9 | 0.781 | 0.0308 |
| Fuzzy+FF | 43.8 | 0.0754 | 0.0189 | 0.0381 | 0.0679 | 0.0616 | 58.9 | 1.2 | 0.0592 |
| HAC | 74.9 | 0.0755 | 0.0228 | 0.0344 | 0.481 | 0.061 | 99.8 | 1.43 | 0.039 |
| HAC+FF | 26.9 | 0.0739 | -0.00144 | 0.0401 | 0.0736 | 0.0616 | 41 | 0.531 | 0.0413 |

### airflow

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.341 | 0.68 | 1.94 | 0.0828 | — | — | 9.6 |
| PI | 8.96 | 0.0858 | 0.0515 | 0.0534 | 1.19 | 0.086 | 21.8 | 2.19 | 0.153 |
| PI+FF | 7.68 | 0.086 | 0.0507 | 0.0527 | 1.12 | 0.086 | 20.5 | 1.24 | 0.177 |
| Fuzzy | 36.8 | 0.0783 | 0.0149 | 0.0398 | 1.21 | 0.0855 | 53.8 | 1.2 | 0.0658 |
| Fuzzy+FF | 43.8 | 0.0754 | 0.0189 | 0.0381 | 1.13 | 0.0856 | 58.9 | 1.07 | 0.0592 |
| HAC | 65.9 | 0.0741 | 0.013 | 0.0395 | 1.09 | 0.0851 | 89.6 | 0.91 | 0.0566 |
| HAC+FF | 26.9 | 0.0739 | -0.00144 | 0.0401 | 1.25 | 0.0856 | 41 | 0.494 | 0.0413 |

### cold_start_15

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 899 | 0.983 | -0.592 | 1.13 | — | 0.0666 | — | — | 16.2 |
| PI | 16 | 0.0982 | 0.0524 | 0.0535 | — | 0.0691 | 29.4 | 2.33 | 0.145 |
| PI+FF | 13.8 | 0.0935 | 0.0509 | 0.0522 | — | 0.0691 | 26.9 | 1.65 | 0.147 |
| Fuzzy | 44.2 | 0.0826 | 0.0206 | 0.0306 | — | 0.0684 | 67.8 | 0.681 | 0.0214 |
| Fuzzy+FF | 36.8 | 0.0846 | 0.0156 | 0.0315 | — | 0.0687 | 60.2 | 0.0988 | 0.0287 |
| HAC | 77.8 | 0.082 | 0.0245 | 0.0346 | — | 0.0679 | 89.6 | 2.94 | 0.0361 |
| HAC+FF | 36.2 | 0.0866 | 0.0177 | 0.0344 | — | 0.0683 | 56.3 | 0.205 | 0.026 |

### cold_start_30

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 738 | 2.6 | -0.138 | 0.279 | — | 0.0206 | — | — | 3.98 |
| PI | 7.36 | 0.0892 | 0.0518 | 0.0525 | — | 0.0213 | 20.5 | 1.52 | 0.12 |
| PI+FF | 5.76 | 0.131 | 0.0484 | 0.0494 | — | 0.0213 | 21.8 | 0.851 | 0.111 |
| Fuzzy | 29.1 | 0.0815 | 0.0114 | 0.0292 | — | 0.021 | 46.1 | 1.27 | 0.0161 |
| Fuzzy+FF | 33 | 0.0745 | 0.01 | 0.0308 | — | 0.021 | 58.9 | 0.732 | 0.0151 |
| HAC | 62.7 | 0.0783 | 0.0186 | 0.0307 | — | 0.0206 | 75.5 | 2 | 0.0221 |
| HAC+FF | 23.7 | 0.081 | 0.0163 | 0.029 | — | 0.021 | 43.5 | 0.33 | 0.0121 |

### ambient_drop

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.341 | 0.68 | 1.77 | 0.0842 | — | — | 9.6 |
| PI | 8.96 | 0.0858 | 0.0515 | 0.0534 | 0.0863 | 0.0866 | 21.8 | 2.26 | 0.153 |
| PI+FF | 7.68 | 0.086 | 0.0507 | 0.0527 | 0.0832 | 0.0866 | 20.5 | 1.28 | 0.177 |
| Fuzzy | 36.8 | 0.0783 | 0.0149 | 0.0398 | 0.081 | 0.0863 | 53.8 | 1.29 | 0.0658 |
| Fuzzy+FF | 43.8 | 0.0754 | 0.0189 | 0.0381 | 0.0864 | 0.0864 | 58.9 | 1.16 | 0.0592 |
| HAC | 65.9 | 0.0741 | 0.013 | 0.0395 | 0.133 | 0.0858 | 89.6 | 0.996 | 0.0566 |
| HAC+FF | 26.9 | 0.0739 | -0.00144 | 0.0401 | 0.0824 | 0.0863 | 41 | 0.516 | 0.0413 |

### cold_low_battery

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0 | -0.958 | 0.98 | — | 0.0653 | — | — | 4.6 |
| PI | 27.2 | 0.0919 | 0.0547 | 0.0555 | — | 0.0689 | 44.8 | 1.37 | 0.164 |
| PI+FF | 13.8 | 0.0935 | 0.0509 | 0.0522 | — | 0.0691 | 26.9 | 1.65 | 0.147 |
| Fuzzy | 46.1 | 0.0827 | 0.0102 | 0.0372 | — | 0.0683 | 69.1 | 0.773 | 0.0272 |
| Fuzzy+FF | 36.8 | 0.0846 | 0.0156 | 0.0315 | — | 0.0687 | 60.2 | 0.0988 | 0.0287 |
| HAC | 78.7 | 0.0824 | 0.0165 | 0.0362 | — | 0.0678 | 93.4 | 1.97 | 0.0405 |
| HAC+FF | 36.2 | 0.0866 | 0.0177 | 0.0344 | — | 0.0683 | 56.3 | 0.205 | 0.026 |

## Monte Carlo: 30 plants, every parameter ±20 %, random sensor phase

Pooled over all scenarios. `settled` = share of runs that entered and stayed in ±0.5 K; `ready` = share that passed the calibration gate. Yaw drift is averaged only over the runs (plant, scenario) where every config has a value, so no config skips the hard cases.

| config | settled | settle_s median | ready | ready_s median | ss_rms_K mean | ss_rms_K p95 | dist_max_K p95 | yaw_drift_deg mean | yaw_drift_deg p95 | u_tv_per_min mean |
|---|---|---|---|---|---|---|---|---|---|---|
| Vendor | 49% | 600 | 14% | 936 | 0.72 | 1.25 | 2.16 | 0.64 | 1.6 | 8.91 |
| PI | 100% | 10.2 | 100% | 25.9 | 0.0535 | 0.0572 | 1.35 | 0.837 | 1.62 | 0.142 |
| PI+FF | 100% | 9.92 | 100% | 25.9 | 0.0516 | 0.0545 | 1.28 | 0.946 | 1.74 | 0.145 |
| Fuzzy | 100% | 36.2 | 100% | 56.3 | 0.0349 | 0.0399 | 1.34 | 0.883 | 1.35 | 0.0328 |
| Fuzzy+FF | 100% | 41.9 | 100% | 62.1 | 0.0347 | 0.0403 | 1.28 | 0.986 | 1.44 | 0.0341 |
| HAC | 100% | 71 | 100% | 87 | 0.0469 | 0.0407 | 1.27 | 2.28 | 3.04 | 0.0849 |
| HAC+FF | 100% | 26.2 | 100% | 46.4 | 0.035 | 0.0401 | 1.43 | 0.287 | 0.541 | 0.0267 |

Yaw drift over 15 of 210 (plant, scenario) runs.

## Controller update cost (Python, indicative only)

Python timings do not transfer to the STM32; measure the C port with the DWT cycle counter.

| controller | µs per update |
|---|---|
| Vendor | 1.0 |
| PI | 1.0 |
| Fuzzy | 24.2 |
| HAC | 13.5 |
