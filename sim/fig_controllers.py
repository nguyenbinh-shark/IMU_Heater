"""Controller-definition figure and tuned-parameter table for the paper, from
results/tuned_params.json (python tune.py first).

fig_ctrl_surfaces.pdf  (1 column, 2 x 2)
  (a) HAC semantic values of the 7 labels: uniform (alpha = 0.5) and tuned
  (b) diagonal slice f(x, x) of HAC, FC and the linear surface (alpha = 0.5)
  (c) HAC surface f(e_n, d_n), (d) FC (Mamdani) surface
fig_rule_base.pdf  (1 column) the 7 x 7 MacVicar-Whelan rule table shared by HAC and FC
fig_mf.pdf  (1 column, 2 x 2) FC membership functions (input, output) beside the HAC
  semantic nodes (input, output), all tuned and on the same normalised axes
fig_ctrl_surfaces3d.pdf  (2 columns) HAC and FC surfaces f(e_n, d_n) in 3-D
tab_tuned.tex  tuned parameters of every controller and the optimiser budget
tab_rules.tex  the rule table as a LaTeX table

    python fig_controllers.py [--out results/paper]
"""
import argparse
import json
import os

import numpy as np

import paper_style as S
from controllers import _RULE, FuzzyMamdaniPI, HACPI, _tri_memberships, hedge_semantics

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
HAC_KEY, FC_KEY = "HAC+FF", "Fuzzy+FF"   # the configurations E3 runs on the board
LABELS = ["Vc−", "c−", "Lc−", "W", "Lc+", "c+", "Vc+"]
FC_LABELS = ["NB", "NM", "NS", "ZE", "PS", "PM", "PB"]   # the same 7 labels in fuzzy naming
# 7 output classes, light enough in the middle for dark text (RdBu_r sampled)
RULE_COLORS = plt.get_cmap("RdBu_r")([0.06, 0.2, 0.36, 0.5, 0.64, 0.8, 0.94])


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def surface(ctrl, n=81):
    x = np.linspace(ctrl.lo, ctrl.hi, n)
    return x, np.array([[ctrl.infer(e, d) for e in x] for d in x])


def thetas(p):
    return (p[5], p[6]) if len(p) >= 7 else (0.5, 0.5)


def figure(tuned, out):
    S.apply()
    hp, fp = tuned[HAC_KEY]["params"], tuned[FC_KEY]["params"]
    hac, fc = HACPI(hp), FuzzyMamdaniPI(fp)
    lin = HACPI([*hp[:3], 0.5, 0.5])
    fig, axs = plt.subplots(2, 2, figsize=(S.COL_W, 3.3))

    ax = axs[0, 0]
    th_in, th_out = thetas(hp)
    rows = [("uniform", 0.5, 0.5), ("tuned input", th_in, hp[3]), ("tuned output", th_out, hp[4])]
    lo_x = min(2 * (hedge_semantics(th, a)[0] - th) for _, th, a in rows)
    hi_x = max(2 * (hedge_semantics(th, a)[-1] - th) for _, th, a in rows)
    for r, (name, theta, alpha) in enumerate(rows):
        v = 2 * (hedge_semantics(theta, alpha) - theta)       # W at 0
        ax.plot(v, np.full(7, r), color=S.STYLE["HAC"]["color"] if r else S.MUTED, ls="none",
                marker="o", ms=3.2)
        ax.text(lo_x - 0.06, r, name, ha="right", va="center", fontsize=7)
    for k, lab in enumerate(LABELS):      # staggered so neighbours never touch
        ax.text(2 * hedge_semantics(0.5, 0.5)[k] - 1, -0.45 - 0.55 * (k % 2), lab, ha="center",
                va="top", fontsize=6)
    ax.set_xlim(lo_x - 0.07, hi_x + 0.07)   # room for the end markers
    ax.set_ylim(-1.5, 2.5)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.set_xlabel(r"Normalised semantic value")
    S.panel(ax, "a", x=-0.55)

    ax = axs[0, 1]
    x = np.linspace(min(hac.lo, fc.lo), max(hac.hi, fc.hi), 401)
    for ctrl, key, label in ((hac, "HAC", "HAC"), (fc, "Fuzzy", "FC")):
        st = {k: v for k, v in S.STYLE[key].items() if k not in ("marker", "label")}
        ax.plot(x, [ctrl.infer(e, e) for e in x], label=label, **st)
    xl = x[(x >= lin.lo) & (x <= lin.hi)]
    ax.plot(xl, [lin.infer(e, e) for e in xl], color=S.MUTED, lw=0.8, ls=(0, (1.2, 1.2)),
            label="linear")   # alpha = theta = 0.5; the caption says so
    ax.set_xlim(x[0], x[-1])
    ax.set_xlabel(r"$x = e_n = d_n$")
    ax.set_ylabel(r"$f(x, x)$")
    ax.legend(loc="upper left", fontsize=6.5, handlelength=1.4, borderaxespad=0.1)   # f < 0 for x < 0: this corner stays empty
    S.panel(ax, "b")

    surf = {name: surface(ctrl) for name, ctrl in (("HAC", hac), ("FC", fc))}
    top_f = max(np.abs(z).max() for _, z in surf.values())
    levels = np.linspace(-top_f, top_f, 21)
    for ax, ctrl, letter, title in ((axs[1, 0], hac, "c", "HAC"), (axs[1, 1], fc, "d", "FC")):
        xs, z = surf[title]
        cs = ax.contourf(xs, xs, z, levels=levels, cmap="RdBu_r")
        ax.contour(xs, xs, z, levels=levels[::2], colors=S.INK, linewidths=0.3)
        ax.set_xlabel(r"$e_n$")
        ax.set_ylabel(r"$d_n$")
        ax.set_aspect("equal")
        ax.grid(False)
        ax.set_title(title, pad=2)
        S.panel(ax, letter, x=-0.32)
    cb = fig.colorbar(cs, ax=axs[1, :], shrink=0.85, ticks=[-round(top_f, 1), 0, round(top_f, 1)])
    cb.set_label(r"$f$", labelpad=1)
    return S.save(fig, os.path.join(out, "fig_ctrl_surfaces"))


