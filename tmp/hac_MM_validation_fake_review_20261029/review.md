# FAKE SOFTWARE TEST ONLY

Session: P:\Prj_STM32\IMU_Heater\tmp\hac_MM_validation_fake_check_20261029\20261029_091012_E5_directSQM_validation_FAKE
All recorded trials passed timestamp, mode, controller, setpoint, FF, fan, PWM and precondition checks.
A clean final heater/fan-off sample was recorded. This describes the recorded shutdown, not current live state.

Paired within-block differences, configuration minus PI_original: mean [95% t interval] (number of pairs); individual differences in block order below the table.

| config | ss_rms_K | u_tv_per_min | PWM_TV_count_per_min | ready_s | overshoot_K | ss_mean_K |
|---|---|---|---|---|---|---|
| FC_original | 0.00887 [0.00762, 0.0101] (5) | 0.00413 [0.00156, 0.0067] (5) | 2.28 [1.07, 3.49] (5) | 19.9 [15.6, 24.3] (5) | -0.15 [-0.219, -0.0806] (5) | 0.00448 [0.00376, 0.00521] (5) |
| HAC_candidate | -0.00522 [-0.00683, -0.00361] (5) | -0.0393 [-0.0399, -0.0388] (5) | -19.6 [-20, -19.3] (5) | 42.3 [39.4, 45.3] (5) | -0.275 [-0.344, -0.206] (5) | -0.00203 [-0.00259, -0.00148] (5) |
| HAC_u_original | 0.6 [0.6, 0.601] (5) | 0.0311 [0.0262, 0.036] (5) | 16.6 [14.1, 19.2] (5) | — (0) | -1.02 [-1.09, -0.956] (5) | -0.633 [-0.633, -0.633] (5) |

- FC_original ss_rms_K: r0 0.0103, r1 0.00852, r2 0.00852, r3 0.00762, r4 0.00944
- FC_original u_tv_per_min: r0 0.00764, r1 0.00376, r2 0.00279, r3 0.00245, r4 0.004
- FC_original PWM_TV_count_per_min: r0 4, r1 2, r2 1.6, r3 2, r4 1.8
- FC_original ready_s: r0 24.7, r1 17.9, r2 16.3, r3 18.3, r4 22.5
- FC_original overshoot_K: r0 -0.25, r1 -0.125, r2 -0.125, r3 -0.125, r4 -0.125
- FC_original ss_mean_K: r0 0.00529, r1 0.00427, r2 0.00427, r3 0.00376, r4 0.00481
- HAC_candidate ss_rms_K: r0 -0.00404, r1 -0.00548, r2 -0.00548, r3 -0.00398, r4 -0.00713
- HAC_candidate u_tv_per_min: r0 -0.0392, r1 -0.0394, r2 -0.0394, r3 -0.0388, r4 -0.04
- HAC_candidate PWM_TV_count_per_min: r0 -19.8, r1 -19.8, r2 -19.2, r3 -19.6, r4 -19.8
- HAC_candidate ready_s: r0 44.2, r1 43.7, r2 42.9, r3 38.2, r4 42.7
- HAC_candidate overshoot_K: r0 -0.375, r1 -0.25, r2 -0.25, r3 -0.25, r4 -0.25
- HAC_candidate ss_mean_K: r0 -0.00162, r1 -0.00214, r2 -0.00214, r3 -0.0016, r4 -0.00268
- HAC_u_original ss_rms_K: r0 0.6, r1 0.6, r2 0.6, r3 0.6, r4 0.601
- HAC_u_original u_tv_per_min: r0 0.0298, r1 0.0281, r2 0.0298, r3 0.0298, r4 0.0381
- HAC_u_original PWM_TV_count_per_min: r0 16, r1 15, r2 16, r3 16, r4 20.2
- HAC_u_original overshoot_K: r0 -1.12, r1 -1, r2 -1, r3 -1, r4 -1
- HAC_u_original ss_mean_K: r0 -0.633, r1 -0.633, r2 -0.633, r3 -0.633, r4 -0.634

