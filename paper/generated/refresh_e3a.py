"""E3a hardware comparison for the manuscript, by the analysis fixed beforehand in
docs/10_E3a_phan_tich_dinh_truoc.md. Reads one run_plan.py session, never the board.

    python -X utf8 paper/generated/refresh_e3a.py data/20261023_134657_E3a_4fam_noFF_24V

Writes, next to this file: e3a_runs.csv (every run, valid or not), e3a_macros.tex,
tab_e3a.tex (per family: mean and SD over valid runs, DWT median/max/samples),
tab_e3a_paired.tex (within-block differences against HAC-du with 95 % t intervals),
fig_e3a.pdf/.png. Refuses a session with fewer than the planned valid blocks per
family unless --allow-incomplete (then every caption says so).
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t as student

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "bench"))
from analyze_runs import block_of, paired, run_metrics  # noqa: E402
from data import load_run, run_dirs  # noqa: E402
from protocol import CPU_HZ  # noqa: E402

REF = "HACpurePI4H"
# (config, macro tag, label) in table order
FAMILIES = [("PI", "PI", "PI"), ("HACpure", "HACU", r"HAC-$u$"),
            ("FuzzypurePI4H", "FCDU", r"FC-$\Delta u$"), ("HACpurePI4H", "HACDU", r"HAC-$\Delta u$")]
# (column, row label, unit scale, digits); primary endpoints first (docs/10)
METRICS = [("ss_rms_K", r"Steady RMS reading error (K)$^{a}$", 1.0, 3),
           ("u_tv_per_min", r"Command activity $A_u$ (min$^{-1}$)$^{a}$", 1.0, 3),
           ("off_sp_frac", r"Readings $\neq$ set point (\%)", 100.0, 1),
           ("ss_mean_K", "Steady mean reading error (K)", 1.0, 3),
           ("ready_s", "Calibration readiness (s)", 1.0, 1),
           ("settle_s", "Settling time (s)", 1.0, 1),
           ("overshoot_K", "Overshoot reading (K)", 1.0, 3),
           ("energy_Wh", "Heater energy (mWh)", 1000.0, 2)]
PAIRED = ["ss_rms_K", "u_tv_per_min", "off_sp_frac", "ready_s", "energy_Wh"]
TAGS = {"ss_rms_K": "Rms", "u_tv_per_min": "Utv", "off_sp_frac": "OffSp", "ss_mean_K": "Mean",
        "ready_s": "Ready", "settle_s": "Settle", "overshoot_K": "Overshoot", "energy_Wh": "Energy"}
MAX_C_GAP_S = 2.0   # docs/10: a longer gap between C lines means lost telemetry


def completed_blocks(session):
    """Metadata-only embargo gate: never calculate endpoints on a partial session."""
    saved = json.loads((session / "session.json").read_text(encoding="utf-8"))
    planned = int(saved["plan"].get("repeats", 1))
    expected = {(cfg, block) for cfg, _, _ in FAMILIES for block in range(planned)}
    groups = {}
    for path in sorted(session.glob("*/meta.json")):
        meta = json.loads(path.read_text(encoding="utf-8"))
        if meta.get("status") == "ok":
            key = (meta["run"]["id"], block_of(path.parent.name))
            groups.setdefault(key, []).append(path.parent.name)
    missing = sorted(expected - groups.keys())
    duplicate = {str(k): v for k, v in groups.items() if len(v) != 1}
    unexpected = sorted(groups.keys() - expected, key=str)
    if missing or duplicate or unexpected:
        raise ValueError(f"metadata incomplete: missing={missing}, duplicate={duplicate}, unexpected={unexpected}")
    return planned


def timestamp_quality_gate(session):
    """Check the locked C-gap rule before calculating any temperature endpoints."""
    bad = []
    for path in sorted(session.glob("*/meta.json")):
        meta = json.loads(path.read_text(encoding="utf-8"))
        if meta.get("status") != "ok":
            continue
        stamps = pd.read_csv(path.parent / "C.csv", usecols=["t_ms"])["t_ms"] / 1000.0
        relative = stamps - meta.get("device_t0_s", 0.0)
        relative = relative[(relative >= 0) & (relative < meta["run"]["duration_s"])]
        gap = np.diff(relative).max() if len(relative) > 1 else np.nan
        if not gap <= MAX_C_GAP_S:
            bad.append(f"{path.parent.name}: C-line gap {gap:.2f} s")
    if bad:
        raise ValueError("Five valid blocks are not available under docs/10: " + "; ".join(bad))


def fmt(x, digits):
    return "--" if x is None or not np.isfinite(x) else f"{x:.{digits}f}"


def exclusion(row):
    """Reason a run leaves the analysis, or '' (docs/10, 'Loai tru')."""
    if row["status"] != "ok":
        return row["status"]
    if not row["c_max_gap_s"] <= MAX_C_GAP_S:
        return f"C-line gap {row['c_max_gap_s']:.2f} s"
    return ""


def dwt_us(session, dirs):
    """Controller update times (us) from the C lines of the given runs, inside each run window."""
    out = []
    for d in dirs:
        run = load_run(str(session / d))
        c = run["C"]
        c = c[(c["t"] >= 0) & (c["t"] < run["meta"]["run"]["duration_s"]) & (c["mode"] == 3)]
        out.append(c["cycles"].to_numpy() / CPU_HZ * 1e6)
    return np.concatenate(out) if out else np.array([])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("session")
    ap.add_argument("--r-heater", type=float, default=47.1)
    ap.add_argument("--allow-incomplete", action="store_true")
    ap.add_argument("--out", default=str(HERE), help="output folder (default: next to this script)")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    session = Path(args.session).resolve()
    plan = json.loads((session / "session.json").read_text(encoding="utf-8"))["plan"]
    planned = int(plan.get("repeats", 1))
    if not args.allow_incomplete:
        completed_blocks(session)
        timestamp_quality_gate(session)

    rows = []
    for directory in run_dirs([str(session)]):
        run = load_run(directory)
        row = run_metrics(run, args.r_heater)
        row["precondition_met"] = run["meta"].get("precondition_met")
        rows.append(row)
    df = pd.DataFrame(rows)
    df["block"] = [block_of(d) for d in df["dir"]]
    df["excluded"] = df.apply(exclusion, axis=1)
    df.to_csv(out / "e3a_runs.csv", index=False)
    ok = df[df["excluded"] == ""]
    counts = {cfg: int((ok["id"] == cfg).sum()) for cfg, _, _ in FAMILIES}
    expected = {(cfg, b) for cfg, _, _ in FAMILIES for b in range(planned)}
    groups = list(zip(ok["id"], ok["block"]))
    complete = len(groups) == len(set(groups)) and set(groups) == expected
    if not complete and not args.allow_incomplete:
        raise SystemExit(f"valid runs per family {counts}, planned {planned}: session incomplete")
    note = "" if complete else r" \TBD{Incomplete session: fewer valid runs than planned.}"

    values = {"EthreeaPlannedBlocks": str(planned), "EthreeaValidRuns": str(len(ok)),
              "EthreeaExcludedRuns": str(len(df) - len(ok)),
              "EthreeaVbat": fmt(ok["vbat_mean"].mean(), 2), "EthreeaFirmware": "0.2.7"}
    for cfg, tag, _ in FAMILIES:
        g = ok[ok["id"] == cfg]
        values[f"Ethreea{tag}N"] = str(len(g))
        for col, _, scale, digits in METRICS:
            x = g[col].dropna().to_numpy() * scale
            values[f"Ethreea{tag}{TAGS[col]}"] = fmt(x.mean() if len(x) else np.nan, digits)
            values[f"Ethreea{tag}{TAGS[col]}Sd"] = fmt(x.std(ddof=1) if len(x) > 1 else np.nan, digits)
            values[f"Ethreea{tag}{TAGS[col]}Count"] = str(len(x))
        us = dwt_us(session, g["dir"])   # pooled over the family's valid runs (docs/10)
        values[f"Ethreea{tag}DwtMedian"] = fmt(np.median(us) if len(us) else np.nan, 2)
        values[f"Ethreea{tag}DwtMax"] = fmt(us.max() if len(us) else np.nan, 2)
        values[f"Ethreea{tag}DwtSamples"] = str(len(us))

    head = " & ".join(["Metric"] + [label for _, _, label in FAMILIES])
    rows = []
    for col, label, _, _ in METRICS:
        cells = []
        for _, tag, _ in FAMILIES:
            m, s, n = (values[f"Ethreea{tag}{TAGS[col]}{k}"] for k in ("", "Sd", "Count"))
            cells.append(f"{m} $\\pm$ {s}" + (f" ({n})" if int(n) != counts[_cfg(tag)] else ""))
        rows.append(" & ".join([label] + cells) + r" \\")
    rows.append(r"Disturbance response & \multicolumn{4}{c}{Not measured (no fan)} \\")
    rows.append(" & ".join(["DWT update time, median / max ($\\mu$s)"]
                           + [f"{values[f'Ethreea{tag}DwtMedian']} / {values[f'Ethreea{tag}DwtMax']}"
                              for _, tag, _ in FAMILIES]) + r" \\")
    rows.append(" & ".join(["DWT samples / valid runs"]
                           + [f"{values[f'Ethreea{tag}DwtSamples']} / {values[f'Ethreea{tag}N']}"
                              for _, tag, _ in FAMILIES]) + r" \\")
    (out / "tab_e3a.tex").write_text("\n".join([
        r"\begin{table}[htbp]\centering\small",
        r"\caption{E3a board comparison at \NumVnom~V, non-FF parameters, fast startup disabled, no airflow. "
        r"Mean $\pm$ SD over valid runs; one run per family per block. Steady-state metrics use the final 300~s of quantized register readings; readiness, settling, overshoot and energy use the full run." + note + "}",
        r"\label{tab:e3a}\resizebox{\linewidth}{!}{\begin{tabular}{@{}lcccc@{}}\toprule",
        head + r" \\\midrule", *rows, r"\bottomrule\end{tabular}}",
        r"\par\smallskip\parbox{\linewidth}{\footnotesize $^{a}$Primary endpoints fixed before the comparison was viewed. "
        r"A count in parentheses gives the number of available runs for that metric when below the family total. DWT: cycle counter around one controller update at 192~MHz, interrupts enabled.}",
        r"\end{table}"]) + "\n", encoding="utf-8")

    base = ok[ok["id"] == REF].set_index("block")
    prow = []
    for cfg, tag, label in FAMILIES:
        if cfg == REF:
            continue
        g = ok[ok["id"] == cfg].set_index("block")
        cells = []
        for col in PAIRED:
            scale = next(s for c, _, s, _ in METRICS if c == col)
            digits = next(dg for c, _, _, dg in METRICS if c == col)
            d = ((g[col] - base[col].reindex(g.index)) * scale).dropna()
            if len(d) < 2:
                cells.append(f"-- ({len(d)})")
                continue
            half = student.ppf(0.975, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))
            cells.append(f"{fmt(d.mean(), digits)} [{fmt(d.mean() - half, digits)}, {fmt(d.mean() + half, digits)}] ({len(d)})")
            values[f"EthreeaDiff{tag}{TAGS[col]}"] = fmt(d.mean(), digits)
            values[f"EthreeaDiff{tag}{TAGS[col]}Lo"] = fmt(d.mean() - half, digits)
            values[f"EthreeaDiff{tag}{TAGS[col]}Hi"] = fmt(d.mean() + half, digits)
        # The two prespecified primary endpoints remain legible at manuscript width.
        # All secondary paired endpoints and individual differences are in the report.
        prow.append(" & ".join([f"{label} $-$ HAC-$\\Delta u$"] + cells[:2]) + r" \\")
    labels = {c: lab.replace("$^{a}$", "") for c, lab, _, _ in METRICS}
    (out / "tab_e3a_paired.tex").write_text("\n".join([
        r"\begin{table}[htbp]\centering\small",
        r"\caption{Within-block differences from HAC-$\Delta u$ in E3a for the two primary endpoints: mean [95\,\% $t$ interval] (pairs). Secondary paired endpoints and every individual difference are retained in the analysis report." + note + "}",
        r"\label{tab:e3apaired}\resizebox{\linewidth}{!}{\begin{tabular}{@{}lcc@{}}\toprule",
        " & ".join(["Difference"] + [labels[c] for c in PAIRED[:2]]) + r" \\\midrule", *prow,
        r"\bottomrule\end{tabular}}", r"\end{table}"]) + "\n", encoding="utf-8")

    (out / "e3a_macros.tex").write_text("% Generated by refresh_e3a.py from " + session.name + "\n" + "".join(
        "\\newcommand{\\" + k + "}{" + v + "}\n" for k, v in values.items()), encoding="utf-8")
    # Pass the exact included directories: plot_e3 itself only checks status, not C gaps.
    subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "bench/plot_e3.py"),
                    *[str(session / d) for d in ok["dir"]],
                    "--out", str(out / "fig_e3a")], check=True)
    print(f"valid runs per family {counts} of {planned} planned; excluded:")
    bad = df[df["excluded"] != ""]
    print(bad[["dir", "excluded"]].to_string(index=False) if len(bad) else "  none")
    report = ["# E3a: analysis fixed in docs/10", "",
              f"Session: `{session.name}`. Heater resistance: {args.r_heater} ohm. "
              "Energy uses the board voltage reading, without an independent voltage calibration.", "",
              "Primary analysis includes every thermally valid outlier and all precondition failures. "
              "Excluded: status other than ok or maximum C-line gap greater than 2 s. "
              "No airflow disturbance was measured.", "",
              "## Every attempt (including excluded attempts)", "",
              df.to_csv(index=False), "", "## Within-block differences: primary analysis", "",
              paired(ok, REF), "", "## Sensitivity: omit only precondition_met = false", ""]
    sensitivity = ok[ok["precondition_met"] != False]  # noqa: E712; retain missing flags in main analysis
    report += [f"Retained {len(sensitivity)} of {len(ok)} valid runs.", "", paired(sensitivity, REF), "",
               "## MCU timing", "", "Pooled C-line cycle counts of included runs, divided by 192 MHz. "
               "Interrupts enabled; ctrl_update including its internal rate estimate, excluding apply_heater. "
               "Firmware 0.2.7, -O2, fpv5-d16 hard-float, I-cache on, D-cache off; "
               "membership/semantic precomputation in ctrl_configure is excluded.", "",
               "| Family | Median (us) | Maximum (us) | Samples | Valid runs |",
               "|---|---:|---:|---:|---:|"]
    for _, tag, label in FAMILIES:
        report.append(f"| {label} | {values[f'Ethreea{tag}DwtMedian']} | "
                      f"{values[f'Ethreea{tag}DwtMax']} | {values[f'Ethreea{tag}DwtSamples']} | "
                      f"{values[f'Ethreea{tag}N']} |")
    (out / "e3a_analysis.md").write_text("\n".join(report) + "\n", encoding="utf-8")


def _cfg(tag):
    return next(cfg for cfg, t, _ in FAMILIES if t == tag)


if __name__ == "__main__":
    main()
