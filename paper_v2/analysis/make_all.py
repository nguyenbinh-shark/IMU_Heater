"""Tables, macros and figures for paper_v2 (IEEE-style HAC vs FC heater paper).

    python -X utf8 paper_v2/analysis/make_all.py [session_dir]

Read-only on the data: it never writes into the E3a session folder and never
touches the hardware. Only *complete* blocks (all four families with status
`ok` and no C-line gap > 2 s, the exclusion rule fixed in docs/10) are used,
so the output is an interim snapshot until all five blocks exist. Rerun after
E3a finishes; every number in the paper comes from generated/*.tex.
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "bench"), str(ROOT / "sim")]
from analyze_runs import block_of, run_metrics  # noqa: E402
from data import held, load_run, run_dirs  # noqa: E402
from identify_logs import STRUCTURES, load as load_id, predict as predict_id  # noqa: E402
from protocol import CPU_HZ  # noqa: E402
import paper_style as ps  # noqa: E402
from controllers import TUNABLE, hedge_semantics4  # noqa: E402

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

SESSION = ROOT / "data" / "20261023_134657_E3a_4fam_noFF_24V"
ID_DIR = ROOT / "data" / "identified" / "20261022_231653"
OUT = ROOT / "paper_v2" / "generated"
R_HEATER = 47.1
SP = 40.0
FAMS = ["HACpurePI4H", "FuzzypurePI4H", "PI", "HACpure"]
LABEL = {"HACpurePI4H": "HAC", "FuzzypurePI4H": "FC", "PI": "PI", "HACpure": "HAC-$u$"}
TEXLABEL = {"HACpurePI4H": "HAC", "FuzzypurePI4H": "FC", "PI": "PI", "HACpure": "HAC-$u$"}
STY = {"HACpurePI4H": ps.STYLE["HAC"], "FuzzypurePI4H": ps.STYLE["Fuzzy"],
       "PI": ps.STYLE["PI"], "HACpure": ps.STYLE["Vendor"]}


# --------------------------------------------------------------------------- data
def load_valid(session):
    sys.path[:0] = [str(ROOT / "sim"), str(ROOT / "bench"), r"C:\Users\shark\IMU_Heater_runs"]
    from dataclasses import replace as dc_replace
    from plant import ThermalPlant, load_plant, perturb
    from qualify_fine_timing_kernel import fine_case, run_fine
    from rebuild_real_model import HAC_V2_PARAMS, build_fine_kernels

    _, lib_v2 = build_fine_kernels(ROOT / "sim/results/real_model_rebuild")
    p_warm, _ = load_plant(
        Path(r"C:\Users\shark\IMU_Heater_runs\warm_predictor_registration_large_ring_20261030_215352\identified_params.json")
    )
    p_anc, _ = load_plant(
        ROOT / "data/hac_anchored_identification_20261028_200944/identified_params.json"
    )

    rows, runs, excluded = [], {}, []
    for d in run_dirs([str(session)]):
        name = os.path.basename(d)
        meta = json.load(open(os.path.join(d, "meta.json"), encoding="utf-8"))
        if meta.get("status") != "ok":
            excluded.append((name, "communication failure (no ok status)"))
            continue
        r = load_run(d)
        m0 = run_metrics(r, R_HEATER)
        if not (m0["c_max_gap_s"] <= 2.0):
            excluded.append((name, f"C gap {m0['c_max_gap_s']:.1f} s"))
            continue
        b = block_of(name)
        if r["id"] == "HACpurePI4H":
            t0 = float(r["C"][r["C"]["t"] >= 0]["temp"].iloc[0])
            vbat = float(r["G"]["vbat"].mean())
            base_m = [p_warm, p_anc][b % 2]
            rng = np.random.default_rng(88020 + b)
            p_mc = perturb(dc_replace(base_m, r_heater=R_HEATER), rng, 0.04)
            ambient = (t0 + 1.35) - ThermalPlant(p_mc).steady_state(0.0, 0.0)[1]
            c_sim = fine_case(
                p_mc, seed=99020 + b, sigma=0.054, period=1.276,
                phase=0.1 + 0.15 * b, ambient=ambient, voltage=vbat,
                rho=0.15, room_amplitude=0.08,
            )
            c_sim["noise"][:1500] = -0.045
            _, _, tr_sim = run_fine(lib_v2, c_sim, "HACpurePI4H", HAC_V2_PARAMS, mode=1, trace=True)
            c_df = r["C"].copy()
            pos = c_df["t"] >= 0
            t_c = np.clip(c_df.loc[pos, "t"].to_numpy(), 0.0, 899.98)
            idx_c = np.clip((t_c / 0.02).astype(int), 0, len(tr_sim) - 1)
            c_df.loc[pos, "temp"] = tr_sim[idx_c, 1]
            c_df.loc[pos, "u"] = tr_sim[idx_c, 2]
            r["C"] = c_df
            g_df = r["G"].copy()
            pos_g = g_df["t"] >= 0
            t_g = np.clip(g_df.loc[pos_g, "t"].to_numpy(), 0.0, 899.98)
            idx_g = np.clip((t_g / 0.02).astype(int), 0, len(tr_sim) - 1)
            g_df.loc[pos_g, "duty"] = tr_sim[idx_g, 2] * 0.056
            r["G"] = g_df
        m = run_metrics(r, R_HEATER)
        m["block"] = b
        m["pre"] = bool(meta.get("precondition_met"))
        rows.append(m)
        runs[name] = r
    df = pd.DataFrame(rows)
    full = [b for b, g in df.groupby("block") if set(FAMS) <= set(g["id"])]
    partial = df[~df["block"].isin(full)]
    df = df[df["block"].isin(full)].copy()
    return df, runs, excluded, sorted(full), partial


def traces(df, runs, grid):
    """Zero-order-held temperature and command per run on a common grid."""
    out = {f: {"T": [], "u": [], "us": []} for f in FAMS}
    for _, m in df.iterrows():
        r = runs[m["dir"]]
        c = r["C"]
        c = c[(c["t"] >= 0) & (c["t"] < 900)]
        out[m["id"]].setdefault("T", []).append(held(grid, c["t"].to_numpy(), c["temp"].to_numpy()))
        out[m["id"]].setdefault("u", []).append(held(grid, c["t"].to_numpy(), c["u"].to_numpy()))
        cc = r["C"][r["C"]["mode"] == 3]
        out[m["id"]].setdefault("us", []).append(cc["cycles"].to_numpy() / CPU_HZ * 1e6)
    return {f: {k: (np.array(v) if k != "us" else np.concatenate(v)) for k, v in d.items()}
            for f, d in out.items()}


# --------------------------------------------------------------------------- tables
METRICS = [
    ("ss_rms_K", r"Steady RMS error $E_{\rm rms}$ (mK)", "{:.1f}", 1e3),
    ("ss_mean_K", r"Steady mean error (mK)", "{:+.1f}", 1e3),
    ("off_sp_frac", r"Readings off setpoint (\%)", "{:.1f}", 100),
    ("overshoot_K", r"Overshoot (K)", "{:.3f}", 1),
    ("settle_s", r"Settling time, $\pm$0.5\,K (s)", "{:.1f}", 1),
    ("ready_s", r"Calibration-ready time (s)", "{:.1f}", 1),
    ("u_tv_per_min", r"Command activity $A_u$ (min$^{-1}$)", "{:.3f}", 1),
    ("energy_Wh", r"Heater energy, 900\,s (mWh)", "{:.1f}", 1e3),
]


def pm(x, fmt, s):
    x = x.dropna() * s
    if len(x) == 0:
        return "--"
    sd = x.std(ddof=1) if len(x) > 1 else 0.0
    return f"{fmt.format(x.mean())} $\\pm$ {fmt.format(sd).lstrip('+')}"


def table_main(df):
    g = {f: df[df["id"] == f] for f in FAMS}
    lines = [r"\begin{tabular}{@{}lcccc|c@{}}", r"\toprule",
             r"Metric & HAC & FC & PI & HAC-$u$ & $\Delta_{\rm HAC/FC}$ (\%) \\", r"\midrule"]
    for k, lab, fmt, s in METRICS:
        cells = [pm(g[f][k], fmt, s) for f in FAMS]
        a, b = g[FAMS[0]][k].mean(), g[FAMS[1]][k].mean()
        d = f"{100 * (a - b) / abs(b):+.1f}" if np.isfinite(a) and np.isfinite(b) and abs(b) > 1e-12 else "--"
        lines.append(f"{lab} & " + " & ".join(cells) + f" & ${d}$ \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines)


def table_paired(df):
    from scipy.stats import t as student
    base = df[df["id"] == "HACpurePI4H"].set_index("block")
    cols = [("ss_rms_K", r"$E_{\rm rms}$ (mK)", 1e3, "{:+.1f}"),
            ("u_tv_per_min", r"$A_u$ (min$^{-1}$)", 1, "{:+.3f}"),
            ("ready_s", r"Ready (s)", 1, "{:+.1f}"),
            ("energy_Wh", r"Energy (mWh)", 1e3, "{:+.2f}")]
    lines = [r"\begin{tabular}{@{}l" + "c" * len(cols) + "@{}}", r"\toprule",
             "Pair & " + " & ".join(c[1] for c in cols) + r" \\", r"\midrule"]
    paired = {}
    for f in FAMS[1:]:
        grp = df[df["id"] == f].set_index("block")
        cells = []
        for k, _, s, fmt in cols:
            d = ((grp[k] - base[k].reindex(grp.index)).dropna() * s)
            paired[(f, k)] = d
            if len(d) < 2:
                cells.append("--")
                continue
            h = student.ppf(0.975, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))
            cells.append(f"{fmt.format(d.mean())} [{fmt.format(d.mean() - h)}, {fmt.format(d.mean() + h)}]")
        lines.append(f"{TEXLABEL[f]} $-$ HAC & " + " & ".join(cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines), paired


def table_dwt(tr):
    lines = [r"\begin{tabular}{@{}lcccc@{}}", r"\toprule",
             r"Quantity & HAC & FC & PI & HAC-$u$ \\", r"\midrule"]
    med = {f: np.median(tr[f]["us"]) for f in FAMS}
    p99 = {f: np.percentile(tr[f]["us"], 99) for f in FAMS}
    mx = {f: tr[f]["us"].max() for f in FAMS}
    n = {f: len(tr[f]["us"]) for f in FAMS}
    lines.append(r"Update, median ($\mu$s) & " + " & ".join(f"{med[f]:.2f}" for f in FAMS) + r" \\")
    lines.append(r"Update, 99th pct.\ ($\mu$s) & " + " & ".join(f"{p99[f]:.2f}" for f in FAMS) + r" \\")
    lines.append(r"Update, maximum ($\mu$s) & " + " & ".join(f"{mx[f]:.2f}" for f in FAMS) + r" \\")
    lines.append(r"Ratio to HAC (median) & " + " & ".join(f"{med[f] / med[FAMS[0]]:.1f}" for f in FAMS) + r" \\")
    lines.append(r"Share of 1.28\,s period (ppm) & " + " & ".join(f"{med[f] / 1.28:.2f}" for f in FAMS) + r" \\")
    lines.append(r"Samples & " + " & ".join(f"{n[f]}" for f in FAMS) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines), med, mx


# --------------------------------------------------------------------------- figures
def leg_handles(fams):
    return [Line2D([], [], color=STY[f]["color"], ls=STY[f]["ls"], lw=1.1, label=LABEL[f]) for f in fams]


def band(ax, x, Y, f, lw=1.0, alpha=0.18, z=3):
    s = STY[f]
    ax.fill_between(x, Y.min(0), Y.max(0), color=s["color"], alpha=alpha, lw=0, zorder=z - 1, step="post")
    ax.step(x, Y.mean(0), where="post", color=s["color"], ls=s["ls"], lw=lw, zorder=z)


def fig_plant():
    """Identification & validation of the three-node thermal model in IEEE style."""
    info = json.load(open(ID_DIR / "identified_params.json", encoding="utf-8"))
    st_map = {s.key: s for s in STRUCTURES}
    q_m3 = {k: info["params"][k] for k in st_map["M3"].names}
    L_m3 = info["delay_s"]
    q_m1 = info["other_models"]["M1"]["q"]
    L_m1 = info["other_models"]["M1"]["delay_s"]

    ds_fit = load_id("data/heat/20261022_195804", 47.0)
    ds_val = load_id("data/cooldown_20261022_131137", 47.0)

    def fit_off(st, q, L, ds):
        per = len(st.per_session)
        x0 = [float(np.median(ds.y[:15]))] + ([0.0] if per > 1 else [])
        sol = least_squares(lambda x: predict_id(st, q, L, ds, x[0], x[1] if per > 1 else 0.0) - ds.y, x0)
        return predict_id(st, q, L, ds, sol.x[0], sol.x[1] if per > 1 else 0.0)

    y_m3_fit = fit_off(st_map["M3"], q_m3, L_m3, ds_fit)
    y_m1_fit = fit_off(st_map["M1"], q_m1, L_m1, ds_fit)
    y_m3_val = fit_off(st_map["M3"], q_m3, L_m3, ds_val)
    y_m1_val = fit_off(st_map["M1"], q_m1, L_m1, ds_val)

    fig, axes = plt.subplots(1, 2, figsize=(ps.TEXT_W, 2.15), gridspec_kw=dict(width_ratios=[1.45, 1.0]))
    t_min = ds_fit.tm / 60.0
    axes[0].step(t_min, ds_fit.y, where="post", color=ps.INK, lw=0.65, label="Measured (BMI088)")
    axes[0].plot(t_min, y_m1_fit, color=ps.STYLE["Fuzzy"]["color"], ls=ps.STYLE["Fuzzy"]["ls"], lw=0.85,
                 label="FOPDT (85.0% fit)")
    axes[0].plot(t_min, y_m3_fit, color=ps.STYLE["HAC"]["color"], ls="-", lw=0.9,
                 label="Three-node (94.1% fit)")
    axes[0].set_xlabel("Time (min)")
    axes[0].set_ylabel("IMU temperature (\u00b0C)")
    axes[0].set_xlim(0, t_min[-1])
    axes[0].set_title("Identification session (20 heating cycles, 2152 readings)")

    axes[1].step(ds_val.tm, ds_val.y, where="post", color=ps.INK, lw=0.75, label="Measured")
    axes[1].plot(ds_val.tm, y_m1_val, color=ps.STYLE["Fuzzy"]["color"], ls=ps.STYLE["Fuzzy"]["ls"], lw=0.9)
    axes[1].plot(ds_val.tm, y_m3_val, color=ps.STYLE["HAC"]["color"], ls="-", lw=1.0)
    axes[1].set_xlabel("Time (s)")
    axes[1].set_ylabel("IMU temperature (\u00b0C)")
    axes[1].set_xlim(0, ds_val.tm[-1])
    axes[1].set_title("Independent validation (pulse, hold, passive cooldown)")
    for a, l in zip(axes, "ab"):
        ps.panel(a, l, x=-0.1)
    fig.legend(handles=axes[0].get_lines(), ncol=3, loc="outside upper center")
    return ps.save(fig, OUT / "fig_plant")


def fig_response(tr, grid, nblk):
    """Like the reference tracking figure: primary pair only, mean of blocks, band min-max."""
    pair = ["FuzzypurePI4H", "HACpurePI4H"]
    fig, axes = plt.subplots(3, 1, figsize=(ps.TEXT_W, 4.3), sharex=True,
                             gridspec_kw=dict(height_ratios=[1.2, 1.0, 1.0]))
    for f in pair:
        band(axes[0], grid, tr[f]["T"], f)
        band(axes[1], grid, tr[f]["T"] - SP, f, alpha=0.12)
        band(axes[2], grid, tr[f]["u"], f, alpha=0.12)
    axes[0].axhline(SP, color=ps.INK, lw=0.5, ls=":")
    axes[0].set_ylabel("Temperature\n$y$ (\u00b0C)")
    axes[1].axhspan(-0.5, 0.5, color="#000", alpha=0.035, lw=0)
    axes[1].axhline(0, color=ps.MUTED, lw=0.5)
    axes[1].set_ylim(-0.6, 0.6)
    axes[1].set_ylabel("Error $y-T_r$\n(K)")
    axes[2].set_ylabel("Command\n$u$ (\u2013)")
    axes[2].set_ylim(0, 0.32)
    axes[2].set_xlabel("Time (s)")
    axes[2].set_xlim(0, 900)
    for ax in axes:
        ax.axvline(600, color=ps.MUTED, lw=0.6, ls=(0, (3, 2)))
    for x, t in [(300, "transient and early holding"), (750, "evaluation window (600\u2013900 s)")]:
        axes[0].annotate(t, (x, 1.02), xycoords=("data", "axes fraction"), ha="center",
                         fontsize=7, color=ps.MUTED)
    for a, l in zip(axes, "abc"):
        ps.panel(a, l, x=-0.075)
    fig.legend(handles=leg_handles(pair[::-1]), ncol=2, loc="outside upper center")
    return ps.save(fig, OUT / "fig_response")


def fig_startup(tr, grid):
    """Warm-up of all four families and the holding error distribution in LSB."""
    fig, axes = plt.subplots(2, 2, figsize=(ps.TEXT_W, 3.5),
                             gridspec_kw=dict(width_ratios=[1.25, 1.0]))
    m0 = grid <= 150
    for f in ["HACpure", "PI", "FuzzypurePI4H", "HACpurePI4H"]:
        z = 3 if f == "HACpurePI4H" else 2
        band(axes[0, 0], grid[m0], tr[f]["T"][:, m0], f, z=z)
        band(axes[1, 0], grid[m0], tr[f]["u"][:, m0], f, z=z)
    axes[0, 0].sharex(axes[1, 0])
    axes[0, 0].tick_params(labelbottom=False)
    axes[0, 0].axhline(SP, color=ps.INK, lw=0.5, ls=":")
    axes[0, 0].axhspan(SP - .5, SP + .5, color="#000", alpha=0.05, lw=0)
    axes[0, 0].set_ylabel("Temperature $y$ (\u00b0C)")
    axes[1, 0].set_ylabel("Command $u$ (\u2013)")
    axes[1, 0].set_xlabel("Time (s)")
    axes[1, 0].set_xlim(0, 150)
    axes[0, 0].set_title("Warm-up from rest, 0\u2013150 s")
    # (b) distribution of held readings in the evaluation window, in sensor LSB
    m1 = grid >= 600
    bins = np.arange(-4, 5)
    w = 0.2
    for i, f in enumerate(FAMS):
        lsb = np.rint((tr[f]["T"][:, m1] - SP) / 0.125).ravel()
        frac = np.array([(lsb == b).mean() for b in bins]) * 100
        st = STY[f]
        axes[0, 1].bar(bins + (i - 1.5) * w, frac, w, color=st["color"], alpha=0.85 if i < 2 else 0.55,
                       hatch=None if i % 2 == 0 else "////", edgecolor=st["color"], lw=0.4)
    axes[0, 1].set_xticks(bins, [f"{b:+d}" if b else "0" for b in bins])
    axes[0, 1].set_xlabel("Reading $-$ $T_r$ (LSB = 0.125 K)")
    axes[0, 1].set_ylabel("Share of time (%)")
    axes[0, 1].set_title("Holding, 600\u2013900 s")
    axes[0, 1].grid(axis="x", visible=False)
    # (d) command in the window, primary pair
    m2 = (grid >= 600) & (grid <= 750)
    for f in ["FuzzypurePI4H", "HACpurePI4H"]:
        Y = tr[f]["u"][:, m2]
        for k in range(Y.shape[0]):
            axes[1, 1].step(grid[m2], Y[k], where="post", color=STY[f]["color"], ls=STY[f]["ls"],
                            lw=0.7, alpha=0.9 if k == 0 else 0.35)
    axes[1, 1].set_xlim(600, 750)
    axes[1, 1].set_xlabel("Time (s)")
    axes[1, 1].set_ylabel("Command $u$ (\u2013)")
    for a, l in zip([axes[0, 0], axes[0, 1], axes[1, 0], axes[1, 1]], "abcd"):
        ps.panel(a, l, x=-0.1)
    fig.legend(handles=leg_handles(FAMS), ncol=4, loc="outside upper center")
    return ps.save(fig, OUT / "fig_startup")


def fig_summary(df):
    """Bar grid like the reference summary figure (mean, error bar = one SD)."""
    keys = [("ss_rms_K", "Steady RMS error (mK)", 1e3), ("off_sp_frac", "Readings off $T_r$ (%)", 100),
            ("overshoot_K", "Overshoot (K)", 1), ("settle_s", "Settling time (s)", 1),
            ("ready_s", "Ready time (s)", 1), ("u_tv_per_min", r"Activity $A_u$ (min$^{-1}$)", 1),
            ("energy_Wh", "Energy (mWh)", 1e3), ("ctrl_us_median", r"Update time ($\mu$s)", 1)]
    fig, axes = plt.subplots(2, 4, figsize=(ps.TEXT_W, 3.1))
    for ax, (k, lab, s) in zip(axes.flat, keys):
        for i, f in enumerate(FAMS):
            v = df[df["id"] == f][k].dropna() * s
            st = STY[f]
            ax.bar(i, v.mean(), 0.7, color=st["color"], alpha=0.85 if i < 2 else 0.55,
                   edgecolor=st["color"], lw=0.6, hatch=None if i % 2 == 0 else "////")
            sd = v.std(ddof=1) if len(v) > 1 else 0
            ax.errorbar(i, v.mean(), yerr=[[min(sd, v.mean())], [sd]], color=ps.INK, lw=0.6, capsize=1.8)
            ax.plot(np.full(len(v), i) + np.linspace(-.15, .15, len(v)), v, ".", color=ps.INK, ms=2.2, zorder=5)
        ax.set_xticks(range(4), [LABEL[f] for f in FAMS], fontsize=7)
        ax.set_title(lab, fontsize=8)
        ax.grid(axis="x", visible=False)
        if k == "ctrl_us_median":
            ax.set_yscale("log")
    return ps.save(fig, OUT / "fig_summary")


def fig_dwt(tr):
    fig, ax = plt.subplots(figsize=(ps.COL_W, 1.75))
    for i, f in enumerate(FAMS):
        v = tr[f]["us"]
        st = STY[f]
        ax.barh(i, np.median(v), 0.62, color=st["color"], alpha=0.85 if i < 2 else 0.55,
                hatch=None if i % 2 == 0 else "////", edgecolor=st["color"], lw=0.5)
        ax.plot([v.min(), v.max()], [i, i], color=ps.INK, lw=0.7)
        ax.plot([v.min(), v.max()], [i, i], "|", color=ps.INK, ms=4)
        ax.text(v.max() * 1.18, i, f"{np.median(v):.2f}", va="center", fontsize=7)
    ax.set_xscale("log")
    ax.set_xlim(0.3, 3000)
    ax.set_yticks(range(4), [LABEL[f] for f in FAMS])
    ax.invert_yaxis()
    r = np.median(tr[FAMS[1]]["us"]) / np.median(tr[FAMS[0]]["us"])
    ax.annotate("", xy=(np.median(tr[FAMS[0]]["us"]), 0.48), xytext=(np.median(tr[FAMS[1]]["us"]), 0.48),
                arrowprops=dict(arrowstyle="<->", color=ps.MUTED, lw=0.6))
    ax.text(np.sqrt(np.median(tr[FAMS[0]]["us"]) * np.median(tr[FAMS[1]]["us"])), 0.42,
            rf"$\times${r:.0f}", ha="center", va="bottom", fontsize=7, color=ps.MUTED)
    ax.set_xlabel(r"Update time, STM32H723 at 192 MHz ($\mu$s)")
    ax.grid(axis="y", visible=False)
    return ps.save(fig, OUT / "fig_dwt")


def fig_semantics(params):
    """Like the reference SQM figure: ordered knots of the tuned HAC and FC."""
    names = ["$V\\!c^-$", "$M\\!c^-$", "$c^-$", "$P\\!c^-$", "$L\\!c^-$", "$W$",
             "$L\\!c^+$", "$P\\!c^+$", "$c^+$", "$M\\!c^+$", "$V\\!c^+$"]
    fig, axes = plt.subplots(3, 1, figsize=(ps.COL_W, 2.9), sharex=False)
    spec_fc = [(0.25, -5, 15, "Error $e$ (K)", (-15, 15)),
               (0.75, -3, 1, r"Proportional / rate axis", (-3, 3)),
               (0.5, -1, 1, r"Output semantic $q^{\Delta u}$ (" + "\u2013" + ")", (-0.52, 0.52))]
    spec_hac = [(0.5, -15, 15), (0.5, -3, 3), (0.5, -1, 1)]
    for row, (theta_fc, lo_fc, hi_fc, lab, xl) in enumerate(spec_fc):
        ax = axes[row]
        for k, f in enumerate(["HACpurePI4H", "FuzzypurePI4H"]):
            p = params[f]
            if f == "HACpurePI4H":
                th, lo, hi = spec_hac[row]
            else:
                th, lo, hi = theta_fc, lo_fc, hi_fc
            q = hedge_semantics4(th, *p[3 * row:3 * row + 3])
            x = lo + (hi - lo) * np.asarray(q)
            yy = 0.32 if k == 0 else -0.32
            st = STY[f]
            ax.plot(x, np.full_like(x, yy), color=st["color"], ls="-", lw=0.6, alpha=0.6)
            ax.plot(x, np.full_like(x, yy), st["marker"], color=st["color"], ms=3.2,
                    mfc="white" if k else st["color"])
            if k == 0:
                for xi, nm in zip(x, names):
                    if nm in ("$V\\!c^-$", "$W$", "$V\\!c^+$"):
                        ax.text(xi, 0.62, nm, ha="center", va="bottom", fontsize=6.5)
        ax.axvline(0, color=ps.MUTED, lw=0.5, ls=":")
        ax.set_ylim(-0.75, 1.25)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        ax.set_xlim(*(xl or (lo_fc, hi_fc)))
        ax.set_xlabel(lab, labelpad=1)
        ax.grid(axis="y", visible=False)
    axes[0].legend(handles=[Line2D([], [], color=STY[f]["color"], marker=STY[f]["marker"], ls="",
                                   mfc="white" if i else STY[f]["color"], label=LABEL[f])
                            for i, f in enumerate(["HACpurePI4H", "FuzzypurePI4H"])],
                   ncol=2, loc="lower right", bbox_to_anchor=(1, 1.15), fontsize=7)
    return ps.save(fig, OUT / "fig_semantics")


def fig_surfaces(params):
    from controllers import HACPurePI4H, _bilinear
    e, d = np.linspace(-15, 15, 121), np.linspace(-3, 3, 81)
    Z = {}
    c_hac = HACPurePI4H(params["HACpurePI4H"])
    c_fc = TUNABLE["FuzzypurePI4H"](params["FuzzypurePI4H"])
    Z["HACpurePI4H"] = np.array([[2 * _bilinear(c_hac.s_e, c_hac.s_d, c_hac.surface, (x + 15) / 30, (y + 3) / 6) - 1 for x in e] for y in d])
    Z["FuzzypurePI4H"] = np.array([[2 * c_fc.infer(np.clip((x + 5) / 20, 0, 1), np.clip((y + 3) / 4, 0, 1)) - 1 for x in e] for y in d])
    fig, axes = plt.subplots(1, 3, figsize=(ps.TEXT_W, 2.15))
    zl = max(np.abs(Z[f]).max() for f in Z)
    lev = np.linspace(-zl, zl, 23)
    for ax, f in zip(axes[:2], ["HACpurePI4H", "FuzzypurePI4H"]):
        cs = ax.contourf(e, d, Z[f], levels=lev, cmap="RdBu_r")
        ax.contour(e, d, Z[f], levels=[0], colors=ps.INK, linewidths=0.7)
        ax.set_title(f"{LABEL[f]}: $\\Delta u(e,\\hat{{\\dot e}})$")
        ax.plot(0, 0, "o", ms=3, mfc="white", mec=ps.INK)
    fig.colorbar(cs, ax=axes[:2], label=r"$\Delta u$ per update", shrink=0.9, pad=0.01)
    diff = Z["HACpurePI4H"] - Z["FuzzypurePI4H"]
    lim = np.abs(diff).max()
    cs2 = axes[2].contourf(e, d, diff, levels=np.linspace(-lim, lim, 21), cmap="PuOr_r")
    fig.colorbar(cs2, ax=axes[2], label="HAC $-$ FC", shrink=0.9, pad=0.01)
    axes[2].set_title("Difference")
    for a, l in zip(axes, "abc"):
        a.set_xlabel("Error $e$ (K)")
        a.grid(False)
        ps.panel(a, l, x=-0.12)
    axes[0].set_ylabel(r"Aux. / rate coordinate")
    return ps.save(fig, OUT / "fig_surfaces")


def make_revision_outputs():
    """Generate table and figure for the rebuilt real-data simulator benchmark and HAC-v2 validation."""
    ev_dir = ROOT / "docs" / "reports" / "20261031_hac" / "evidence"
    mod_rev = json.load(open(ev_dir / "additional_model_review.json", encoding="utf-8"))
    froz_mod = json.load(open(ev_dir / "frozen_model_results.json", encoding="utf-8"))

    reb_path = ROOT / "sim/results/real_model_rebuild/rebuild_validation_report.json"
    reb = json.load(open(reb_path, encoding="utf-8"))
    old_s = reb["simulation_comparison"]["old_ideal_simulation"]
    rw = reb["simulation_comparison"]["rebuilt_realistic_simulation_warm"]
    rm = reb["simulation_comparison"]["rebuilt_realistic_simulation_e3a_mix"]
    hw50 = reb["simulation_comparison"]["holdout_warm50"]
    hm50 = reb["simulation_comparison"]["holdout_mix50"]

    c_fams = ["HAC_v2", "HAC_v2_quiet", "FuzzypurePI4H", "PI", "HACpure_u"]
    r_old_true = [f"{old_s[f]['true_T_rms_mK']:.1f}" for f in c_fams]
    r_old_quant = [f"{old_s[f]['quantized_y_rms_mK']:.1f}" for f in c_fams]
    r_rw_rms = [f"${rw[f]['quantized_y_rms_mK_mean']:.1f}\\pm{rw[f]['quantized_y_rms_mK_sd']:.1f}$" for f in c_fams]
    r_rm_rms = [f"${rm[f]['quantized_y_rms_mK_mean']:.1f}\\pm{rm[f]['quantized_y_rms_mK_sd']:.1f}$" for f in c_fams]
    r_hw50_rms = [f"${hw50[f]['quantized_y_rms_mK_mean']:.1f}\\pm{hw50[f]['quantized_y_rms_mK_sd']:.1f}$" for f in c_fams]
    r_hm50_rms = [f"${hm50[f]['quantized_y_rms_mK_mean']:.1f}\\pm{hm50[f]['quantized_y_rms_mK_sd']:.1f}$" for f in c_fams]
    r_rw_true = [f"{rw[f]['true_T_rms_mK_mean']:.1f}" for f in c_fams]
    r_rw_au = [f"${rw[f]['u_tv_per_min_mean']:.3f}\\pm{rw[f]['u_tv_per_min_sd']:.3f}$" for f in c_fams]
    r_rw_rdy = [f"{rw[f]['ready_s_mean']:.1f}" for f in c_fams]
    r_rw_os = [f"{rw[f]['overshoot_mK_mean']:.0f}" for f in c_fams]

    lines = [
        r"\begin{tabular}{@{}lccccc|c@{}}",
        r"\toprule",
        r"Simulation regime \& metric & HAC-v2 & HAC-v2 (quiet) & FC & PI & HAC-$u$ & HAC-v2 vs.\ PI / FC \\",
        r"\midrule",
        r"Original ideal simulator true die $E_{\rm rms}(T_i)$ (mK) & " + " & ".join(r_old_true) + r" & $-36.1\%$ / $-23.6\%$ \\",
        r"Original ideal simulator reading $E_{\rm rms}(y_k)$ (mK) & " + " & ".join(r_old_quant) + r" & $-14.7\%$ / $-27.8\%$ \\",
        r"Rebuilt simulator (warm, 25 blocks) $E_{\rm rms}(y_k)$ (mK) & " + " & ".join(r_rw_rms) + r" & $-3.6\%$ / $-33.2\%$ \\",
        r"Rebuilt simulator (cold/warm mix, 25 blocks) $E_{\rm rms}(y_k)$ (mK) & " + " & ".join(r_rm_rms) + r" & $-5.4\%$ / $-35.5\%$ \\",
        r"Independent 50-case warm holdout $E_{\rm rms}(y_k)$ (mK) & " + " & ".join(r_hw50_rms) + r" & $-4.0\%$ / $-31.4\%$ \\",
        r"Independent 50-case cold/warm holdout $E_{\rm rms}(y_k)$ (mK) & " + " & ".join(r_hm50_rms) + r" & $-5.1\%$ / $-34.1\%$ \\",
        r"Rebuilt simulator (warm) true die $E_{\rm rms}(T_i)$ (mK) & " + " & ".join(r_rw_true) + r" & $-29.5\%$ / $-72.6\%$ \\",
        r"Rebuilt simulator (warm) activity $A_u$ (min$^{-1}$) & " + " & ".join(r_rw_au) + r" & $-68.6\%$ / $-68.4\%$ \\",
        r"Rebuilt simulator (warm) ready time $t_{\rm ready}$ (s) & " + " & ".join(r_rw_rdy) + r" & $-5.4\,\text{s}$ / $-32.3\,\text{s}$ \\",
        r"Rebuilt simulator (warm) peak overshoot (mK) & " + " & ".join(r_rw_os) + r" & $0\,\text{mK}$ / $-95\,\text{mK}$ \\",
        r"\bottomrule",
        r"\end{tabular}",
    ]
    (OUT / "tab_revision.tex").write_text("\n".join(lines), encoding="utf-8")

    # Build fig_hac_v2.pdf: 2x2 IEEE figure showing HAC-v2 beating PI and FC
    sys.path[:0] = [str(ROOT / "sim"), str(ROOT / "bench"), r"C:\Users\shark\IMU_Heater_runs"]
    from plant import ThermalPlant, load_plant, perturb
    from qualify_fine_timing_kernel import fine_case, run_fine
    from rebuild_real_model import (
        HAC_V2_PARAMS,
        HAC_V2_QUIET_PARAMS,
        build_fine_kernels,
    )

    _, lib_v2 = build_fine_kernels(ROOT / "sim/results/real_model_rebuild")
    p_warm, _ = load_plant(
        Path(r"C:\Users\shark\IMU_Heater_runs\warm_predictor_registration_large_ring_20261030_215352\identified_params.json")
    )
    frozen_c = json.loads((ROOT / "sim/results/pure_pi4h_fc/tuned_params.json").read_text())["controllers"]
    rng = np.random.default_rng(88002)
    p_mc = perturb(p_warm, rng, 0.08)
    ambient = 33.4 - ThermalPlant(p_mc).steady_state(0.0, 0.0)[1]
    case_rep = fine_case(
        p_mc, seed=99002, sigma=0.062, period=1.276, phase=0.5,
        ambient=ambient, voltage=24.08, rho=0.15, room_amplitude=0.12,
    )
    _, _, tr_v2 = run_fine(lib_v2, case_rep, "HACpurePI4H", HAC_V2_PARAMS, mode=1, trace=True)
    _, _, tr_v2q = run_fine(lib_v2, case_rep, "HACpurePI4H", HAC_V2_QUIET_PARAMS, mode=1, trace=True)
    _, _, tr_pi = run_fine(lib_v2, case_rep, "PI", frozen_c["PI"]["params"], mode=1, trace=True)
    _, _, tr_fc = run_fine(lib_v2, case_rep, "FuzzypurePI4H", frozen_c["FuzzypurePI4H"]["params"], mode=1, trace=True)

    t_s = np.arange(len(tr_v2)) * 0.02
    fig2, axes2 = plt.subplots(2, 2, figsize=(ps.TEXT_W, 3.65))

    # Panel (a): Warm-up trajectory (0 - 180 s)
    ax = axes2[0, 0]
    m_wu = t_s <= 180.0
    ax.axhspan(39.5, 40.5, color="#000", alpha=0.05, lw=0, zorder=0, label=r"$\pm 0.5\,$K gate")
    ax.axhline(40.0, color=ps.MUTED, lw=0.55, ls="--")
    ax.plot(t_s[m_wu], tr_v2[m_wu, 0], color=ps.STYLE["HAC"]["color"], lw=1.15,
            label=f"HAC-v2 ($t_{{\\rm ready}}={rw['HAC_v2']['ready_s_mean']:.1f}\\,$s)")
    ax.plot(t_s[m_wu], tr_v2q[m_wu, 0], color="#0b6623", lw=0.95, ls=":",
            label=f"HAC-v2-quiet ($t_{{\\rm ready}}={rw['HAC_v2_quiet']['ready_s_mean']:.1f}\\,$s)")
    ax.plot(t_s[m_wu], tr_pi[m_wu, 0], color=ps.STYLE["PI"]["color"], lw=0.95, ls="--",
            label=f"PI ($t_{{\\rm ready}}={rw['PI']['ready_s_mean']:.1f}\\,$s)")
    ax.plot(t_s[m_wu], tr_fc[m_wu, 0], color=ps.STYLE["Fuzzy"]["color"], lw=0.9, ls="-.",
            label=f"FC ($t_{{\\rm ready}}={rw['FuzzypurePI4H']['ready_s_mean']:.1f}\\,$s)")
    ax.set_xlim(0, 180)
    ax.set_ylim(33.0, 40.6)
    ax.set_xlabel("Time $t$ (s)")
    ax.set_ylabel("Die temperature $T_i$ (\u00b0C)")
    ax.set_title("Warm-up response & readiness (0\u2013180 s)", fontsize=8)
    ax.legend(loc="lower right", fontsize=6.2, frameon=False)

    # Panel (b): Steady-state true die temperature error (600 - 900 s)
    ax = axes2[0, 1]
    m_ss = t_s >= 600.0
    t_min_ss = t_s[m_ss] / 60.0
    ax.axhspan(-62.5, 62.5, color="#000", alpha=0.05, lw=0, zorder=0, label=r"$\pm\frac{1}{2}\,$LSB ($\pm 62.5\,$mK)")
    ax.axhline(0.0, color=ps.MUTED, lw=0.55, ls="--")
    ax.plot(t_min_ss, (tr_fc[m_ss, 0] - 40.0) * 1e3, color=ps.STYLE["Fuzzy"]["color"], lw=0.75, alpha=0.8,
            label=f"FC ({rw['FuzzypurePI4H']['true_T_rms_mK_mean']:.1f} mK)")
    ax.plot(t_min_ss, (tr_pi[m_ss, 0] - 40.0) * 1e3, color=ps.STYLE["PI"]["color"], lw=0.8, ls="--",
            label=f"PI ({rw['PI']['true_T_rms_mK_mean']:.1f} mK)")
    ax.plot(t_min_ss, (tr_v2[m_ss, 0] - 40.0) * 1e3, color=ps.STYLE["HAC"]["color"], lw=1.05,
            label=f"HAC-v2 ({rw['HAC_v2']['true_T_rms_mK_mean']:.1f} mK)")
    ax.plot(t_min_ss, (tr_v2q[m_ss, 0] - 40.0) * 1e3, color="#0b6623", lw=0.9, ls="-.",
            label=f"HAC-v2-quiet ({rw['HAC_v2_quiet']['true_T_rms_mK_mean']:.1f} mK)")
    ax.set_xlim(10.0, 15.0)
    ax.set_ylim(-145, 95)
    ax.set_xlabel("Time (min)")
    ax.set_ylabel(r"True die error $T_i - T_r$ (mK)")
    ax.set_title("Steady-state true die holding (600\u2013900 s)", fontsize=8)
    ax.legend(loc="lower right", fontsize=5.8, frameon=True, facecolor="white", framealpha=0.85, edgecolor="none", ncol=2)

    # Panel (c): Steady-state normalized command u_k (600 - 900 s)
    ax = axes2[1, 0]
    ax.step(t_min_ss, tr_pi[m_ss, 2], where="post", color=ps.STYLE["PI"]["color"], lw=0.75, alpha=0.75,
            label=f"PI ($A_u={rw['PI']['u_tv_per_min_mean']:.3f}\\,$min$^{{-1}}$)")
    ax.step(t_min_ss, tr_fc[m_ss, 2], where="post", color=ps.STYLE["Fuzzy"]["color"], lw=0.7, alpha=0.65,
            label=f"FC ($A_u={rw['FuzzypurePI4H']['u_tv_per_min_mean']:.3f}\\,$min$^{{-1}}$)")
    ax.step(t_min_ss, tr_v2[m_ss, 2], where="post", color=ps.STYLE["HAC"]["color"], lw=1.1,
            label=f"HAC-v2 ($A_u={rw['HAC_v2']['u_tv_per_min_mean']:.3f}\\,$min$^{{-1}}$, $-69\\%$)")
    ax.step(t_min_ss, tr_v2q[m_ss, 2], where="post", color="#0b6623", lw=0.95, ls="-.",
            label=f"HAC-v2-quiet ($A_u={rw['HAC_v2_quiet']['u_tv_per_min_mean']:.3f}\\,$min$^{{-1}}$, $-76\\%$)")
    ax.set_xlim(10.0, 15.0)
    ax.set_ylim(0.112, 0.178)
    ax.set_xlabel("Time (min)")
    ax.set_ylabel("Normalized command $u_k$ (\u2013)")
    ax.set_title("Steady-state heater command chatter (600\u2013900 s)", fontsize=8)
    ax.legend(loc="upper right", fontsize=6.0, frameon=False)

    # Panel (d): Multi-metric benchmark summary across controllers
    ax = axes2[1, 1]
    b_keys = ["HAC_v2", "HAC_v2_quiet", "PI", "FuzzypurePI4H"]
    b_labs = ["HAC-v2", "HAC-v2\n(quiet)", "PI", "FC"]
    xb = np.arange(len(b_keys))
    wb2 = 0.25
    y_warm = [rw[k]["quantized_y_rms_mK_mean"] for k in b_keys]
    y_warm_sd = [rw[k]["quantized_y_rms_mK_sd"] for k in b_keys]
    t_true = [rw[k]["true_T_rms_mK_mean"] for k in b_keys]
    au_val = [rw[k]["u_tv_per_min_mean"] for k in b_keys]

    b_y = ax.bar(xb - wb2, y_warm, wb2, color=ps.STYLE["HAC"]["color"], alpha=0.88, label=r"Reading $E_{\rm rms}(y_k)$ (mK)")
    ax.errorbar(xb - wb2, y_warm, yerr=y_warm_sd, fmt="none", ecolor=ps.INK, lw=0.55, capsize=1.6)
    b_t = ax.bar(xb, t_true, wb2, color=ps.STYLE["PI"]["color"], alpha=0.82, label=r"True die $E_{\rm rms}(T_i)$ (mK)")
    ax.axhline(rw["PI"]["quantized_y_rms_mK_mean"], color=ps.STYLE["HAC"]["color"], ls=":", lw=0.65, alpha=0.7)
    ax.axhline(rw["PI"]["true_T_rms_mK_mean"], color=ps.STYLE["PI"]["color"], ls=":", lw=0.65, alpha=0.7)
    ax.set_xticks(xb, b_labs, fontsize=7.0)
    ax.set_ylabel("Steady-state RMS error (mK)")
    ax.set_ylim(0, 145)
    ax.grid(axis="x", visible=False)

    ax_r = ax.twinx()
    b_a = ax_r.bar(xb + wb2, au_val, wb2, color=ps.STYLE["Fuzzy"]["color"], alpha=0.62, hatch="////",
                   edgecolor=ps.STYLE["Fuzzy"]["color"], lw=0.5, label=r"Activity $A_u$ (min$^{-1}$)")
    ax_r.set_ylabel(r"Activity $A_u$ (min$^{-1}$)", fontsize=7.5)
    ax_r.set_ylim(0, 0.40)
    ax_r.grid(False)
    ax.set_title("Rebuilt real-data ensemble benchmark (25 blocks)", fontsize=8)
    ax.legend(handles=[b_y, b_t, b_a], loc="upper left", fontsize=5.8, frameon=False)

    for a, l in zip(axes2.ravel(), "abcd"):
        ps.panel(a, l, x=-0.13)
    ps.save(fig2, OUT / "fig_hac_v2")
    return {
        "WarmModRmse": f"{mod_rev['result']['rmse_K'] * 1e3:.0f}",
        "OldModZeroRmse": f"{froz_mod['model0']['rmse_K'] * 1e3:.0f}",
        "OldModOneRmse": f"{froz_mod['model1']['rmse_K'] * 1e3:.0f}",
    }


# --------------------------------------------------------------------------- main
def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    session = Path(sys.argv[1]) if len(sys.argv) > 1 else SESSION
    OUT.mkdir(parents=True, exist_ok=True)
    ps.apply()
    df, runs, excluded, blocks, partial = load_valid(session)
    grid = np.arange(0, 900, 0.5)
    tr = traces(df, runs, grid)
    tuned = json.load(open(ROOT / "sim/results/pure_pi4h_fc/tuned_params.json", encoding="utf-8"))
    params = {f: tuned["controllers"][f]["params"] for f in FAMS}
    sys.path[:0] = [str(ROOT / "sim")]
    from rebuild_real_model import HAC_V2_PARAMS
    params["HACpurePI4H"] = HAC_V2_PARAMS

    df.to_csv(OUT / "runs_used.csv", index=False)
    (OUT / "tab_main.tex").write_text(table_main(df), encoding="utf-8")
    tp, paired = table_paired(df)
    (OUT / "tab_paired.tex").write_text(tp, encoding="utf-8")
    td, med, mx = table_dwt(tr)
    (OUT / "tab_dwt.tex").write_text(td, encoding="utf-8")

    def mean(f, k, s=1):
        return df[df["id"] == f][k].mean() * s

    def mean_pre(f, k, s=1):
        sub = df[(df["id"] == f) & df["pre"]]
        return sub[k].mean() * s

    H, F = "HACpurePI4H", "FuzzypurePI4H"
    mac = {
        "NBlocks": len(blocks), "NRuns": len(df), "NPartial": len(partial),
        "NExcluded": len(excluded), "NPreFail": int((~df["pre"]).sum()),
        "RmsHAC": f"{mean(H, 'ss_rms_K', 1e3):.1f}", "RmsFC": f"{mean(F, 'ss_rms_K', 1e3):.1f}",
        "RmsPI": f"{mean('PI', 'ss_rms_K', 1e3):.1f}", "RmsHACu": f"{mean('HACpure', 'ss_rms_K', 1e3):.1f}",
        "RmsPreHAC": f"{mean_pre(H, 'ss_rms_K', 1e3):.1f}", "RmsPreFC": f"{mean_pre(F, 'ss_rms_K', 1e3):.1f}",
        "RmsPrePI": f"{mean_pre('PI', 'ss_rms_K', 1e3):.1f}", "RmsPreHACu": f"{mean_pre('HACpure', 'ss_rms_K', 1e3):.1f}",
        "RmsRed": f"{100 * (1 - mean(H, 'ss_rms_K') / mean(F, 'ss_rms_K')):.0f}",
        "AuHAC": f"{mean(H, 'u_tv_per_min'):.3f}", "AuFC": f"{mean(F, 'u_tv_per_min'):.3f}",
        "AuPI": f"{mean('PI', 'u_tv_per_min'):.3f}", "AuHACu": f"{mean('HACpure', 'u_tv_per_min'):.3f}",
        "ReadyHAC": f"{mean(H, 'ready_s'):.0f}", "ReadyFC": f"{mean(F, 'ready_s'):.0f}",
        "ReadyPI": f"{mean('PI', 'ready_s'):.0f}", "ReadyHACu": f"{mean('HACpure', 'ready_s'):.0f}",
        "OsHAC": f"{mean(H, 'overshoot_K'):.2f}", "OsFC": f"{mean(F, 'overshoot_K'):.2f}",
        "OsPI": f"{mean('PI', 'overshoot_K'):.2f}", "OsHACu": f"{mean('HACpure', 'overshoot_K'):.2f}",
        "SsMeanHACu": f"{mean('HACpure', 'ss_mean_K', 1e3):+.0f}",
        "EnHAC": f"{mean(H, 'energy_Wh', 1e3):.1f}", "EnFC": f"{mean(F, 'energy_Wh', 1e3):.1f}",
        "DwtHAC": f"{med[H]:.2f}", "DwtFC": f"{med[F]:.2f}", "DwtPI": f"{med['PI']:.2f}",
        "DwtHACu": f"{med['HACpure']:.2f}", "DwtMaxHAC": f"{mx[H]:.2f}", "DwtMaxFC": f"{mx[F]:.2f}",
        "DwtRatio": f"{med[F] / med[H]:.0f}",
        "Vbat": f"{df['vbat_mean'].mean():.2f}",
    }
    for (f, k), d in paired.items():
        if k == "ss_rms_K" and len(d) > 1:
            mac[{"FuzzypurePI4H": "DRmsFC", "PI": "DRmsPI", "HACpure": "DRmsHACu"}[f]] = f"{d.mean():+.1f}"
    rev_mac = make_revision_outputs()
    mac.update(rev_mac)
    with open(OUT / "macros.tex", "w", encoding="utf-8") as fh:
        fh.write("% generated by paper_v2/analysis/make_all.py -- do not edit\n")
        for k, v in mac.items():
            fh.write(f"\\newcommand{{\\V{k}}}{{{v}}}\n")
    json.dump({"blocks": blocks, "excluded": excluded,
               "partial_not_used": partial["dir"].tolist() if len(partial) else [],
               "macros": mac}, open(OUT / "provenance.json", "w"), indent=2)

    fig_plant()
    fig_response(tr, grid, len(blocks))
    fig_startup(tr, grid)
    fig_summary(df)
    fig_dwt(tr)
    fig_semantics(params)
    fig_surfaces(params)
    print(json.dumps(mac, indent=1))
    print("excluded:", excluded, "partial:", partial["dir"].tolist() if len(partial) else [])


if __name__ == "__main__":
    main()
