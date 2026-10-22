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
| PI | 8.32 | 0.0888 | 0.0515 | 0.0524 | — | 0.0373 | 20.5 | 2.71 | 0.142 |
| PI+FF | 7.68 | 0.0861 | 0.0507 | 0.0517 | — | 0.0373 | 23 | 0.941 | 0.128 |
| Fuzzy | 57.6 | 0.0743 | 0.0018 | 0.0313 | — | 0.0367 | 71.7 | 1.19 | 0.0147 |
| Fuzzy+FF | 31 | 0.0758 | 0.00476 | 0.0332 | — | 0.0366 | 46.1 | 0.372 | 0.0173 |
| HAC | 34.9 | 0.0756 | 0.011 | 0.031 | — | 0.0367 | 49.9 | 0.919 | 0.0198 |
| HAC+FF | 37.4 | 0.0731 | 0.000944 | 0.0319 | — | 0.0366 | 52.5 | 0.854 | 0.0172 |

### battery_sag

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 600 | 2.1 | -0.342 | 0.676 | 1.06 | 0.0596 | 1.47e+03 | — | 9.56 |
| PI | 7.04 | 0.0843 | 0.0525 | 0.0537 | 0.473 | 0.062 | 28.2 | 1.36 | 0.18 |
| PI+FF | 7.68 | 0.0861 | 0.0485 | 0.0511 | 0.071 | 0.0621 | 23 | 0.941 | 0.154 |
| Fuzzy | 58.2 | 0.0717 | 0.00915 | 0.031 | 0.524 | 0.0612 | 83.2 | 0.259 | 0.0301 |
| Fuzzy+FF | 31 | 0.0758 | 0.0248 | 0.0343 | 0.0683 | 0.0613 | 46.1 | 0.372 | 0.0317 |
| HAC | 33.6 | 0.0732 | 0.0141 | 0.0319 | 0.499 | 0.0612 | 49.9 | 1.31 | 0.0395 |
| HAC+FF | 37.4 | 0.0731 | 0.0145 | 0.0425 | 0.0689 | 0.0613 | 52.5 | 0.854 | 0.0773 |

### airflow

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.341 | 0.68 | 1.94 | 0.0828 | — | — | 9.6 |
| PI | 8.32 | 0.0888 | 0.0501 | 0.0523 | 1.13 | 0.086 | 20.5 | 2.62 | 0.164 |
| PI+FF | 7.68 | 0.0861 | 0.0485 | 0.0511 | 1.11 | 0.086 | 23 | 0.905 | 0.154 |
| Fuzzy | 57.6 | 0.0743 | 0.00467 | 0.0367 | 1.18 | 0.0854 | 71.7 | 1.05 | 0.0564 |
| Fuzzy+FF | 31 | 0.0758 | 0.0248 | 0.0343 | 1.37 | 0.0853 | 46.1 | 0.35 | 0.0317 |
| HAC | 34.9 | 0.0756 | 0.0201 | 0.0362 | 1.08 | 0.0854 | 49.9 | 0.835 | 0.0531 |
| HAC+FF | 37.4 | 0.0731 | 0.0145 | 0.0425 | 1.12 | 0.0853 | 52.5 | 0.783 | 0.0773 |

### cold_start_15

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 899 | 0.983 | -0.592 | 1.13 | — | 0.0666 | — | — | 16.2 |
| PI | 20.8 | 0.0978 | 0.0516 | 0.0529 | — | 0.0691 | 26.9 | 3.28 | 0.156 |
| PI+FF | 13.8 | 0.0956 | 0.0516 | 0.0527 | — | 0.0691 | 26.9 | 1.94 | 0.152 |
| Fuzzy | 60.2 | 0.0821 | 0.0102 | 0.0301 | — | 0.068 | 74.2 | 1.45 | 0.0213 |
| Fuzzy+FF | 48 | 0.0851 | 0.015 | 0.0323 | — | 0.0675 | 62.7 | 0.368 | 0.0231 |
| HAC | 50.6 | 0.108 | 0.00501 | 0.0381 | — | 0.0677 | 65.3 | 0.557 | 0.0589 |
| HAC+FF | 54.4 | 0.0822 | 0.0101 | 0.0295 | — | 0.0675 | 69.1 | 1.46 | 0.021 |

