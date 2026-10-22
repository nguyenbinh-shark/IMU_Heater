# IMU heater simulation results

Plant parameters are ASSUMED placeholders until identified on the board (see README.md). Treat the numbers as a method check, not as results to publish.

Tuning scenarios: cold_start_25, battery_sag, airflow. Test-only scenarios: cold_start_15, cold_start_30, ambient_drop, cold_low_battery.

## Nominal plant

### cold_start_25

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg |
|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0 | -0.725 | 0.726 | — | 0.115 | — | — |
| PI | 61.4 | 0.0134 | -0.0364 | 0.0433 | — | 0.123 | 47.4 | 3.05 |
| PI+FF | 50.6 | 0.0401 | -0.0453 | 0.0623 | — | 0.123 | 47.4 | 2.4 |
| Fuzzy | 71.7 | 0.0765 | 0.0152 | 0.0288 | — | 0.123 | 75.5 | 3.45 |
| Fuzzy+FF | 46.4 | 0.077 | 0.0171 | 0.0294 | — | 0.124 | 51.2 | 2.94 |
| HAC | 53.4 | 0.076 | 0.0147 | 0.0292 | — | 0.124 | 57.6 | 3.21 |
| HAC+FF | 45.1 | 0.0753 | 0.00747 | 0.036 | — | 0.124 | 49.9 | 2.28 |

### battery_sag

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg |
|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0 | -0.817 | 0.818 | 1.15 | 0.201 | — | — |
| PI | 63.7 | 0 | -0.0967 | 0.106 | 0.216 | 0.217 | 41 | 2.5 |
| PI+FF | 50.6 | 0 | -0.108 | 0.118 | 0.149 | 0.217 | 47.4 | 2.4 |
| Fuzzy | 71.7 | 0.072 | 0.00846 | 0.0345 | 0.296 | 0.218 | 75.5 | 3.38 |
| Fuzzy+FF | 46.4 | 0.077 | 0.023 | 0.0356 | 0.0645 | 0.218 | 51.2 | 2.94 |
| HAC | 49.6 | 0.0703 | 0.00121 | 0.0394 | 0.318 | 0.218 | 53.8 | 3.47 |
| HAC+FF | 45.1 | 0.0753 | 0.0117 | 0.0327 | 0.0646 | 0.218 | 49.9 | 2.28 |

### airflow

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg |
|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0 | -0.835 | 0.836 | 1.57 | 0.275 | — | — |
| PI | 61.4 | 0 | -0.0907 | 0.101 | 0.388 | 0.3 | 47.4 | 2.88 |
| PI+FF | 50.6 | 0 | -0.108 | 0.118 | 0.36 | 0.3 | 47.4 | 2.28 |
| Fuzzy | 71.7 | 0.0765 | 0.00129 | 0.0371 | 0.67 | 0.302 | 75.5 | 3.26 |
| Fuzzy+FF | 46.4 | 0.077 | 0.023 | 0.0356 | 0.691 | 0.302 | 51.2 | 2.81 |
| HAC | 53.4 | 0.076 | 0.00538 | 0.0363 | 0.602 | 0.302 | 57.6 | 3.11 |
| HAC+FF | 45.1 | 0.0753 | 0.0117 | 0.0327 | 0.713 | 0.302 | 49.9 | 2.15 |

### cold_start_15

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg |
|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0 | -1.44 | 1.44 | — | 0.206 | — | — |
| PI | 253 | 0.00909 | -0.0773 | 0.0842 | — | 0.218 | 247 | 2.23 |
| PI+FF | 244 | 0 | -0.124 | 0.133 | — | 0.218 | 247 | 2 |
| Fuzzy | 245 | 0.0731 | 0.0118 | 0.0353 | — | 0.219 | 248 | 3.96 |
| Fuzzy+FF | 245 | 0.0748 | 0.0191 | 0.0348 | — | 0.219 | 248 | 3.92 |
| HAC | 245 | 0.0785 | 0.0069 | 0.0381 | — | 0.219 | 247 | 4.02 |
| HAC+FF | 245 | 0.0745 | 0.0301 | 0.0367 | — | 0.219 | 248 | 4.01 |

