# IMU heater simulation results

Plant parameters identified on the board: `../data/identified/20261022_231653/identified_params.json`.

Tuning scenarios: cold_start_25, battery_sag, airflow. Test-only scenarios: cold_start_15, cold_start_30, ambient_drop, cold_low_battery.

PI / Fuzzy / HAC start with the firmware fast start (gain 41.9 K per unit u, tau 13.8 s, margin 0.3 K, hold 5 s); Vendor runs as shipped.

Calibration gate: 10 readings (12.8 s) within ±0.5 K of the setpoint and within 0.125 K of each other.

## Nominal plant

### cold_start_25

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 893 | 1.1 | -0.366 | 0.38 | — | 0.0357 | 316 | — | 2.49 |
| PI | 6.72 | 0.417 | 0.0089 | 0.0312 | — | 0.0372 | 29.4 | 0.288 | 0.083 |
| PI+FF | 6.72 | 0.417 | 0.0118 | 0.0286 | — | 0.0372 | 26.9 | 0.037 | 0.0492 |
| Fuzzy | 6.72 | 0.417 | 0.0103 | 0.0349 | — | 0.0371 | 104 | 0.489 | 0.0532 |
| Fuzzy+FF | 6.72 | 0.417 | 0.018 | 0.0308 | — | 0.0372 | 33.3 | 0.0988 | 0.024 |
| HAC | 6.72 | 0.417 | 0.0026 | 0.0391 | — | 0.0372 | 61.4 | 0.391 | 0.0345 |
| HAC+FF | 6.72 | 0.417 | 0.00478 | 0.0299 | — | 0.0372 | 28.2 | 0.442 | 0.0187 |

### battery_sag

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 597 | 1.75 | -0.429 | 0.444 | 0.68 | 0.0594 | 284 | 1.04 | 2.81 |
| PI | 6.72 | 0.421 | 0.0127 | 0.0311 | 0.311 | 0.0619 | 25.6 | 0.0752 | 0.114 |
| PI+FF | 6.72 | 0.417 | 0.0239 | 0.0316 | 0.0677 | 0.0619 | 26.9 | 0.037 | 0.0914 |
| Fuzzy | 6.72 | 0.431 | -0.0123 | 0.0411 | 0.407 | 0.0616 | 55 | 0.504 | 0.0782 |
| Fuzzy+FF | 6.72 | 0.417 | 0.0303 | 0.0361 | 0.0677 | 0.0619 | 33.3 | 0.0988 | 0.0404 |
| HAC | 6.72 | 0.435 | -0.00375 | 0.0381 | 0.412 | 0.0617 | 115 | 0.491 | 0.027 |
| HAC+FF | 6.72 | 0.417 | 0.0232 | 0.0325 | 0.0655 | 0.0619 | 28.2 | 0.442 | 0.0343 |

### airflow

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 598 | 1.1 | -0.434 | 0.446 | 1.12 | 0.082 | 316 | 0.583 | 2.38 |
| PI | 6.72 | 0.417 | 0.0179 | 0.0326 | 0.683 | 0.086 | 29.4 | 0.278 | 0.166 |
| PI+FF | 6.72 | 0.417 | 0.0239 | 0.0316 | 0.795 | 0.086 | 26.9 | 0.13 | 0.0914 |
| Fuzzy | 6.72 | 0.417 | -0.00265 | 0.0393 | 0.983 | 0.0859 | 104 | 0.654 | 0.0718 |
| Fuzzy+FF | 6.72 | 0.417 | 0.0303 | 0.0361 | 1.01 | 0.086 | 33.3 | 0.0916 | 0.0404 |
| HAC | 6.72 | 0.417 | -0.000893 | 0.0342 | 1.01 | 0.0859 | 61.4 | 0.535 | 0.0222 |
| HAC+FF | 6.72 | 0.417 | 0.0232 | 0.0325 | 1.07 | 0.086 | 28.2 | 0.571 | 0.0343 |

### cold_start_15

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0.221 | -0.736 | 0.746 | — | 0.0663 | — | — | 2.85 |
| PI | 20.8 | 0.727 | 0.0123 | 0.0313 | — | 0.069 | 34.6 | 0.047 | 0.104 |
| PI+FF | 22.7 | 0.706 | 0.0162 | 0.0291 | — | 0.069 | 37.1 | 0.0433 | 0.0633 |
| Fuzzy | 25.6 | 0.617 | -0.000642 | 0.0374 | — | 0.0689 | 78.1 | 0.148 | 0.0734 |
| Fuzzy+FF | 24 | 0.542 | 0.0213 | 0.0313 | — | 0.069 | 56.3 | 0.203 | 0.027 |
| HAC | 25 | 0.59 | -0.00421 | 0.0395 | — | 0.0689 | 191 | 0.124 | 0.0348 |
| HAC+FF | 19.2 | 0.13 | 0.0129 | 0.0295 | — | 0.0689 | 48.6 | 0.244 | 0.0218 |