def rule_figure(out):
    """The rule table: output label = sat(i + j) of input labels i (e_n) and j (d_n)."""
    S.apply()
    fig, ax = plt.subplots(figsize=(2.75, 2.45))
    ax.imshow(_RULE, origin="lower", cmap=ListedColormap(RULE_COLORS),
              norm=BoundaryNorm(np.arange(-0.5, 7.5), 7))
    for i in range(7):
        for j in range(7):
            k = _RULE[i, j]
            ax.text(j, i, LABELS[k], ha="center", va="center", fontsize=6.5,
                    color="white" if abs(k - 3) == 3 else S.INK)
    ticks = [f"{h}\n({f})" for h, f in zip(LABELS, FC_LABELS)]
    ax.set_xticks(range(7), ticks, fontsize=6)
    ax.set_yticks(range(7), [t.replace("\n", " ") for t in ticks], fontsize=6)
    ax.set_xlabel(r"Rate of error $d_n$ (HAC label, FC label)")
    ax.set_ylabel(r"Error $e_n$")
    ax.grid(False)
    ax.tick_params(length=0)
    for side in ("left", "bottom"):
        ax.spines[side].set_visible(False)
    return S.save(fig, os.path.join(out, "fig_rule_base"))


def rule_table(path):
    lines = ["% Generated by sim/fig_controllers.py - do not edit by hand.",
             r"\begin{table}[t]",
             r"\caption{Rule Base Shared by HAC and FC (Output Label for Each $e_n$, $d_n$)}",
             r"\label{tab:rules}",
             r"\centering",
             r"\footnotesize",
             r"\setlength{\tabcolsep}{3pt}",
             r"\begin{tabular}{@{}l" + "c" * 7 + "@{}}",
             r"\toprule",
             r"$e_n \backslash d_n$ & " + " & ".join(LABELS) + r" \\",
             r"\midrule"]
    for i in range(6, -1, -1):
        lines.append(f"{LABELS[i]} & " + " & ".join(LABELS[k] for k in _RULE[i]) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", "",
              r"\vspace{2pt}\parbox{\columnwidth}{\footnotesize FC uses the same table with "
              + ", ".join(f"{h}\\,=\\,{f}" for h, f in zip(LABELS, FC_LABELS)) + ".}",
              r"\end{table}"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines).replace("−", "$-$") + "\n")


def _peak_labels(ax, xs, names, gap=0.12):
    """Names above the peaks at xs, each in the lowest of 3 rows where it clears the
    previous name in that row."""
    min_dx = gap * np.ptp(ax.get_xlim())
    last = [-np.inf] * 3
    for x, name in zip(xs, names):
        row = next((r for r in range(3) if x - last[r] >= min_dx), int(np.argmin(last)))
        last[row] = x
        ax.text(x, 1.05 + 0.13 * row, name, ha="center", va="bottom", fontsize=5.5)