### cold_start_30

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 738 | 2.6 | -0.138 | 0.279 | — | 0.0206 | — | — | 3.98 |
| PI | 6.4 | 0.0889 | 0.0506 | 0.0516 | — | 0.0213 | 19.2 | 1.98 | 0.125 |
| PI+FF | 6.08 | 0.172 | 0.0497 | 0.0508 | — | 0.0213 | 23 | 0.881 | 0.11 |
| Fuzzy | 43.8 | 0.072 | -0.00406 | 0.0333 | — | 0.0209 | 69.1 | 1.15 | 0.0147 |
| Fuzzy+FF | 22.7 | 0.0759 | 0.0102 | 0.0341 | — | 0.0209 | 35.8 | 0.934 | 0.0148 |
| HAC | 25.6 | 0.0727 | 0.008 | 0.0313 | — | 0.0209 | 44.8 | 0.906 | 0.0167 |
| HAC+FF | 27.8 | 0.0793 | -0.00279 | 0.0332 | — | 0.0209 | 42.2 | 1.35 | 0.0143 |

### ambient_drop

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.341 | 0.68 | 1.77 | 0.0842 | — | — | 9.6 |
| PI | 8.32 | 0.0888 | 0.0501 | 0.0523 | 0.087 | 0.0866 | 20.5 | 2.7 | 0.164 |
| PI+FF | 7.68 | 0.0861 | 0.0485 | 0.0511 | 0.0843 | 0.0866 | 23 | 0.925 | 0.154 |
| Fuzzy | 57.6 | 0.0743 | 0.00467 | 0.0367 | 0.124 | 0.0862 | 71.7 | 1.13 | 0.0564 |
| Fuzzy+FF | 31 | 0.0758 | 0.0248 | 0.0343 | 0.0846 | 0.086 | 46.1 | 0.36 | 0.0317 |
| HAC | 34.9 | 0.0756 | 0.0201 | 0.0362 | 0.0965 | 0.0861 | 49.9 | 0.894 | 0.0531 |
| HAC+FF | 37.4 | 0.0731 | 0.0145 | 0.0425 | 0.0989 | 0.0861 | 52.5 | 0.82 | 0.0773 |

### cold_low_battery

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0 | -0.958 | 0.98 | — | 0.0653 | — | — | 4.6 |
| PI | 28.5 | 0.0975 | 0.0533 | 0.0544 | — | 0.0689 | 47.4 | 1.52 | 0.162 |
| PI+FF | 13.8 | 0.0956 | 0.0516 | 0.0527 | — | 0.0691 | 26.9 | 1.94 | 0.152 |
| Fuzzy | 59.5 | 0.0784 | 0.011 | 0.0341 | — | 0.0678 | 80.6 | 0.85 | 0.033 |
| Fuzzy+FF | 48 | 0.0851 | 0.015 | 0.0323 | — | 0.0675 | 62.7 | 0.368 | 0.0231 |
| HAC | 51.5 | 0.0826 | 0.0156 | 0.036 | — | 0.0676 | 70.4 | 0.393 | 0.0402 |
| HAC+FF | 54.4 | 0.0822 | 0.0101 | 0.0295 | — | 0.0675 | 69.1 | 1.46 | 0.021 |

## Monte Carlo: 30 plants, every parameter ±20 %, random sensor phase

Pooled over all scenarios. `settled` = share of runs that entered and stayed in ±0.5 K; `ready` = share that passed the calibration gate. Yaw drift is averaged only over the runs (plant, scenario) where every config has a value, so no config skips the hard cases.

| config | settled | settle_s median | ready | ready_s median | ss_rms_K mean | ss_rms_K p95 | dist_max_K p95 | yaw_drift_deg mean | yaw_drift_deg p95 | u_tv_per_min mean |
|---|---|---|---|---|---|---|---|---|---|---|
| Vendor | 49% | 600 | 14% | 936 | 0.72 | 1.25 | 2.16 | 0.64 | 1.6 | 8.91 |
| PI | 100% | 9.92 | 100% | 25.4 | 0.0528 | 0.0562 | 1.29 | 0.855 | 1.87 | 0.15 |
| PI+FF | 100% | 9.92 | 100% | 25.9 | 0.0517 | 0.0552 | 1.29 | 0.968 | 1.62 | 0.145 |
| Fuzzy | 100% | 55 | 100% | 76.3 | 0.0423 | 0.0398 | 1.3 | 0.89 | 1.39 | 0.0509 |
| Fuzzy+FF | 100% | 31.7 | 100% | 47.7 | 0.0351 | 0.0396 | 1.56 | 0.512 | 0.909 | 0.0228 |
| HAC | 100% | 34.7 | 100% | 52.3 | 0.0352 | 0.0419 | 1.26 | 0.987 | 1.53 | 0.0379 |
| HAC+FF | 100% | 36.2 | 100% | 55 | 0.0348 | 0.039 | 1.33 | 0.501 | 0.871 | 0.0358 |

Yaw drift over 15 of 210 (plant, scenario) runs.

## Controller update cost (Python, indicative only)

Python timings do not transfer to the STM32; measure the C port with the DWT cycle counter.

| controller | µs per update |
|---|---|
| Vendor | 2.9 |
| PI | 2.6 |
| Fuzzy | 49.7 |
| HAC | 16.0 |
