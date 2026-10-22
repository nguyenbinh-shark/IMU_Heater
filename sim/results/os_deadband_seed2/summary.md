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
| PI | 8 | 0.0905 | 0.0513 | 0.0523 | — | 0.0373 | 34.6 | 1.61 | 0.156 |
| PI+FF | 7.68 | 0.0861 | 0.0503 | 0.0513 | — | 0.0373 | 23 | 1.26 | 0.128 |
| Fuzzy | 27.2 | 0.0745 | 0.0109 | 0.0299 | — | 0.0368 | 41 | 1.16 | 0.02 |
| Fuzzy+FF | 47.4 | 0.0747 | 0.00512 | 0.0305 | — | 0.0367 | 62.7 | 0.908 | 0.0195 |
| HAC | 32.3 | 0.0759 | 0.0175 | 0.0303 | — | 0.0365 | 56.3 | 0.128 | 0.018 |
| HAC+FF | 43.2 | 0.0718 | 0.00545 | 0.0314 | — | 0.0364 | 58.9 | 1.26 | 0.0171 |

### battery_sag

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 600 | 2.1 | -0.342 | 0.676 | 1.06 | 0.0596 | 1.47e+03 | — | 9.56 |
| PI | 15 | 0.0853 | 0.0496 | 0.0517 | 0.467 | 0.062 | 32 | 2.02 | 0.172 |
| PI+FF | 7.68 | 0.0861 | 0.0497 | 0.0521 | 0.0715 | 0.0621 | 23 | 1.26 | 0.167 |
| Fuzzy | 25.6 | 0.0758 | 0.0147 | 0.0362 | 0.545 | 0.0615 | 55 | 0.309 | 0.0484 |
| Fuzzy+FF | 47.4 | 0.0747 | 0.0185 | 0.0344 | 0.0677 | 0.0614 | 62.7 | 0.908 | 0.0564 |
| HAC | 31.4 | 0.0748 | 0.0216 | 0.0366 | 0.501 | 0.0612 | 61.4 | 0.274 | 0.0431 |
| HAC+FF | 43.2 | 0.0718 | 0.0149 | 0.0356 | 0.067 | 0.0611 | 58.9 | 1.26 | 0.0558 |

### airflow

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.341 | 0.68 | 1.94 | 0.0828 | — | — | 9.6 |
| PI | 8 | 0.0905 | 0.0497 | 0.0521 | 1.11 | 0.086 | 34.6 | 1.51 | 0.189 |
| PI+FF | 7.68 | 0.0861 | 0.0497 | 0.0521 | 1.11 | 0.086 | 23 | 1.21 | 0.167 |
| Fuzzy | 27.2 | 0.0745 | 0.0175 | 0.0397 | 1.21 | 0.0856 | 41 | 1.08 | 0.0727 |
| Fuzzy+FF | 47.4 | 0.0747 | 0.0185 | 0.0344 | 1.16 | 0.0854 | 62.7 | 0.81 | 0.0564 |
| HAC | 32.3 | 0.0759 | 0.0102 | 0.0393 | 1.13 | 0.0852 | 56.3 | 0.295 | 0.0433 |
| HAC+FF | 43.2 | 0.0718 | 0.0149 | 0.0356 | 1.14 | 0.0852 | 58.9 | 1.13 | 0.0558 |

### cold_start_15

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 899 | 0.983 | -0.592 | 1.13 | — | 0.0666 | — | — | 16.2 |
| PI | 25.9 | 0.0978 | 0.0509 | 0.0523 | — | 0.0691 | 43.5 | 1.66 | 0.176 |
| PI+FF | 13.8 | 0.0939 | 0.0509 | 0.0522 | — | 0.0691 | 26.9 | 1.58 | 0.151 |
| Fuzzy | 39 | 0.0919 | 0.014 | 0.0363 | — | 0.0682 | 61.4 | 0.365 | 0.0476 |
| Fuzzy+FF | 59.5 | 0.0828 | 0.00877 | 0.0334 | — | 0.068 | 74.2 | 0.715 | 0.0419 |
| HAC | 50.6 | 0.0802 | 0.0213 | 0.0369 | — | 0.0674 | 76.8 | 0.355 | 0.0431 |
| HAC+FF | 65.9 | 0.0795 | 0.0121 | 0.0315 | — | 0.0671 | 83.2 | 0.734 | 0.0293 |