def _per_side(z, theta):
    """FC output scaling (controllers.FuzzyMamdaniPI.infer): one gain per side of zero."""
    return np.where(z < 0, z * 2 * theta, z * 2 * (1 - theta))


def mf_figure(tuned, out):
    S.apply()
    hp, fp = tuned[HAC_KEY]["params"], tuned[FC_KEY]["params"]
    fc = FuzzyMamdaniPI(fp)
    th_in, th_out = thetas(hp)
    fth_out = thetas(fp)[1]
    fig, axs = plt.subplots(2, 2, figsize=(S.COL_W, 2.9), sharey=True)
    fc_color, hac_color = S.STYLE["Fuzzy"]["color"], S.STYLE["HAC"]["color"]

    ax = axs[0, 0]
    x = np.linspace(fc.lo, fc.hi, 601)
    mu = np.array([_tri_memberships(v, fc.c_in) for v in x])
    for k in range(7):
        ax.plot(x, mu[:, k], color=fc_color, lw=0.9)
    ax.set_xlim(x[0], x[-1])
    _peak_labels(ax, fc.c_in, FC_LABELS)
    ax.set_xlabel(r"FC input $e_n$, $d_n$")
    ax.set_ylabel(r"Membership")
    S.panel(ax, "a", x=-0.18, y=1.12)

    ax = axs[0, 1]
    zs = _per_side(fc.z, fth_out)
    for k in range(7):
        ax.plot(zs, fc.out_mf[k], color=fc_color, lw=0.9)
    ax.set_xlim(zs[0], zs[-1])
    _peak_labels(ax, [zs[np.argmax(m)] for m in fc.out_mf], FC_LABELS)
    ax.set_xlabel(r"FC output $f$")
    S.panel(ax, "b", x=-0.05, y=1.12)

    # HAC has no membership functions: the semantic values of the 7 labels are the
    # interpolation nodes. Drawn as stems on the same normalised axes (W at 0).
    for ax, theta, alpha, letter, name in ((axs[1, 0], th_in, hp[3], "c", r"HAC input $e_n$, $d_n$"),
                                           (axs[1, 1], th_out, hp[4], "d", r"HAC output $f$")):
        ref = 2 * (hedge_semantics(0.5, 0.5) - 0.5)
        v = 2 * (hedge_semantics(theta, alpha) - theta)
        ax.vlines(ref, 0, 0.35, color=S.MUTED, lw=0.6, label=r"$\alpha=\theta=0.5$")
        ax.vlines(v, 0, 1, color=hac_color, lw=0.9, label="tuned")
        ax.plot(v, np.ones(7), ls="none", marker="o", ms=2.6, color=hac_color)
        ax.set_xlim(min(v[0], ref[0]) - 0.08, max(v[-1], ref[-1]) + 0.08)
        _peak_labels(ax, v, LABELS)
        ax.set_xlabel(name)
        S.panel(ax, letter, x=-0.18 if letter == "c" else -0.05, y=1.12)
    axs[1, 0].set_ylabel("Semantic node")
    fig.legend(*axs[1, 0].get_legend_handles_labels(), loc="outside lower center", ncol=2,
               fontsize=6.5, handlelength=1.0, title="HAC semantic nodes:", title_fontsize=6.5,
               alignment="left", frameon=False).get_title().set_position((0, 0))
    for ax in axs.flat:
        ax.set_ylim(0, 1.55)
        ax.set_yticks([0, 1])
    return S.save(fig, os.path.join(out, "fig_mf"))


