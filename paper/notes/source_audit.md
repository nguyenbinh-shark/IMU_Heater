# Source audit for the manuscript draft

Inspected 23 October 2026 (Asia/Saigon). Only `paper/` is written by this task.

## Current revision: four-family comparison

This revision supersedes the historical snapshot described below. The source
is `sim/results/pure_pi4h_fc/`: PI, `HACpurePI4H`, `FuzzypurePI4H`, and
`HACpure`, each with and without FF. The new HAC and FC have nine parameters,
eleven terms, and fixed physical domains. All configurations start without
boost; the fitted 0.292896-s sensing delay and 0.0625-K cost deadband are included.
All 56 nominal trajectories and eight training costs match replay. Training,
test, and pooled Monte Carlo tables are recomputed from saved CSVs, retaining
failure rates. FF HAC has incomplete readiness; its nominal behavior must not
be generalized to all perturbed plants. Basic/new HAC are not an otherwise
matched accumulator ablation. New figures live only in `paper/generated/`.

`generated/refresh_comparison.py` owns this snapshot; `refresh_macros.py` is a
compatibility wrapper. The current hashes and replay record are in
`generated/provenance.json`. The earlier no-delay/seven-parameter snapshot
below is retained only as historical audit context and no longer supplies the
manuscript tables or figures. The older workspace scope report also belongs
to that earlier task.

## Historical numerical snapshot (superseded)

The other session completed its existing seven-parameter tuning job while this
draft was being prepared. `sim/results/tuned_params.json` now records 60
generations, population 50, and 3050 objective evaluations for every optimized
configuration. Fuzzy and HAC each have seven parameters, including asymmetric
input and output theta. The current summary includes actuator total variation.
The old 2050-evaluation, five-parameter summary must not be paired with these
parameters or figures.

`generated/refresh_macros.py` reads the current saved outputs without running
tuning or evaluation. It saves copies in `notes/snapshot/`, emits numerical
macros and records SHA-256 hashes in `generated/provenance.json`. Treat all
simulation outputs as preliminary, even when files are internally consistent.

During final review an independent session added `sensor_delay` loading and
delayed temperature sampling to `sim/plant.py` and `sim/sim.py`, then began
another tuning job. The draft therefore retains its already verified saved
output snapshot rather than mixing jobs. Its numerical results omit the
additional identified delay; this is explicitly stated in Methods and Results.
`build.py` retains this snapshot by default. The explicit `--refresh` operation
requires review of a completed coherent output set and matching prose/figures.
Numerical/figure artifact integrity and later live code-context drift are
reported separately in the audit. The workspace scope report lists concurrent
changes; this drafting task has not edited those files.

## Source statements that need care

- `data/identified/20261022_231653/report.md`, suggested English paragraph:
  the final sentence says the slow parameters "were confirmed with long
  open-loop steps". The same report explicitly says E1 is still required.
  That confirmation is not supported and must not enter the manuscript.
- `sim/README.md` has a generic statement that compensated heater power is
  `u * 1 W`. The fitted experiment configuration uses the schematic-derived
  47-ohm resistance: the nominal cap is approximately 0.613 W at 24 V and 5%
  duty. The manuscript follows the current identified parameters and power
  mapping, not the stale generic 1-W example.
- The hardware boost session has median time to the hold criterion of
  4.802 s but a maximum of 42.995 s. It is a PI boost observation, not proof
  of HAC performance, full calibration readiness, or a universal 5-s bound.
- Model validation re-estimates ambient offset and the board initial condition
  in each held-out session. This is not fully blind forecasting of an unknown
  initial thermal state. The slow thermal path is weakly identifiable.
- Python timing is illustrative only. There is no measured STM32 DWT latency
  or completed E3/E4 comparison in the source evidence used for this draft.
- Modeled yaw uses a nominal temperature coefficient; it is not an observed
  heading experiment or a measured gyro calibration model for this device.

## Template download attempts

The official MDPI author page and official ZIP endpoints returned HTTP 403 or
429. The official MDPI template source on Overleaf was readable, but creating
a template project required login and a direct public ZIP attempt returned
404. The draft therefore uses the plan's explicit `article` fallback, with the
MDPI section structure and conversion instructions in `README.md`.

Sources: [MDPI author templates](https://www.mdpi.com/authors/latex) and
[official template on Overleaf](https://www.overleaf.com/latex/templates/mdpi-article-template/fcpwsspfzsph).