### cold_start_30

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 738 | 2.6 | -0.138 | 0.279 | — | 0.0206 | — | — | 3.98 |
| PI | 5.76 | 0.0893 | 0.0491 | 0.0502 | — | 0.0213 | 26.9 | 1.87 | 0.133 |
| PI+FF | 6.08 | 0.164 | 0.0494 | 0.0504 | — | 0.0213 | 23 | 1.03 | 0.115 |
| Fuzzy | 23 | 0.091 | 0.00707 | 0.0311 | — | 0.021 | 47.4 | 0.425 | 0.0171 |
| Fuzzy+FF | 43.5 | 0.0761 | 0.0021 | 0.0324 | — | 0.0209 | 57.6 | 0.707 | 0.0195 |
| HAC | 23.4 | 0.0774 | 0.0136 | 0.0295 | — | 0.0209 | 47.4 | 0.144 | 0.0154 |
| HAC+FF | 31.7 | 0.0763 | 0.00404 | 0.0323 | — | 0.0208 | 46.1 | 0.851 | 0.0143 |

### ambient_drop

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.341 | 0.68 | 1.77 | 0.0842 | — | — | 9.6 |
| PI | 8 | 0.0905 | 0.0497 | 0.0521 | 0.0884 | 0.0866 | 34.6 | 1.58 | 0.189 |
| PI+FF | 7.68 | 0.0861 | 0.0497 | 0.0521 | 0.0806 | 0.0866 | 23 | 1.24 | 0.167 |
| Fuzzy | 27.2 | 0.0745 | 0.0175 | 0.0397 | 0.078 | 0.0863 | 41 | 1.13 | 0.0727 |
| Fuzzy+FF | 47.4 | 0.0747 | 0.0185 | 0.0344 | 0.109 | 0.0862 | 62.7 | 0.858 | 0.0564 |
| HAC | 32.3 | 0.0759 | 0.0102 | 0.0393 | 0.0791 | 0.086 | 56.3 | 0.151 | 0.0433 |
| HAC+FF | 43.2 | 0.0718 | 0.0149 | 0.0356 | 0.108 | 0.0859 | 58.9 | 1.21 | 0.0558 |

### cold_low_battery

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0 | -0.958 | 0.98 | — | 0.0653 | — | — | 4.6 |
| PI | 33.9 | 0.0981 | 0.0543 | 0.0554 | — | 0.0689 | 52.5 | 1.5 | 0.196 |
| PI+FF | 13.8 | 0.0939 | 0.0509 | 0.0522 | — | 0.0691 | 26.9 | 1.58 | 0.151 |
| Fuzzy | 41.6 | 0.0823 | 0.0241 | 0.0382 | — | 0.0681 | 57.6 | 0.396 | 0.0394 |
| Fuzzy+FF | 59.5 | 0.0828 | 0.00877 | 0.0334 | — | 0.068 | 74.2 | 0.715 | 0.0419 |
| HAC | 57.3 | 0.0831 | -0.00555 | 0.0387 | — | 0.0671 | 75.5 | 0.0232 | 0.0307 |
| HAC+FF | 65.9 | 0.0795 | 0.0121 | 0.0315 | — | 0.0671 | 83.2 | 0.734 | 0.0293 |

## Monte Carlo: 30 plants, every parameter ±20 %, random sensor phase

Pooled over all scenarios. `settled` = share of runs that entered and stayed in ±0.5 K; `ready` = share that passed the calibration gate. Yaw drift is averaged only over the runs (plant, scenario) where every config has a value, so no config skips the hard cases.

| config | settled | settle_s median | ready | ready_s median | ss_rms_K mean | ss_rms_K p95 | dist_max_K p95 | yaw_drift_deg mean | yaw_drift_deg p95 | u_tv_per_min mean |
|---|---|---|---|---|---|---|---|---|---|---|
| Vendor | 49% | 600 | 14% | 936 | 0.72 | 1.25 | 2.16 | 0.64 | 1.6 | 8.91 |
| PI | 100% | 10.7 | 100% | 27.8 | 0.0521 | 0.056 | 1.25 | 1.37 | 2.47 | 0.166 |
| PI+FF | 100% | 9.92 | 100% | 25.6 | 0.0516 | 0.0545 | 1.27 | 0.929 | 1.63 | 0.145 |
| Fuzzy | 100% | 27.8 | 100% | 52.8 | 0.0366 | 0.0506 | 1.34 | 0.595 | 0.958 | 0.043 |
| Fuzzy+FF | 100% | 48 | 100% | 65.9 | 0.0356 | 0.0446 | 1.31 | 1.12 | 1.72 | 0.0421 |
| HAC | 100% | 32.8 | 100% | 60.8 | 0.0354 | 0.0415 | 1.31 | 0.471 | 1.22 | 0.034 |
| HAC+FF | 100% | 43.5 | 100% | 60.5 | 0.0346 | 0.0391 | 1.29 | 0.976 | 1.59 | 0.0353 |

Yaw drift over 15 of 210 (plant, scenario) runs.

## Controller update cost (Python, indicative only)

Python timings do not transfer to the STM32; measure the C port with the DWT cycle counter.

| controller | µs per update |
|---|---|
| Vendor | 2.5 |
| PI | 2.0 |
| Fuzzy | 46.0 |
| HAC | 16.7 |
