# Draft validation report

Validated on 23 October 2026 (Asia/Saigon), after the four-family simulation revision.

- **Artifact:** `paper/main.pdf`, **22 pages**. English manuscript with abstract,
  keywords, Introduction, Materials and Methods, Results, Discussion,
  Conclusions, author declarations and references. Eleven section source files
  separate the main sections and method subsections.
- **Build:** MiKTeX pdfLaTeX and BibTeX through latexmk 4.88. Existing Git Perl
  is added only to the build process PATH. `python -X utf8 build.py` retains
  the frozen snapshot, compiles and runs the audit without global environment changes.
- **Compiler checks:** no LaTeX errors, undefined citations/references, overfull
  boxes, or remaining BibTeX warnings in the final logs. Undated software
  references use `n.d.` rather than an invented publication date.
- **Abstract:** 164 source words, within the 200-word limit. Measurement
  quantities are macros. No decimal measurement literals remain in sections.
- **References:** all 15 cited keys exist in `refs.bib` and have source/access
  records in `related_work.md`.
- **Numerical provenance:** `pure_pi4h_fc` supplies exactly four families and
  their FF/non-FF pairs. The new HAC and FC each have nine parameters and
  eleven terms. Delay and overshoot deadband are included; fast startup is
  disabled. All 56 selected nominal replays and all eight training costs match.
  The 1680 selected Monte Carlo rows supply separate training, test, and pooled
  tables; failure rates remain visible. Raw snapshots and hashes are archived.
- **Scope:** manuscript edits remain in `paper/`. Saved nominal trajectories
  are replayed and CSV summaries recalculated; no optimizer, hardware experiment,
  firmware changes, or git commit is performed. Pre-existing workspace changes
  are preserved. Older scope-audit files describe the previous drafting task.
- **Visual review:** checked rendered controller grids/surfaces, direct-command
  equations, parameter and nominal tables, Monte Carlo tables, and response
  figures. New figures use only selected designs and are stored in `generated/`.
  The identification figure remains an existing measured-data artifact.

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
