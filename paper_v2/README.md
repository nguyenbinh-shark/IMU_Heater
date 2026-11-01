# `paper_v2` — IEEE-Style Manuscript (Hedge-Algebra-Based IMU Heater Control)

This directory contains a standalone English manuscript formatted in `IEEEtran` (`\documentclass[journal]{IEEEtran}`) following the structure, rhetorical style, and visual design conventions of the reference paper (`docs/research/bai_bao.pdf`, *"Hedge-Algebra-Based Joint Control of a Low-Cost Manipulator for Vision-Guided Tube Handling"*), applied to the embedded DM-MC02 / BMI088 IMU heater system.

The original working draft in `../paper/` is left untouched.

## Structure & Mapping to the Reference Paper

| Section in `paper_v2/main.tex` | Parallel in `docs/research/bai_bao.pdf` | Content in `paper_v2` |
|---|---|---|
| **Abstract & Index Terms** | Abstract & Index Terms | Problem, platform, 3-node identification ($93.6\%$ validation fit), $11\times 11$ four-hedge incremental HAC vs. centroid Mamdani FC, PI, and positional HAC-$u$, hardware metrics, and $\times 82$ DWT speedup ($4.18\,\mu\text{s}$ vs. $341.28\,\mu\text{s}$). |
| **I. Introduction** | Section I | MEMS thermal drift on robot controllers, $1.28\,\text{s}$ / $0.125\,\text{K}$ sensing constraints, Hedge Algebras (HAs), why positional $u=G(e,\dot e)$ leaves static droop on a thermal load, and three contributions. |
| **II. Related Work** | Section II (A–C) | A. Hedge-Algebra-Based Control; B. Fuzzy and Classical Temperature Control of MEMS Sensors; C. Embedded IMU Heater Regulation on Robot Controllers. |
| **III. Experimental Platform and Thermal Model** | Section III | Hardware platform (DM-MC02, STM32H723 at $192\,\text{MHz}$, BMI088, $10\times 470\,\Omega$ parallel heater array, $R_h=47.1\,\Omega$, Fig. 1 TikZ diagram), dual-stream telemetry (`G` at $50\,\text{Hz}$, `C` at $0.78\,\text{Hz}$), 4-point OLS rate estimator, and 3-node grey-box identification (Table I, Fig. 2 `fig_plant.pdf`). |
| **IV. Hedge-Algebra-Based Incremental Thermal Control** | Section IV (A–F) | Four-hedge SQM quantification $\{L,P,M,V\}$ (Table II), equilibrium heater power derivation motivating incremental $\Delta u_k$ over positional $u_k$, $11\times 11$ rule table (Table III), loop diagram (Fig. 3), physical knot locations (Fig. 4 `fig_semantics.pdf`), bilinear inference vs. 201-point centroid Mamdani FC and increment surfaces (Fig. 5 `fig_surfaces.pdf`), and 3050-evaluation differential-evolution tuning (Table IV). |
| **V. Experimental Evaluation** | Section V (A–F) | Pre-registered protocol (`E3a_4fam_noFF_24V`, 5 completed blocks, 20 valid runs), metrics and exclusion rules, summary and paired tables (Tables V–VI), full $900\,\text{s}$ primary-pair trajectories (Fig. 6 `fig_response.pdf`), warm-up and LSB holding histogram (Fig. 7 `fig_startup.pdf`), 8-panel metric bar chart (Fig. 8 `fig_summary.pdf`), Cortex-M7 DWT execution time (Table VII, Fig. 9 `fig_dwt.pdf`), simulation-to-hardware diagnostic analysis and quantization-aware SQM parameter revision (`HAC-MM` 5-block campaign, 5-controller direct pilot, and prospective $2460\,\text{s}$ 4-step warm-board predictor check with $64\,\text{KiB}$ telemetry buffer; Table VIII `tab_revision.tex`, Fig. 10 `fig_revision.pdf`), and discussion/limitations. |
| **VI. Conclusion** | Section VI | Summary of findings across both the equal-budget 5-block benchmark and the quantization-aware SQM revision, and future work. |

## Building and Refreshing

All numerical values, tables, and figures in `main.tex` are generated automatically from the experimental logs by `analysis/make_all.py` (which is strictly read-only on `data/` and `docs/reports/20261031_hac/` and never touches the hardware or running processes):

```powershell
# Recompute tables, macros, and vector PDF/PNG figures from completed E3a and revision datasets, then compile main.pdf:
python -X utf8 paper_v2/build.py --refresh

# Compile main.pdf from the current generated/ snapshot without re-running analysis:
python -X utf8 paper_v2/build.py
```

By design, `analysis/make_all.py` includes all **5 completed blocks** (20 valid runs) of `E3a_4fam_noFF_24V` for the equal-budget tables/figures (Tables V–VII, Figs. 6–9) and generates the post-`E3a` SQM parameter-revision and model-validation outputs (`tab_revision.tex`, `fig_revision.pdf`) separately so that equal-budget baseline comparisons and follow-up HAC tuning studies remain strictly separated.

