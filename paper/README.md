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
- `generated/macros.tex` contains numerical quantities; `generated/refresh_macros.py` and its fixed-value source maintain the macro file and tuned-parameter table. Manuscript sections should reference macros instead of copying measurement or simulation numbers.
- `refs.bib` contains the verified bibliography. [notes/related_work.md](notes/related_work.md) records each source's access status and interpretation boundary. Full-text and abstract-only checks are distinguished there.
- [notes/source_audit.md](notes/source_audit.md) records repository discrepancies that should not be copied into manuscript claims.
- [TODO.md](TODO.md) lists missing evidence and author decisions. Red `\TBD{...}` text in the PDF marks unknown author declarations and unmeasured results.

Figures are referenced directly, without altering the original artifacts, through `\graphicspath`:

```text
../sim/results/paper/
../data/identified/20261022_231653/
../sim/results/figures/
```

The draft includes the controller surfaces, independent-session validation, and preliminary airflow simulation. The hardware photograph, E3 trajectories, and E4 gyroscope outcomes are framed text placeholders with captions that explicitly identify missing measurements. They are not synthetic result plots.

The frozen coherent simulation snapshot contains 3050 evaluations per configuration, 60 generations, and seven parameters for HAC and Mamdani, including asymmetric theta. Earlier 2050-evaluation/five-parameter values are superseded and are not used for the current tables. The macro generator captures the saved summary and parameters with source metadata; it must be refreshed only from a complete coherent output set. During final review another session added a fitted sensor delay to `sim/plant.py` and `sim/sim.py` and started a new tuning job. The draft's frozen results precede that change and omit the additional delay; this limitation is visible in the manuscript. The audit reports later source-context drift separately from changes to the actual referenced numerical/figure artifacts.

## Claim boundaries

The recorded complete startup session is `data/heat/20261022_195804/metrics.json`: 20 cycles, median time to the defined holding threshold 4.802 s, range 4.619–42.995 s. It uses startup followed by PI holding. The maximum remains in the paper, and the median is not represented as an all-cycle guarantee. This threshold differs from simulated asymptotic settling and from long-term gyro readiness.

The thermal model validation is based on independent recorded sessions with fitted session offsets. Slow board parameters and fan gain are not fully identified. A legacy sample paragraph claiming that long open-loop steps already confirmed the slow pathway is not supported by the current experiment status and is excluded. Likewise, an old `sim/README.md` statement of 1 W at the heater cap conflicts with the schematic-value resistance; the paper uses approximately 0.613 W at 24 V and 5% duty with a nominal 47-ohm array, qualified as unmeasured resistance.

The fresh simulation shows lower command variation for HAC+FF, while PI+FF has faster pooled readiness and smaller disturbance error. This is a preliminary tradeoff; no HAC superiority is asserted. Command variation describes normalized command movement, not PWM carrier switching rate or proven energy savings. Tiny true-state simulated RMS differences below one temperature-register step are not reported as measured accuracy.

E3a/E3b, DWT computation times, E3c, and E4 are unmeasured. Python timings are excluded from MCU efficiency claims. Sugeno interpolation can reproduce the HAC map under the specified equivalent construction, so any future computation advantage must name the centroid Mamdani comparator. The temperature-derived heading proxy is not a gyroscope measurement and uses an illustrative datasheet coefficient rather than a board calibration.

Author name and HUST affiliation are a provisional starting point from the group's previous manuscript ZIP. No coauthor list, corresponding-author role, funding, conflicts, contribution statement, public dataset, or submission approval has been inferred from that older paper.

## Validation checklist

The completed draft audit is recorded in [notes/validation_report.md](notes/validation_report.md), with the final PDF hash and automated results in `notes/validation_report.json`.

- Compile `main.tex` and inspect the actual PDF, including table widths, figures, red TBD markers, and bibliography.
- Confirm every citation key is present and documented with access status in `notes/related_work.md`.
- Check decimal measurement literals are absent from the manuscript sections; update `generated/` sources instead.
- Recheck simulation metadata, surfaces, figures, parameter table, and summary describe the same saved output set.
- Complete the hardware and authorship items in `TODO.md`; replace placeholders only with traceable measured results.

No tuning, evaluation, firmware flashing, hardware experiment, source-code modification, or git mutation is part of this drafting work.