### cold_start_30

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg |
|---|---|---|---|---|---|---|---|---|
| Vendor | 349 | 0 | -0.386 | 0.388 | — | 0.0666 | 288 | 1.17 |
| PI | 32 | 0.0666 | 0.013 | 0.0315 | — | 0.071 | 28.2 | 2.9 |
| PI+FF | 22.4 | 0.156 | -0.0177 | 0.0408 | — | 0.071 | 28.2 | 2.07 |
| Fuzzy | 59.5 | 0.0756 | 0.0182 | 0.0301 | — | 0.0708 | 62.7 | 3.91 |
| Fuzzy+FF | 31.4 | 0.0801 | 0.0119 | 0.0286 | — | 0.0714 | 34.6 | 4.12 |
| HAC | 37.1 | 0.0786 | 0.00555 | 0.0311 | — | 0.0713 | 42.2 | 2.2 |
| HAC+FF | 26.6 | 0.0804 | 0.00919 | 0.0313 | — | 0.0716 | 32 | 1.56 |

### ambient_drop

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg |
|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0 | -0.835 | 0.836 | 1.44 | 0.292 | — | — |
| PI | 61.4 | 0 | -0.0907 | 0.101 | 0.216 | 0.312 | 47.4 | 3.03 |
| PI+FF | 50.6 | 0 | -0.108 | 0.118 | 0.226 | 0.312 | 47.4 | 2.39 |
| Fuzzy | 71.7 | 0.0765 | 0.00129 | 0.0371 | 0.081 | 0.314 | 75.5 | 3.4 |
| Fuzzy+FF | 46.4 | 0.077 | 0.023 | 0.0356 | 0.0774 | 0.314 | 51.2 | 2.91 |
| HAC | 53.4 | 0.076 | 0.00538 | 0.0363 | 0.0936 | 0.314 | 57.6 | 3.18 |
| HAC+FF | 45.1 | 0.0753 | 0.0117 | 0.0327 | 0.0783 | 0.314 | 49.9 | 2.25 |

### cold_low_battery

| config | settle_s | overshoot_K | ss_mean_K | ss_rms_K | dist_max_K | energy_Wh | ready_s | yaw_drift_deg |
|---|---|---|---|---|---|---|---|---|
| Vendor | — | 0 | -1.88 | 1.88 | — | 0.187 | — | — |
| PI | 891 | 0 | -1.02 | 1.08 | — | 0.191 | 874 | — |
| PI+FF | 244 | 0 | -0.124 | 0.133 | — | 0.218 | 247 | 2 |
| Fuzzy | 895 | 0 | -1.02 | 1.08 | — | 0.191 | 876 | — |
| Fuzzy+FF | 245 | 0.0748 | 0.0191 | 0.0348 | — | 0.219 | 248 | 3.92 |
| HAC | 892 | 0 | -1.02 | 1.08 | — | 0.191 | 876 | — |
| HAC+FF | 245 | 0.0745 | 0.0301 | 0.0367 | — | 0.219 | 248 | 4.01 |

## Monte Carlo: 30 plants, every parameter ±20 %, random sensor phase

Pooled over all scenarios. `settled` = share of runs that entered and stayed in ±0.5 K.

| config | settled | settle_s median | ss_rms_K mean | ss_rms_K p95 | dist_max_K p95 | yaw_drift_deg mean | yaw_drift_deg p95 |
|---|---|---|---|---|---|---|---|
| Vendor | 14% | 336 | 1.05 | 2.1 | 1.73 | 1.28 | 1.65 |
| PI | 93% | 66.2 | 0.294 | 1.97 | 0.426 | 2.68 | 3.35 |
| PI+FF | 100% | 52.2 | 0.111 | 0.165 | 0.423 | 2.07 | 3.35 |
| Fuzzy | 93% | 71.4 | 0.249 | 1.97 | 0.751 | 3.67 | 4.14 |
| Fuzzy+FF | 100% | 50.6 | 0.0369 | 0.0397 | 0.75 | 2.55 | 4.08 |
| HAC | 93% | 55 | 0.256 | 1.97 | 0.661 | 3.07 | 4.22 |
| HAC+FF | 100% | 50.2 | 0.0364 | 0.0373 | 0.789 | 2.36 | 4.03 |

## Controller update cost (Python, indicative only)

Python timings do not transfer to the STM32; measure the C port with the DWT cycle counter.

| controller | µs per update |
|---|---|
| Vendor | 2.0 |
| PI | 2.1 |
| Fuzzy | 28.5 |
| HAC | 10.7 |
