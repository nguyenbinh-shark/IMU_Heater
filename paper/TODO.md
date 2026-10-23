# Manuscript completion list

## Required evidence before a hardware-comparison submission

- [ ] Measure heater equivalent resistance and independently calibrate supply-voltage readings; propagate the effect into power/energy estimates. Resistance done 23 October 2026: multimeter, unpowered array, 47.1 ohm (`NumHeaterOhmMeasured`; schematic 47 ohm, still used by the simulations). Supply-voltage calibration against an independent meter is still open (board read 23.76 V on a 24 V bench setting, 24.06 V on 22 October).
- [ ] Complete long open-loop E1 steps to constrain the slow board pathway and steady-state gain. Preserve independent validation records and distinguish fitted session offsets from fully predicted absolute temperatures.
- [ ] Complete E2 fan identification. The existing airflow simulation uses an assumed conductance multiplier and is not a calibrated wind-speed experiment. Blocked: no fan is mounted (23 October 2026); E3a therefore has no airflow disturbance and the disturbance row stays unmeasured.
- [x] Before E3, reconcile legacy experiment plans with PI, new incremental HAC, new incremental FC, and basic direct-command HAC; disable fast startup to match simulation. Verify new identifiers and nine-parameter vectors in host/firmware. Freeze plant, objective, FF policy, full parameters, and compiler configuration; save checksums with every run. (23 October 2026: firmware 0.2.7 fixes two-digit ids and the 8-token command limit, read back on the board; new plans `E3a_4fam_noFF_24V`, `E3b_4fam_21V`, `E3c_HACdu_onboard_vs_pc`, `E4_gyro_HACdu` with `tuned_file`, `BOOST 0`; legacy plans carry `superseded_by`; `session.json` stores plan/parameter/ELF sha256 and git state.)
- [ ] Run randomized repeated E3a at nominal voltage. Report every valid run and the number/reasons for excluded device or communication failures. Do not exclude valid thermal outliers. Running since 23 October 2026: four non-FF families, 5 blocks, 900 s, no fan; analysis fixed beforehand in `docs/10_E3a_phan_tich_dinh_truoc.md`.
- [ ] Run E3b at constant reduced voltage with FF/non-FF pairs. Describe it as reduced-voltage testing; changing battery voltage requires a separate programmable-source test.
- [ ] Measure actual C-controller updates with DWT on the stated microcontroller clock. Record timing boundary, interrupt policy, build options, initialization/caching, median, maximum, and sample count. Python time is not an MCU result.
- [ ] Run E3c if claiming experimental parity of host and onboard implementations; source-level/unit comparisons alone do not complete this experiment.
- [ ] Complete stationary E4 measurements: sensor-specific gyro temperature coefficients, static heated/unheated logs, Allan deviation, and heading after matched calibration gates. Confirm no table movement/vibration and matched post-lock duration.
- [ ] If comparing active heating with model compensation, train the compensation model on separate data and account for initialization and energy consistently. This baseline is not yet established by the existing scripts/results.

## Figures, tables, and statistical analysis

- [ ] Replace hardware-photo frame with an actual photo/dimensioned island detail and document sensor/fan/probe placement.
- [ ] Replace E3 frames/table TBD entries with run-level thermal/command/energy results and uncertainty.
- [ ] Replace E4 frame with measured bias and heading outcomes; never substitute the simulation proxy.
- [x] Fix primary metrics, block pairing, confidence-interval method, and comparison family before examining completed E3 results. With few blocks, report effect sizes and uncertainty; avoid treating telemetry rows as replicates. (E3a: `docs/10_E3a_phan_tich_dinh_truoc.md`, written before any E3a data was viewed; `analyze_runs.py --paired`.)
- [x] Report separate training, test, and pooled Monte Carlo summaries from raw CSV, including noncompletion rates (23 October 2026 revision).
- [ ] Preserve noncompletion rates and matched-subset counts for any yaw-proxy summary. Late calibration must not shorten its evaluation window.
- [ ] Explain the 42.995-s maximum in the complete startup session if raw cycle/event records permit; keep it in the distribution regardless. Do not claim all startup cycles completed within five seconds.
- [ ] Consider repeated optimizer seeds/convergence checks as a separate planned robustness analysis; the current common single seed does not prove equal convergence.
- [ ] If claiming a beneficial temperature/activity tradeoff, compare appropriate constrained or multiobjective settings rather than inferring optimality from one tuning.

## Author decisions

- [ ] Confirm final title and whether the final scope includes E4. The present title states design and identified-plant simulation; hardware comparisons remain incomplete.
- [ ] Confirm all authors, spelling, order, institutional addresses, corresponding author, ORCID identifiers, and contact details. Only Nguyen-Binh Tran/HUST is provisionally carried over as a cue from the previous manuscript.
- [ ] Supply CRediT contributions, funding/grant statement, acknowledgments, conflicts, and required manuscript-assistance disclosure.
- [ ] Approve a public code/data archive with license, frozen version, permanent links, and any hardware-source permissions before asserting availability.
- [ ] Decide whether submission should proceed only after E3/DWT or also require E4; the current draft clearly marks both as incomplete.
- [ ] Obtain and apply the official current MDPI Sensors class; the available build currently uses the explicitly permitted article fallback. Recheck journal instructions at submission.
- [ ] Complete a broader literature search if claiming a comprehensive gap or novelty. The verified current sources support specific comparisons, not a systematic-review conclusion.

## Final artifact audit

- [x] Update numeric macros and generated tuned table only from coherent, traceable source outputs; keep current asymmetric surfaces and simulations aligned (draft snapshot audit, 23 October 2026; preserve this requirement on refresh).
- [x] Verify every `\cite{}` key resolves and its access/claim status is documented in `notes/related_work.md` (15 of 15 in the draft audit, 23 October 2026).
- [x] Rebuild with `rtk proxy python -X utf8 build.py`; inspect actual pages for overfull tables/equations, missing figures, unresolved references, and red TBD markers (draft audit, 23 October 2026; rerun after future changes).
- [x] Replace obsolete controller surfaces with newly generated selected-family grids/surfaces and matching FF/non-FF trajectories in `paper/generated/`; inspect their rendered placement.
- [ ] Keep all unresolved placeholders visible until measured or author-confirmed. Remove working-draft language only after these requirements are met.
- [x] Keep manuscript edits in `paper/`; preserve pre-existing simulation/firmware work. Earlier `workspace_scope_check.json` describes the previous drafting session.
- [x] Integrate completed `pure_pi4h_fc` results with delay, no boost, overshoot deadband, nine-parameter new controllers, raw CSV summaries, and matching figures. Replay all 56 selected nominal cases and eight training costs before freezing.
- [ ] If claiming the accumulator alone causes the performance change, run an otherwise matched positional/incremental ablation; basic/new HAC differ in domains, label count, and parameter dimension.
