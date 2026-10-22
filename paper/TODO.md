# Manuscript completion list

## Required evidence before a hardware-comparison submission

- [ ] Measure heater equivalent resistance and independently calibrate supply-voltage readings; propagate the effect into power/energy estimates. The current resistance is the schematic value.
- [ ] Complete long open-loop E1 steps to constrain the slow board pathway and steady-state gain. Preserve independent validation records and distinguish fitted session offsets from fully predicted absolute temperatures.
- [ ] Complete E2 fan identification. The existing airflow simulation uses an assumed conductance multiplier and is not a calibrated wind-speed experiment.
- [ ] Freeze a coherent identified plant, seven-parameter HAC/Mamdani tuning file, objective, optimization budget, shared startup constants, and firmware/compiler configuration before E3. Save checksums/configuration with every run. Do not change a configuration midway through a block.
- [ ] Run randomized repeated E3a at nominal voltage. Report every valid run and the number/reasons for excluded device or communication failures. Do not exclude valid thermal outliers.
- [ ] Run E3b at constant reduced voltage with FF/non-FF pairs. Describe it as reduced-voltage testing; changing battery voltage requires a separate programmable-source test.
- [ ] Measure actual C-controller updates with DWT on the stated microcontroller clock. Record timing boundary, interrupt policy, build options, initialization/caching, median, maximum, and sample count. Python time is not an MCU result.
- [ ] Run E3c if claiming experimental parity of host and onboard implementations; source-level/unit comparisons alone do not complete this experiment.
- [ ] Complete stationary E4 measurements: sensor-specific gyro temperature coefficients, static heated/unheated logs, Allan deviation, and heading after matched calibration gates. Confirm no table movement/vibration and matched post-lock duration.
- [ ] If comparing active heating with model compensation, train the compensation model on separate data and account for initialization and energy consistently. This baseline is not yet established by the existing scripts/results.

## Figures, tables, and statistical analysis

- [ ] Replace hardware-photo frame with an actual photo/dimensioned island detail and document sensor/fan/probe placement.
- [ ] Replace E3 frames/table TBD entries with run-level thermal/command/energy results and uncertainty.
- [ ] Replace E4 frame with measured bias and heading outcomes; never substitute the simulation proxy.
- [ ] Fix primary metrics, block pairing, confidence-interval method, and comparison family before examining completed E3 results. With few blocks, report effect sizes and uncertainty; avoid treating telemetry rows as replicates.
- [ ] Present train/test results separately when assessing generalization; the current Monte Carlo table is explicitly pooled.
- [ ] Preserve noncompletion rates and matched-subset counts for any yaw-proxy summary. Late calibration must not shorten its evaluation window.
- [ ] Explain the 42.995-s maximum in the complete startup session if raw cycle/event records permit; keep it in the distribution regardless. Do not claim all startup cycles completed within five seconds.
- [ ] Consider repeated optimizer seeds/convergence checks as a separate planned robustness analysis; the current common single seed does not prove equal convergence.
- [ ] If claiming a beneficial temperature/activity tradeoff, compare appropriate constrained or multiobjective settings rather than inferring optimality from one tuning.

## Author decisions

- [ ] Confirm final title and whether the scope includes E4. The present title says design and comparison protocol because the comparison is incomplete.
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
- [ ] Improve the source controller-surface figure's panel (b) legend spacing before submission; the directly referenced existing figure has crowded legend/axis annotations. No original figure was edited by the drafting task.
- [ ] Keep all unresolved placeholders visible until measured or author-confirmed. Remove working-draft language only after these requirements are met.
- [x] Confirm this drafting task writes only inside `paper/`; preserve other sessions' changes. The hash audit records concurrent edits to `sim/plant.py`, `sim/sim.py`, the tune log and caches by the independent simulation session; see `notes/workspace_scope_check.json`.
- [ ] Review the new fitted-sensor-delay rerun after it completes. The frozen draft tables omit the additional delay. Update assumptions, startup policy, macros, figures and source hashes together; do not mix fresh parameters with old summary tables.
