# IMU heater manuscript draft

This is an English manuscript organized for **MDPI Sensors**: abstract, keywords, Introduction, Materials and Methods, Results, Discussion, Conclusions, and MDPI-style declarations. It is a working draft with preliminary simulations and explicit missing hardware evidence. It is not ready for submission.

## Build

From `P:\Prj_STM32\IMU_Heater\paper`:

```powershell
rtk proxy python -X utf8 build.py
```

The entry point is `main.tex`; the expected compiled artifact is `main.pdf`. The local `build.py` wrapper finds the existing Git Perl for MiKTeX's `latexmk` through a process-local PATH; it does not change the global environment. Where Perl is already on PATH, `rtk latexmk -pdf -interaction=nonstopmode -halt-on-error main.tex` also works. MiKTeX supplies the ordinary article packages. The manuscript uses `unsrtnat` with numbered citations. A clean rebuild requires the existing project figures at the paths described below. The wrapper builds the frozen numerical snapshot and runs `validate_draft.py`; its full compiler output is in `build_console.log`. After a separate simulation job finishes, review its metadata, startup policy and sensor-delay assumptions before using `rtk proxy python -X utf8 build.py --refresh`. Refresh updates numbers, not the methodological prose; revise both together.

## Template status and conversion

The official MDPI LaTeX download page and archive endpoints returned HTTP 403/429 in this environment. The [MDPI article template on Overleaf](https://www.overleaf.com/latex/templates/mdpi-article-template/fcpwsspfzsph) was accessible, but source download was unavailable without the template session/login. Accordingly, `main.tex` uses the plan-authorized `article` fallback; this is an MDPI-structured manuscript, **not the official MDPI class**. No substituted third-party class is represented as official.

When the official template is available:

1. Obtain the current MDPI template and its `Definitions/` directory from MDPI or the linked official template.
2. Replace the class declaration with the appropriate Sensors article configuration, usually `\documentclass[sensors,article,submit,oneauthor,pdftex]{Definitions/mdpi}`; adjust the author option after the author list is confirmed.
3. Remove fallback packages already supplied by the MDPI class, especially `geometry`, `natbib`, and conflicting hyperlink settings. Retain the numeric-macro input and figure search paths.
4. Move title/authors/addresses/correspondence to the template's `\Title`, `\Author`, `\address`, and `\corres` fields. Use `\abstract{\input{sections/00_abstract}}` and `\keyword{...}` as required by the downloaded template. Keep the abstract below 200 words.
5. Replace plain backmatter labels with the class's author-contribution, funding, data-availability, acknowledgments, and conflict commands, and use the template bibliography style. Rebuild and inspect the resulting PDF.

The exact current class interface must be checked against the downloaded template rather than assumed from this conversion note.

## Files and evidence

- `main.tex` links the paper; `sections/` holds all prose and equations. `02_methods.tex` includes the controller, comparator, and protocol subsections so the thermal model remains one subsection.
- `generated/macros.tex` contains numerical quantities; `generated/refresh_comparison.py` combines fixed measurements with the reviewed saved simulation, checks nominal replay and training costs, and generates tables and figures. Manuscript sections reference macros instead of copying measurement or simulation numbers. `refresh_macros.py` delegates to this same entry point.
- `refs.bib` contains the verified bibliography. [notes/related_work.md](notes/related_work.md) records each source's access status and interpretation boundary. Full-text and abstract-only checks are distinguished there.
- [notes/source_audit.md](notes/source_audit.md) records repository discrepancies that should not be copied into manuscript claims.
- [TODO.md](TODO.md) lists missing evidence and author decisions. Red `\TBD{...}` text in the PDF marks unknown author declarations and unmeasured results.

Figures are referenced directly, without altering the original artifacts, through `\graphicspath`:

```text
generated/
../data/identified/20261022_231653/
```

The draft includes newly generated controller surfaces and FF/non-FF response plots for exactly four families: PI, new HAC controlling delta-u (`HACpurePI4H`), new centroid Mamdani FC controlling delta-u (`FuzzypurePI4H`), and basic direct-command HAC (`HACpure`). Each has FF and non-FF parameters. Independent-session validation uses the existing identification figure. Hardware-photo, E3, and E4 placeholders remain explicit.

The reviewed source is `sim/results/pure_pi4h_fc/`: 3050 evaluations per configuration, 60 generations, no fast startup, 0.292896 s fitted output delay, and 0.0625 K overshoot-cost deadband. New HAC and FC have eleven terms per variable and nine independently tuned shape parameters, PI has two, and basic HAC has six. The snapshot preserves raw CSVs and tuning metadata, including inherited configurations. All 56 selected nominal cases and eight training costs match replay. Tables separately report 90 training, 120 test, and 210 pooled perturbed plant--scenario cases per configuration, recomputed from saved CSV. Refresh performs replay and redraws selected figures; it never retunes or accesses hardware.

## Claim boundaries

The recorded complete startup session is `data/heat/20261022_195804/metrics.json`: 20 cycles, median time to the defined holding threshold 4.802 s, range 4.619–42.995 s. It uses startup followed by PI holding. The maximum remains in the paper, and the median is not represented as an all-cycle guarantee. This threshold differs from simulated asymptotic settling and from long-term gyro readiness.

The thermal model validation is based on independent recorded sessions with fitted session offsets. Slow board parameters and fan gain are not fully identified. A legacy sample paragraph claiming that long open-loop steps already confirmed the slow pathway is not supported by the current experiment status and is excluded. Likewise, an old `sim/README.md` statement of 1 W at the heater cap conflicts with the schematic-value resistance; the paper uses approximately 0.613 W at 24 V and 5% duty with a nominal 47-ohm array, qualified as unmeasured resistance.

Non-FF new HAC has lower pooled mean RMS and command variation than the selected PI and FC, with complete readiness, while PI becomes ready sooner. FF HAC has incomplete readiness and worse pooled RMS/activity despite favorable nominal behavior. Failures remain in the success-rate denominator. Command variation describes command movement, not PWM carrier switching or proven energy savings. True-state simulation differences below a register step are not measured accuracies. Section 2.3.2 explains the incremental choice: its accumulator retains adjustable equilibrium heater power at zero error. Basic/new HAC also differ in domains and linguistic resolution, so their numerical difference does not isolate the accumulator's effect.

E3a/E3b, DWT computation times, E3c, and E4 are unmeasured. Python timings are excluded from MCU efficiency claims. Sugeno interpolation can reproduce the HAC map under the specified equivalent construction, so any future computation advantage must name the centroid Mamdani comparator. The temperature-derived heading proxy is not a gyroscope measurement and uses an illustrative datasheet coefficient rather than a board calibration.

Author name and HUST affiliation are a provisional starting point from the group's previous manuscript ZIP. No coauthor list, corresponding-author role, funding, conflicts, contribution statement, public dataset, or submission approval has been inferred from that older paper.

## Validation checklist

The completed draft audit is recorded in [notes/validation_report.md](notes/validation_report.md), with the final PDF hash and automated results in `notes/validation_report.json`.

- Compile `main.tex` and inspect the actual PDF, including table widths, figures, red TBD markers, and bibliography.
- Confirm every citation key is present and documented with access status in `notes/related_work.md`.
- Check decimal measurement literals are absent from the manuscript sections; update `generated/` sources instead.
- Recheck simulation metadata, surfaces, figures, parameter table, and summary describe the same saved output set.
- Complete the hardware and authorship items in `TODO.md`; replace placeholders only with traceable measured results.

This revision changes only `paper/`, replays saved nominal simulations, recomputes CSV summaries, and builds the PDF. No optimizer, firmware flashing, hardware experiment, or git commit is performed. Legacy experiment plans require reconciliation with the revised four-family/no-boost hardware protocol before execution.
