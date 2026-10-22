# IMU heater simulation results

Plant parameters identified on the board: `../data/identified/20261022_231653/identified_params.json`.

Tuning scenarios: cold_start_25, battery_sag, airflow. Test-only scenarios: cold_start_15, cold_start_30, ambient_drop, cold_low_battery.

PI / Fuzzy / HAC start with the firmware fast start (gain 41.9 K per unit u, tau 13.8 s, margin 0.3 K, hold 5 s); Vendor runs as shipped.

Calibration gate: 10 readings (12.8 s) within ±0.5 K of the setpoint and within 0.125 K of each other.

Tuning cost: normalised ITAE + overshoot counted above setpoint + 0.0625 K.

## Nominal plant

### cold_start_25

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.292 | 0.556 | — | 0.036 | — | — | 8 |
| PI | 6.72 | 0.417 | 0.00893 | 0.0315 | — | 0.0372 | 29.4 | 0.284 | 0.086 |
| PI+FF | 6.72 | 0.417 | 0.0105 | 0.0288 | — | 0.0372 | 33.3 | 0.405 | 0.0505 |
| Fuzzy | 6.72 | 0.417 | 0.0099 | 0.0313 | — | 0.0372 | 136 | 0.481 | 0.0192 |
| Fuzzy+FF | 6.72 | 0.417 | 0.0164 | 0.0306 | — | 0.0372 | 29.4 | 0.7 | 0.0161 |
| HAC | 6.72 | 0.417 | -0.00755 | 0.0391 | — | 0.0371 | 44.8 | 0.559 | 0.0472 |
| HAC+FF | 6.72 | 0.417 | 0.0128 | 0.029 | — | 0.0372 | 28.2 | 0.907 | 0.0173 |

### battery_sag

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 600 | 2.1 | -0.342 | 0.676 | 1.06 | 0.0596 | 1.47e+03 | — | 9.56 |
| PI | 6.72 | 0.421 | 0.0139 | 0.0328 | 0.366 | 0.0619 | 25.6 | 0.393 | 0.129 |
| PI+FF | 6.72 | 0.417 | 0.0247 | 0.0326 | 0.067 | 0.0619 | 33.3 | 0.405 | 0.0937 |
| Fuzzy | 6.72 | 0.459 | -0.017 | 0.0911 | 0.473 | 0.0617 | 250 | 0.338 | 0.297 |
| Fuzzy+FF | 6.72 | 0.417 | 0.013 | 0.0381 | 0.0671 | 0.0619 | 29.4 | 0.7 | 0.0464 |
| HAC | 6.72 | 0.456 | -0.0055 | 0.0382 | 0.522 | 0.0615 | 303 | 0.712 | 0.0502 |
| HAC+FF | 6.72 | 0.417 | 0.0188 | 0.0396 | 0.0679 | 0.0619 | 28.2 | 0.907 | 0.0583 |

### airflow

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.341 | 0.68 | 1.94 | 0.0828 | — | — | 9.6 |
| PI | 6.72 | 0.417 | 0.0186 | 0.0335 | 0.752 | 0.086 | 29.4 | 0.275 | 0.172 |
| PI+FF | 6.72 | 0.417 | 0.0247 | 0.0326 | 0.883 | 0.086 | 33.3 | 0.39 | 0.0937 |
| Fuzzy | 6.72 | 0.417 | 0.0097 | 0.0366 | 1.04 | 0.0859 | 136 | 0.662 | 0.0697 |
| Fuzzy+FF | 6.72 | 0.417 | 0.013 | 0.0381 | 1.26 | 0.0859 | 29.4 | 0.869 | 0.0464 |
| HAC | 6.72 | 0.417 | -0.00237 | 0.0394 | 1.33 | 0.0858 | 44.8 | 0.512 | 0.0695 |
| HAC+FF | 6.72 | 0.417 | 0.0188 | 0.0396 | 1.23 | 0.0859 | 28.2 | 1.1 | 0.0583 |

### cold_start_15

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 899 | 0.983 | -0.592 | 1.13 | — | 0.0666 | — | — | 16.2 |
| PI | 21.1 | 1.05 | 0.0143 | 0.0326 | — | 0.069 | 42.2 | 0.221 | 0.108 |
| PI+FF | 23 | 0.958 | 0.0148 | 0.0287 | — | 0.069 | 35.8 | 0.152 | 0.0649 |
| Fuzzy | 25 | 0.624 | 0.0122 | 0.0328 | — | 0.0689 | 119 | 0.0664 | 0.0342 |
| Fuzzy+FF | 19.2 | 0.229 | 0.0189 | 0.0319 | — | 0.0689 | 75.5 | 0.266 | 0.0254 |
| HAC | 26.9 | 0.553 | -0.00666 | 0.0392 | — | 0.0689 | 81.9 | 0.671 | 0.0508 |
| HAC+FF | 19.5 | 0.212 | 0.0174 | 0.0321 | — | 0.0689 | 52.5 | 0.416 | 0.0303 |