def surface3d_figure(tuned, out):
    from mpl_toolkits.mplot3d import Axes3D  # noqa: F401  (registers the 3-D projection)
    S.apply()
    plt.rcParams["figure.constrained_layout.use"] = False
    hac, fc = HACPI(tuned[HAC_KEY]["params"]), FuzzyMamdaniPI(tuned[FC_KEY]["params"])
    surf = {"HAC": surface(hac, 61), "FC": surface(fc, 61)}
    top = max(np.abs(z).max() for _, z in surf.values())
    fig = plt.figure(figsize=(S.TEXT_W, 2.7))
    for n, (title, letter) in enumerate((("HAC", "a"), ("FC", "b"))):
        ax = fig.add_subplot(1, 2, n + 1, projection="3d")
        xs, z = surf[title]
        e, d = np.meshgrid(xs, xs)
        ax.plot_surface(e, d, z, cmap="RdBu_r", vmin=-top, vmax=top, rcount=61, ccount=61,
                        linewidth=0.1, edgecolor=(0.1, 0.1, 0.1, 0.25), antialiased=True)
        ax.set_xlabel(r"$e_n$", labelpad=-4)
        ax.set_ylabel(r"$d_n$", labelpad=-4)
        ax.set_zlabel(r"$f$", labelpad=-6)
        ax.set_zlim(-top, top)
        ax.tick_params(pad=-2, labelsize=6.5)
        ax.view_init(elev=26, azim=-128)
        ax.set_box_aspect(None, zoom=0.95)
        ticks = np.arange(np.ceil(xs[0] * 2) / 2, xs[-1] + 1e-9, 0.5)
        ax.set_xticks(ticks)
        ax.set_yticks(ticks)
        ax.set_zticks([-1, -0.5, 0, 0.5, 1])
        for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
            axis.pane.set_facecolor((1, 1, 1, 0))
            axis.pane.set_edgecolor(S.GRID)
        ax.set_title(title, pad=0, y=0.98)
        ax.text2D(0.02, 0.93, f"({letter})", transform=ax.transAxes, fontweight="bold")
    fig.subplots_adjust(left=0.0, right=0.98, bottom=0.02, top=1.0, wspace=0.0)
    return S.save(fig, os.path.join(out, "fig_ctrl_surfaces3d"))


def table(doc, path):
    t, m = doc["controllers"], doc["meta"]
    row = lambda key, cells: f"{key} & " + " & ".join(cells) + r" \\"  # noqa: E731
    e = lambda v: f"{10 ** v:.3g}"  # noqa: E731
    lines = [
        "% Generated by sim/fig_controllers.py from sim/results/tuned_params.json - do not edit by hand.",
        r"\begin{table}[t]",
        r"\caption{Tuned Controller Parameters}",
        r"\label{tab:tuned}",
        r"\centering",
        r"\footnotesize",
        r"\setlength{\tabcolsep}{3.5pt}",
        r"\begin{tabular}{@{}lccccccc@{}}",
        r"\toprule",
        r"\multicolumn{8}{@{}l}{\textit{PI}: $K_p$ (1/K), $T_i$ (s)}\\",
    ]
    rule = lambda p: [e(p[0]), e(p[1]), e(p[2]), f"{p[3]:.3g}", f"{p[4]:.3g}",  # noqa: E731
                      *(f"{v:.3g}" for v in thetas(p))]
    for k in ("PI", "PI+FF"):
        kp, ti = t[k]["params"]
        lines.append(row(k, [e(kp), e(ti), "", "", "", "", ""]))
    lines += [r"\midrule",
              r"\multicolumn{8}{@{}l}{\textit{FC}: $K_e$ (1/K), $K_d$ (s/K), $K_u$, $\gamma_\mathrm{in}$, $\gamma_\mathrm{out}$, $\theta_\mathrm{in}$, $\theta_\mathrm{out}$}\\"]
    for k in ("Fuzzy", "Fuzzy+FF"):
        lines.append(row(k.replace("Fuzzy", "FC"), rule(t[k]["params"])))
    lines += [r"\midrule",
              r"\multicolumn{8}{@{}l}{\textit{HAC}: $K_e$ (1/K), $K_d$ (s/K), $K_u$, $\alpha_\mathrm{in}$, $\alpha_\mathrm{out}$, $\theta_\mathrm{in}$, $\theta_\mathrm{out}$}\\"]
    for k in ("HAC", "HAC+FF"):
        lines.append(row(k, rule(t[k]["params"])))
    lines += [r"\bottomrule", r"\end{tabular}", "",
              r"\vspace{2pt}\parbox{\columnwidth}{\footnotesize Differential evolution, seed "
              f"{m['seed']}, population {m.get('population', '?')}, {m['maxiter']} generations: "
              f"{m.get('evals_each', '?')} cost evaluations for every controller."
              + (" Every run starts with the model-based fast start." if m.get("boost") else "") + "}",
              r"\end{table}"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tuned", default=os.path.join(HERE, "results", "tuned_params.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "results", "paper"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    doc = load(args.tuned)
    print(figure(doc["controllers"], args.out))
    print(rule_figure(args.out))
    print(mf_figure(doc["controllers"], args.out))
    print(surface3d_figure(doc["controllers"], args.out))
    table(doc, os.path.join(args.out, "tab_tuned.tex"))
    rule_table(os.path.join(args.out, "tab_rules.tex"))
    print(os.path.join(args.out, "tab_tuned.tex"), os.path.join(args.out, "tab_rules.tex"))


if __name__ == "__main__":
    main()