### cold_start_30

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 188 | 2.08 | -0.178 | 0.192 | — | 0.0204 | 102 | 1.51 | 1.85 |
| PI | 4.48 | 0.469 | 0.00686 | 0.0315 | — | 0.0212 | 23 | 0.184 | 0.0727 |
| PI+FF | 4.48 | 0.469 | 0.00839 | 0.0284 | — | 0.0212 | 23 | 0.55 | 0.0422 |
| Fuzzy | 4.48 | 0.469 | 0.0109 | 0.0337 | — | 0.0212 | 51.2 | 0.2 | 0.0498 |
| Fuzzy+FF | 4.48 | 0.469 | 0.0121 | 0.0286 | — | 0.0212 | 24.3 | 0.296 | 0.018 |
| HAC | 4.48 | 0.469 | 0.00298 | 0.045 | — | 0.0212 | 104 | 0.413 | 0.0901 |
| HAC+FF | 4.48 | 0.469 | 0.000486 | 0.0321 | — | 0.0212 | 30.7 | 0.495 | 0.0156 |

### ambient_drop

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 598 | 1.1 | -0.434 | 0.446 | 1.04 | 0.0835 | 316 | 0.423 | 2.38 |
| PI | 6.72 | 0.417 | 0.0179 | 0.0326 | 0.0753 | 0.0868 | 29.4 | 0.28 | 0.166 |
| PI+FF | 6.72 | 0.417 | 0.0239 | 0.0316 | 0.0724 | 0.0868 | 26.9 | 0.0575 | 0.0914 |
| Fuzzy | 6.72 | 0.417 | -0.00265 | 0.0393 | 0.0829 | 0.0866 | 104 | 0.558 | 0.0718 |
| Fuzzy+FF | 6.72 | 0.417 | 0.0303 | 0.0361 | 0.0755 | 0.0867 | 33.3 | 0.0942 | 0.0404 |
| HAC | 6.72 | 0.417 | -0.000893 | 0.0342 | 0.0735 | 0.0867 | 61.4 | 0.412 | 0.0222 |
| HAC+FF | 6.72 | 0.417 | 0.0232 | 0.0325 | 0.0757 | 0.0867 | 28.2 | 0.443 | 0.0343 |

### cold_low_battery

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0 | -0.949 | 0.951 | — | 0.0653 | — | — | 1.34 |
| PI | 18.6 | 0.0822 | 0.0269 | 0.0343 | — | 0.069 | 30.7 | 1.67 | 0.14 |
| PI+FF | 22.7 | 0.706 | 0.0162 | 0.0291 | — | 0.069 | 37.1 | 0.0433 | 0.0633 |
| Fuzzy | 27.5 | 0.0808 | -0.00583 | 0.0367 | — | 0.0689 | 49.9 | 0.0889 | 0.0257 |
| Fuzzy+FF | 24 | 0.542 | 0.0213 | 0.0313 | — | 0.069 | 56.3 | 0.203 | 0.027 |
| HAC | 26.2 | 0.0879 | 0.00921 | 0.0304 | — | 0.0689 | 58.9 | 0.349 | 0.0194 |
| HAC+FF | 19.2 | 0.13 | 0.0129 | 0.0295 | — | 0.0689 | 48.6 | 0.244 | 0.0218 |

## Monte Carlo: 30 plants, every parameter ±20 %, random sensor phase

Pooled over all scenarios. `settled` = share of runs that entered and stayed in ±0.5 K; `ready` = share that passed the calibration gate. Yaw drift is averaged only over the runs (plant, scenario) where every config has a value, so no config skips the hard cases.

| config | settled | settle_s median | ready | ready_s median | ss_rms_K mean | ss_rms_K p95 | dist_max_K p95 | yaw_drift_deg mean | yaw_drift_deg p95 | u_tv_per_min mean |
|---|---|---|---|---|---|---|---|---|---|---|
| Vendor | 61% | 596 | 60% | 312 | 0.539 | 0.993 | 1.58 | 0.904 | 1.93 | 3.58 |
| PI | 100% | 16.3 | 100% | 31.7 | 0.0332 | 0.0384 | 0.765 | 0.338 | 0.723 | 0.118 |
| PI+FF | 100% | 17.4 | 100% | 33.6 | 0.0316 | 0.037 | 0.914 | 0.207 | 0.583 | 0.0671 |
| Fuzzy | 100% | 18.2 | 99% | 71.5 | 0.0511 | 0.185 | 1.31 | 0.422 | 0.823 | 0.128 |
| Fuzzy+FF | 100% | 16.6 | 100% | 52.5 | 0.0335 | 0.0391 | 1.2 | 0.325 | 0.603 | 0.0304 |
| HAC | 100% | 19.2 | 99% | 75.2 | 0.054 | 0.215 | 1.24 | 0.325 | 0.619 | 0.129 |
| HAC+FF | 100% | 17.9 | 100% | 48.8 | 0.0331 | 0.0389 | 1.22 | 0.446 | 0.917 | 0.0279 |

Yaw drift over 108 of 210 (plant, scenario) runs.

## Controller update cost (Python, indicative only)

Python timings do not transfer to the STM32; measure the C port with the DWT cycle counter.

| controller | µs per update |
|---|---|
| Vendor | 2.0 |
| PI | 1.8 |
| Fuzzy | 26.0 |
| HAC | 10.3 |