### cold_start_30

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | 738 | 2.6 | -0.138 | 0.279 | — | 0.0206 | — | — | 3.98 |
| PI | 4.48 | 0.469 | 0.00744 | 0.0321 | — | 0.0212 | 41 | 0.0983 | 0.0753 |
| PI+FF | 4.48 | 0.469 | 0.0082 | 0.0293 | — | 0.0212 | 29.4 | 0.168 | 0.0433 |
| Fuzzy | 4.48 | 0.469 | 0.00461 | 0.0307 | — | 0.0212 | 94.7 | 0.319 | 0.016 |
| Fuzzy+FF | 4.48 | 0.469 | 0.0114 | 0.0299 | — | 0.0212 | 26.9 | 0.661 | 0.0147 |
| HAC | 4.48 | 0.469 | -0.00784 | 0.0371 | — | 0.0211 | 55 | 1.22 | 0.039 |
| HAC+FF | 4.48 | 0.469 | 0.0119 | 0.0301 | — | 0.0212 | 25.6 | 0.424 | 0.0173 |

### ambient_drop

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 1.88 | -0.341 | 0.68 | 1.77 | 0.0842 | — | — | 9.6 |
| PI | 6.72 | 0.417 | 0.0186 | 0.0335 | 0.0775 | 0.0867 | 29.4 | 0.275 | 0.172 |
| PI+FF | 6.72 | 0.417 | 0.0247 | 0.0326 | 0.0746 | 0.0868 | 33.3 | 0.4 | 0.0937 |
| Fuzzy | 6.72 | 0.417 | 0.0097 | 0.0366 | 0.16 | 0.0866 | 136 | 0.562 | 0.0697 |
| Fuzzy+FF | 6.72 | 0.417 | 0.013 | 0.0381 | 0.0799 | 0.0866 | 29.4 | 0.716 | 0.0464 |
| HAC | 6.72 | 0.417 | -0.00237 | 0.0394 | 0.102 | 0.0866 | 44.8 | 0.529 | 0.0695 |
| HAC+FF | 6.72 | 0.417 | 0.0188 | 0.0396 | 0.0837 | 0.0866 | 28.2 | 0.93 | 0.0583 |

### cold_low_battery

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg | u_tv_per_min |
|---|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0 | -0.958 | 0.98 | — | 0.0653 | — | — | 4.6 |
| PI | 18.2 | 0.089 | 0.0281 | 0.0353 | — | 0.069 | 39.7 | 0.211 | 0.14 |
| PI+FF | 23 | 0.958 | 0.0148 | 0.0287 | — | 0.069 | 35.8 | 0.152 | 0.0649 |
| Fuzzy | 25.3 | 0.0822 | 0.0241 | 0.0344 | — | 0.0689 | 49.9 | 0.108 | 0.0346 |
| Fuzzy+FF | 19.2 | 0.229 | 0.0189 | 0.0319 | — | 0.0689 | 75.5 | 0.266 | 0.0254 |
| HAC | 35.2 | 0.0791 | -0.000563 | 0.0333 | — | 0.0688 | 49.9 | 0.608 | 0.0438 |
| HAC+FF | 19.5 | 0.212 | 0.0174 | 0.0321 | — | 0.0689 | 52.5 | 0.416 | 0.0303 |

## Monte Carlo: 30 plants, every parameter ±20 %, random sensor phase

Pooled over all scenarios. `settled` = share of runs that entered and stayed in ±0.5 K; `ready` = share that passed the calibration gate. Yaw drift is averaged only over the runs (plant, scenario) where every config has a value, so no config skips the hard cases.

| config | settled | settle_s median | ready | ready_s median | ss_rms_K mean | ss_rms_K p95 | dist_max_K p95 | yaw_drift_deg mean | yaw_drift_deg p95 | u_tv_per_min mean |
|---|---|---|---|---|---|---|---|---|---|---|
| Vendor | 49% | 600 | 14% | 936 | 0.72 | 1.25 | 2.16 | 0.64 | 1.6 | 8.91 |
| PI | 100% | 17.3 | 100% | 38.4 | 0.0342 | 0.0389 | 0.853 | 0.386 | 0.727 | 0.126 |
| PI+FF | 100% | 18.2 | 100% | 35.8 | 0.0323 | 0.0379 | 1 | 0.223 | 0.517 | 0.0676 |
| Fuzzy | 100% | 22.6 | 93% | 93.8 | 0.0788 | 0.299 | 1.33 | 0.416 | 0.577 | 0.245 |
| Fuzzy+FF | 100% | 17.9 | 100% | 43.4 | 0.035 | 0.0403 | 1.45 | 0.305 | 0.564 | 0.0318 |
| HAC | 100% | 20.2 | 99% | 68.8 | 0.0576 | 0.211 | 1.63 | 0.893 | 1.36 | 0.127 |
| HAC+FF | 100% | 17.9 | 100% | 51.7 | 0.0349 | 0.0414 | 1.44 | 0.284 | 0.604 | 0.036 |

Yaw drift over 15 of 210 (plant, scenario) runs.

## Controller update cost (Python, indicative only)

Python timings do not transfer to the STM32; measure the C port with the DWT cycle counter.

| controller | µs per update |
|---|---|
| Vendor | 1.8 |
| PI | 1.9 |
| Fuzzy | 39.5 |
| HAC | 14.0 |