Paired within-block differences, configuration minus FC_original: mean [95% t interval] (number of pairs); individual differences in block order below the table.

| config | ss_rms_K | u_tv_per_min | PWM_TV_count_per_min | ready_s | overshoot_K | ss_mean_K |
|---|---|---|---|---|---|---|
| HAC_candidate | -0.0141 [-0.0163, -0.0119] (5) | -0.0435 [-0.0461, -0.0408] (5) | -21.9 [-23.3, -20.5] (5) | 22.4 [18.1, 26.7] (5) | -0.125 [-0.125, -0.125] (5) | -0.00652 [-0.00749, -0.00554] (5) |
| HAC_u_original | 0.591 [0.59, 0.593] (5) | 0.027 [0.0214, 0.0326] (5) | 14.4 [11.3, 17.4] (5) | — (0) | -0.875 [-0.875, -0.875] (5) | -0.638 [-0.638, -0.637] (5) |
| PI_original | -0.00887 [-0.0101, -0.00762] (5) | -0.00413 [-0.0067, -0.00156] (5) | -2.28 [-3.49, -1.07] (5) | -19.9 [-24.3, -15.6] (5) | 0.15 [0.0806, 0.219] (5) | -0.00448 [-0.00521, -0.00376] (5) |

- HAC_candidate ss_rms_K: r0 -0.0143, r1 -0.014, r2 -0.014, r3 -0.0116, r4 -0.0166
- HAC_candidate u_tv_per_min: r0 -0.0469, r1 -0.0431, r2 -0.0422, r3 -0.0412, r4 -0.044
- HAC_candidate PWM_TV_count_per_min: r0 -23.8, r1 -21.8, r2 -20.8, r3 -21.6, r4 -21.6
- HAC_candidate ready_s: r0 19.5, r1 25.8, r2 26.6, r3 19.9, r4 20.2
- HAC_candidate overshoot_K: r0 -0.125, r1 -0.125, r2 -0.125, r3 -0.125, r4 -0.125
- HAC_candidate ss_mean_K: r0 -0.00691, r1 -0.00641, r2 -0.00641, r3 -0.00536, r4 -0.00749
- HAC_u_original ss_rms_K: r0 0.59, r1 0.592, r2 0.592, r3 0.593, r4 0.591
- HAC_u_original u_tv_per_min: r0 0.0221, r1 0.0243, r2 0.027, r3 0.0273, r4 0.0341
- HAC_u_original PWM_TV_count_per_min: r0 12, r1 13, r2 14.4, r3 14, r4 18.4
- HAC_u_original overshoot_K: r0 -0.875, r1 -0.875, r2 -0.875, r3 -0.875, r4 -0.875
- HAC_u_original ss_mean_K: r0 -0.638, r1 -0.637, r2 -0.637, r3 -0.637, r4 -0.638
- PI_original ss_rms_K: r0 -0.0103, r1 -0.00852, r2 -0.00852, r3 -0.00762, r4 -0.00944
- PI_original u_tv_per_min: r0 -0.00764, r1 -0.00376, r2 -0.00279, r3 -0.00245, r4 -0.004
- PI_original PWM_TV_count_per_min: r0 -4, r1 -2, r2 -1.6, r3 -2, r4 -1.8
- PI_original ready_s: r0 -24.7, r1 -17.9, r2 -16.3, r3 -18.3, r4 -22.5
- PI_original overshoot_K: r0 0.25, r1 0.125, r2 0.125, r3 0.125, r4 0.125
- PI_original ss_mean_K: r0 -0.00529, r1 -0.00427, r2 -0.00427, r3 -0.00376, r4 -0.00481

Paired intervals describe this small set of blocks; overlapping zero does not establish population superiority.

Ambient temperature was not independently recorded. Randomization and thermal preconditions do not prove ambient constancy.
The script does not complete the goal or decide whether the curve behavior is acceptable.
