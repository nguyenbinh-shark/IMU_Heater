# Draft validation report

Validated on 23 October 2026 (Asia/Saigon).

- **Artifact:** `paper/main.pdf`, **20 pages**. English manuscript with abstract,
  keywords, Introduction, Materials and Methods, Results, Discussion,
  Conclusions, author declarations and references. Ten section source files
  separate the main sections and method subsections.
- **Build:** MiKTeX pdfLaTeX and BibTeX through latexmk 4.88. Existing Git Perl
  is added only to the build process PATH. `python -X utf8 build.py` retains
  the frozen snapshot, compiles and runs the audit without global environment changes.
- **Compiler checks:** no LaTeX errors, undefined citations/references, overfull
  boxes, or remaining BibTeX warnings in the final logs. Undated software
  references use `n.d.` rather than an invented publication date.
- **Abstract:** 182 source words, within the 200-word limit. Measurement
  quantities are macros. No decimal measurement literals remain in sections.
- **References:** all 15 cited keys exist in `refs.bib` and have source/access
  records in `related_work.md`.
- **Numerical provenance:** the current 3050-evaluation, seven-parameter
  asymmetric-controller results are preliminary. Saved source hashes, raw
  summary/parameter snapshots and macro-based tables are included. Future
  builds reject a controller-dimension or evaluation-budget metadata mismatch.
- **Scope:** this task wrote only within `paper/` and did not run tuning/evaluation,
  change firmware or mutate git. The independent session subsequently changed
  the plant/simulator to add a fitted sensor delay and started another tuning
  job; its source, tune-log and cache changes are recorded in the 5555-file
  scope audit. The draft's frozen numerical results omit the additional delay.
  Source-context drift is disclosed separately from numerical artifact integrity.
- **Visual review:** checked the title/abstract, result tables, controller
  surfaces, airflow figure, visible red placeholders and bibliography. Figures
  remain direct references to repository artifacts. The surface figure has
  crowded panel (b) annotations; this inherited source-figure issue is recorded
  in `TODO.md` for the submission version.

Machine-readable results and the final PDF SHA-256 are in
`validation_report.json`. Build output is retained in `../build_console.log`;
source hashes are in `../generated/provenance.json`.

## Reference access summary

| Key | Verified access |
| --- | --- |
| `din2023` | Full text, publisher-deposited XML |
| `xia2009` | Full text, publisher-deposited XML; printed title reconciled |
| `chen2021` | Full text, publisher-deposited XML |
| `howechler1990` | Abstract and publisher-deposited metadata; full text not read |
| `holanviet2008` | Abstract and publisher-deposited metadata; full text not read |
| `anh2013` | Publisher abstract/metadata; full text not read |
| `duylan2010` | Full Vietnamese paper and English summary |
| `tello2023` | Publisher abstract only |
| `prikhodko2013` | Author-hosted full text; final publication metadata checked |
| `px4heater` | Complete official source file |
| `djitypec` | Official manual available; relevant hardware pages read |
| `djicode` | Official source downloaded; temperature-control function read |
| `taprootheater` | Complete official API page; underlying implementation not reviewed |
| `tipcb` | Official report available; relevant PCB-isolation sections read |
| `bmi088` | Official datasheet available; relevant specifications/register sections read |

## Outstanding evidence and author decisions

This report validates the draft artifact, not a completed experiment. E3 board
comparisons, STM32 DWT cost measurements and E4 gyroscope outcomes remain
unmeasured and visibly marked. E1/E2 characterization, authorship, funding,
declarations, public archive approval, final scope/title, and a broader novelty
search are listed in `../TODO.md`. The current build uses the plan-authorized
`article` fallback because the official MDPI class archive could not be
downloaded. Conversion instructions are in `../README.md`.
