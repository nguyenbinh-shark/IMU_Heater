"""Export a tuned HAC's rule base: label names, semantic values with their
physical meaning, the linguistic rule table and the quantified rule surface.

    python export_rules.py [--tuned results/pure_pi15/tuned_params.json] [--config HACpurePI15+FF]

Writes <dir of --tuned>/paper/rules_<config>.md (readable), .csv (machine) and .tex,
and two figures (IEEE style, .pdf + .png):
  fig_rules_<config>     semantic nodes of e, de/dt and du in physical units, and
                         the rule table coloured by the du of each rule
  fig_surface_<config>   du(e, de/dt) in 3-D on the physical window shared by every HAC
"""
import argparse
import csv
import json
import os

import numpy as np

import paper_style as S
from controllers import (HACPI, HACPurePI, HACPurePI4H, TUNABLE, _PurePIController, hedge_semantics4,
                         hedge_semantics_deep)

import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
# Physical window for the surfaces: the pure controllers' domains, so every HAC is drawn alike.
E_WIN = (_PurePIController.E_MIN, _PurePIController.E_MAX)
D_WIN = (_PurePIController.D_MIN, _PurePIController.D_MAX)
# Four hedges, one level (controllers.hedge_semantics4): the stronger hedge lies further from the term.
LABELS_4H = ["Vc−", "Mc−", "c−", "Pc−", "Lc−", "W", "Lc+", "Pc+", "c+", "Mc+", "Vc+"]


def hedge_labels(depth):
    """Label names in the order of hedge_semantics_deep: the lower child of a term
    that grows away from W is L x (V x above it), otherwise V x (L x above)."""
    def node(name, up, d):
        if d == 0:
            return [name]
        lower, upper = ("L" + name, "V" + name) if up else ("V" + name, "L" + name)
        return node(lower, False, d - 1) + [name] + node(upper, True, d - 1)
    return node("c−", False, depth) + ["W"] + node("c+", True, depth)


def describe(key, params):
    """(labels, nodes and physical values per variable, rule surface, units)."""
    cls = TUNABLE[key.replace("+FF", "")]
    c = cls(params)
    if isinstance(c, HACPurePI4H):
        labels = LABELS_4H
        th = {"e": cls.TH_E, "d": cls.TH_D, "u": cls.TH_U}
        sem = {"e": c.s_e, "d": c.s_d, "u": hedge_semantics4(cls.TH_U, *params[6:9])}
        phys = {"e": lambda x: cls.E_MIN + x * (cls.E_MAX - cls.E_MIN),
                "d": lambda x: cls.D_MIN + x * (cls.D_MAX - cls.D_MIN),
                "u": lambda y: cls.DU * (2 * y - 1)}
        out = {}
        for i, v in enumerate("edu"):
            a, rn, rp = params[3 * i:3 * i + 3]
            mu = (a * rn, a * (1 - rn), (1 - a) * (1 - rp), (1 - a) * rp)
            out[v] = {"theta": th[v], "sem": sem[v], "phys": np.array([phys[v](s) for s in sem[v]]),
                      "md": f"θ_{v} = {th[v]:.3g}, μ(L, P, M, V) = " + ", ".join(f"{x:.3g}" for x in mu),
                      "title": rf"$\theta$ = {th[v]:.3g}, $\mu$(L,P,M,V) = " + ", ".join(f"{x:.2g}" for x in mu)}
        n = len(labels)
        m = (n - 1) // 2
        k = np.arange(-m, m + 1)
        return labels, out, np.clip(np.add.outer(k, k), -m, m) + m
    if isinstance(c, HACPurePI):
        depth = cls.DEPTH
        th = {"e": cls.TH_E, "d": cls.TH_D, "u": cls.TH_U}
        al = {"e": params[0], "d": params[1], "u": params[2]}
        phys = {"e": lambda x: cls.E_MIN + x * (cls.E_MAX - cls.E_MIN),
                "d": lambda x: cls.D_MIN + x * (cls.D_MAX - cls.D_MIN),
                "u": lambda y: cls.DU * (2 * y - 1)}
    elif isinstance(c, HACPI):
        depth = 1
        th = {"e": c.th_in, "d": c.th_in, "u": c.th_out}
        al = {"e": params[3], "d": params[3], "u": params[4]}
        ke, kd, ku = 10 ** params[0], 10 ** params[1], 10 ** params[2]
        phys = {"e": lambda x: 2 * (x - c.th_in) / ke, "d": lambda x: 2 * (x - c.th_in) / kd,
                "u": lambda y: ku * 2 * (y - c.th_out)}
    else:
        raise SystemExit(f"{key} is not a HAC")
    labels = hedge_labels(depth)
    sem = {v: hedge_semantics_deep(th[v], al[v], depth) for v in "edu"}
    out = {v: {"theta": th[v], "alpha": al[v], "sem": sem[v], "phys": np.array([phys[v](s) for s in sem[v]]),
               "md": f"θ_{v} = {th[v]:.3g}, α_{v} = {al[v]:.4g}",
               "title": rf"$\theta$ = {th[v]:.3g}, $\alpha$ = {al[v]:.3g}"}
           for v in "edu"}
    n = len(labels)
    m = (n - 1) // 2
    k = np.arange(-m, m + 1)
    rule = np.clip(np.add.outer(k, k), -m, m) + m        # rule[i, j]: label of (e_i, d_j)
    return labels, out, rule


def write(key, params, outdir):
    labels, var, rule = describe(key, params)
    n = len(labels)
    tag = key.replace("+", "p")
    unit = {"e": "K", "d": "K/s", "u": "Δu"}
    name = {"e": "e = SP − T", "d": "ė = d(SP − T)/dt", "u": "Δu mỗi lần cập nhật (1,28 s)"}

    md = [f"# Hệ luật HAC: {key}", "",
          f"Tham số: {', '.join(f'{p:.4g}' for p in params)}. {n} nhãn mỗi biến, bảng luật "
          f"{n}×{n}: nhãn ra = sat(i + j) tính từ nhãn giữa W.", "",
          "## Nhãn ngôn ngữ và giá trị ngữ nghĩa", ""]
    md.append("| Nhãn | " + " | ".join(f"{name[v]}: ngữ nghĩa / {unit[v]}" for v in "edu") + " |")
    md.append("|---" * 4 + "|")
    for i, lab in enumerate(labels):
        md.append(f"| {lab} | " + " | ".join(f"{var[v]['sem'][i]:.4f} / {var[v]['phys'][i]:+.4g}" for v in "edu") + " |")
    md += ["", " · ".join(var[v]["md"] for v in "edu"), ""]

    md += ["## Bảng luật ngôn ngữ (hàng: e, cột: ė)", "",
           "| e \\ ė | " + " | ".join(labels) + " |", "|---" * (n + 1) + "|"]
    for i in range(n - 1, -1, -1):
        md.append(f"| **{labels[i]}** | " + " | ".join(labels[rule[i, j]] for j in range(n)) + " |")

    md += ["", "## Mặt ngữ nghĩa định lượng: Δu của từng luật", "",
           "Hàng: e (K), cột: ė (K/s); ô: Δu ứng với nhãn ra của luật.", "",
           "| e \\ ė | " + " | ".join(f"{x:+.3g}" for x in var["d"]["phys"]) + " |", "|---" * (n + 1) + "|"]
    for i in range(n - 1, -1, -1):
        md.append(f"| **{var['e']['phys'][i]:+.3g}** | "
                  + " | ".join(f"{var['u']['phys'][rule[i, j]]:+.3g}" for j in range(n)) + " |")
    with open(os.path.join(outdir, f"rules_{tag}.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    with open(os.path.join(outdir, f"rules_{tag}.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["label"] + [f"{v}_{q}" for v in "edu" for q in ("semantic", "physical")])
        for i, lab in enumerate(labels):
            w.writerow([lab] + [f"{var[v][q][i]:.6g}" for v in "edu" for q in ("sem", "phys")])
        w.writerow([])
        w.writerow(["e \\ de"] + labels)
        for i in range(n):
            w.writerow([labels[i]] + [labels[rule[i, j]] for j in range(n)])

    tex_lab = lambda s: s.replace("−", "$-$")  # noqa: E731
    tex = ["% Generated by sim/export_rules.py - do not edit by hand.",
           r"\begin{table*}[t]", f"\\caption{{Rule Base of {key}: Output Label for Each $e$ (Rows) and $\\dot e$ (Columns)}}",
           f"\\label{{tab:rules_{tag}}}", r"\centering", r"\scriptsize", r"\setlength{\tabcolsep}{2pt}",
           r"\begin{tabular}{@{}l" + "c" * n + "@{}}", r"\toprule",
           r"$e \backslash \dot e$ & " + " & ".join(tex_lab(x) for x in labels) + r" \\", r"\midrule"]
    for i in range(n - 1, -1, -1):
        tex.append(f"{tex_lab(labels[i])} & " + " & ".join(tex_lab(labels[rule[i, j]]) for j in range(n)) + r" \\")
    tex += [r"\bottomrule", r"\end{tabular}", r"\end{table*}"]
    with open(os.path.join(outdir, f"rules_{tag}.tex"), "w", encoding="utf-8") as f:
        f.write("\n".join(tex) + "\n")
    return os.path.join(outdir, f"rules_{tag}.md")


def _node_labels(ax, xs, names, min_frac=0.03):
    """Vertical names above the nodes; nodes closer than min_frac of the axis span
    share one label (names joined by '/'), centred on the group."""
    min_dx = min_frac * np.ptp(ax.get_xlim())
    groups = [[0]]
    for k in range(1, len(xs)):
        if xs[k] - xs[groups[-1][-1]] < min_dx:
            groups[-1].append(k)
        else:
            groups.append([k])
    for g in groups:
        x = float(np.mean([xs[k] for k in g]))
        ax.text(x, 1.06, "/".join(names[k] for k in g), rotation=90, ha="center", va="bottom", fontsize=5)


def semantization_figure(key, params, outdir):
    """Semantisation as x-y maps, physical value on x and semantic value on y:
    (a) e and (b) de/dt are normalised linearly onto [0, 1] and held at the end
    labels' values (flat parts); (c) du is read back from the semantic value
    (desemantisation, drawn the same way round). Dots: the labels at
    (physical value, nu). (d) nu against label rank, against the uniform
    semantics (alpha = theta = 0.5)."""
    labels, var, _ = describe(key, params)
    n = len(labels)
    m = (n - 1) // 2
    tag = key.replace("+", "p")
    S.apply()
    plt.rcParams["figure.constrained_layout.use"] = False   # labels sit outside the axes
    color = S.STYLE["HAC"]["color"]
    fig, axs = plt.subplots(2, 2, figsize=(S.TEXT_W, 4.8))
    fig.subplots_adjust(left=0.095, right=0.92, bottom=0.11, top=0.95, wspace=0.45, hspace=0.42)
    names = {"e": r"Error $e$ (K)", "d": r"Rate $\dot e$ (K/s)", "u": r"Output $\Delta u$ per update"}
    for ax, v, letter in zip(axs.flat, "edu", "abc"):
        sem, phys = var[v]["sem"], var[v]["phys"]
        k = (phys[-1] - phys[0]) / (sem[-1] - sem[0])          # physical units per semantic unit
        p_of = lambda x: phys[0] + k * (x - sem[0])            # noqa: E731
        if v == "u":   # only the labels' span is reachable: zoom on it
            y0, y1 = sem[0] - 0.15 * np.ptp(sem), sem[-1] + 0.15 * np.ptp(sem)
        else:
            y0, y1 = 0.0, 1.0
        lo, hi = p_of(y0), p_of(y1)
        pad = 0.08 * (hi - lo)
        p = np.linspace(lo - pad, hi + pad, 400)
        x_lin = sem[0] + (p - phys[0]) / k
        ax.plot(p, np.clip(x_lin, 0, 1), color=S.MUTED, lw=0.7, ls=(0, (2, 1.5)), label="normalisation")
        if v != "u":
            ax.plot(p, np.clip(x_lin, sem[0], sem[-1]), color=color, lw=1.2, label="used by HAC")
        else:
            inside = (x_lin >= sem[0]) & (x_lin <= sem[-1])
            ax.plot(p[inside], x_lin[inside], color=color, lw=1.2, label="reachable")
        for x, y in zip(phys, sem):
            ax.plot([lo - pad, x], [y, y], color=S.GRID, lw=0.5, zorder=0)
            ax.plot([x, x], [y0, y], color=S.GRID, lw=0.5, zorder=0)
        ax.plot(phys, sem, ls="none", marker="o", ms=2.6, color=color, zorder=3)
        ax.set_xlim(lo - pad, hi + pad)
        ax.set_ylim(y0, y1)
        # names right of the axes, spread to a minimum gap, with a leader to each label's level
        gap = 0.052 * (y1 - y0)
        ys = np.array(sem, float)
        for i in range(1, n):
            ys[i] = max(ys[i], ys[i - 1] + gap)
        ys -= max(ys[-1] - (y1 - 0.5 * gap), 0.0)
        for i in range(n - 2, -1, -1):
            ys[i] = min(ys[i], ys[i + 1] - gap)
        for i in range(n):
            ax.annotate(labels[i], xy=(1.0, sem[i]), xycoords=("axes fraction", "data"),
                        xytext=(1.09, ys[i]), textcoords=("axes fraction", "data"), fontsize=5.2,
                        ha="left", va="center", annotation_clip=False,
                        arrowprops=dict(arrowstyle="-", color=S.MUTED, lw=0.4, shrinkA=0, shrinkB=1))
        ax.set_xlabel(names[v])
        ax.set_ylabel(r"Semantic value $\nu$")
        ax.set_title(var[v]["title"]
                     + ("  (desemantisation)" if v == "u" else ""), pad=2, fontsize=7)
        S.panel(ax, letter, x=-0.16, y=1.02)
    axs[0, 0].legend(loc="upper left", fontsize=6, handlelength=1.8)
    axs[1, 0].legend(loc="upper left", fontsize=6, handlelength=1.8)

    ax = axs[1, 1]
    ranks = np.arange(-m, m + 1)
    uniform = (hedge_semantics4(0.5, 0.5, 0.5, 0.5) if n == 11
               else hedge_semantics_deep(0.5, 0.5, {7: 1, 15: 2}[n]))
    ax.plot(ranks, uniform, color=S.MUTED, lw=0.8, ls=(0, (1.2, 1.2)), marker="o", ms=2, label=r"uniform ($\alpha=\theta=0.5$)")
    for v, ls, mk, lab in (("e", "-", "o", r"$e$"), ("d", (0, (4, 1.5)), "s", r"$\dot e$"), ("u", (0, (5, 1.5, 1.2, 1.5)), "^", r"$\Delta u$")):
        ax.plot(ranks, var[v]["sem"], color=color, lw=0.9, ls=ls, marker=mk, ms=2.4, label=lab)
    ax.set_xticks(ranks, labels, rotation=90, fontsize=5.5)
    ax.set_ylabel(r"Semantic value $\nu$")
    ax.set_ylim(0, 1)
    ax.legend(loc="upper left", fontsize=6, handlelength=2.2)
    ax.set_title("semantics of the labels, in order", pad=2, fontsize=7)
    S.panel(ax, "d", x=-0.16, y=1.02)
    return S.save(fig, os.path.join(outdir, f"fig_semantization_{tag}"))


def du_of(key, params, e, d):
    """du of one update at error e (K) and rate d (K/s), as the controller computes it."""
    cls = TUNABLE[key.replace("+FF", "")]
    c = cls(params)
    if isinstance(c, _PurePIController):
        xe = min(max((e - cls.E_MIN) / (cls.E_MAX - cls.E_MIN), 0.0), 1.0)
        xd = min(max((d - cls.D_MIN) / (cls.D_MAX - cls.D_MIN), 0.0), 1.0)
        return cls.DU * (2.0 * c.infer(xe, xd) - 1.0)
    en = min(max(c.ke * e, c.lo), c.hi)
    dn = min(max(c.kd * d, c.lo), c.hi)
    return c.ku * c.infer(en, dn)


def figures(key, params, outdir):
    labels, var, rule = describe(key, params)
    tag = key.replace("+", "p")
    n = len(labels)
    S.apply()
    color = S.STYLE["HAC"]["color"]

    fig = plt.figure(figsize=(S.TEXT_W, 4.0))
    gs = fig.add_gridspec(3, 2, width_ratios=[1.0, 1.05])
    titles = {"e": r"Error $e$ (K)", "d": r"Rate $\dot e$ (K/s)", "u": r"Output $\Delta u$ per update"}
    for r, v in enumerate("edu"):
        ax = fig.add_subplot(gs[r, 0])
        x = var[v]["phys"]
        ax.vlines(x, 0, 1, color=color, lw=0.8)
        ax.plot(x, np.ones(n), ls="none", marker="o", ms=2.2, color=color)
        pad = 0.04 * np.ptp(x)
        ax.set_xlim(x[0] - pad, x[-1] + pad)
        _node_labels(ax, x, labels)
        ax.set_ylim(0, 2.3)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        ax.set_xlabel(titles[v], labelpad=1)
        S.panel(ax, "abc"[r], x=-0.02, y=1.0)
    ax = fig.add_subplot(gs[:, 1])
    z = var["u"]["phys"][rule]
    top = np.abs(z).max()
    im = ax.imshow(z, origin="lower", cmap="RdBu_r", vmin=-top, vmax=top)
    small = 3.6 if n > 7 else 6.0
    for i in range(n):
        for j in range(n):
            ax.text(j, i, labels[rule[i, j]], ha="center", va="center", fontsize=small,
                    color="white" if abs(z[i, j]) > 0.6 * top else S.INK)
    ax.set_xticks(range(n), labels, fontsize=small + 1, rotation=90)
    ax.set_yticks(range(n), labels, fontsize=small + 1)
    ax.set_xlabel(r"Rate $\dot e$")
    ax.set_ylabel(r"Error $e$")
    ax.grid(False)
    ax.tick_params(length=0)
    cb = fig.colorbar(im, ax=ax, shrink=0.8, pad=0.02)
    cb.set_label(r"$\Delta u$", labelpad=1)
    S.panel(ax, "d", x=-0.12, y=1.0)
    first = S.save(fig, os.path.join(outdir, f"fig_rules_{tag}"))

    from mpl_toolkits.mplot3d import Axes3D  # noqa: F401  (registers the 3-D projection)
    S.apply()
    plt.rcParams["figure.constrained_layout.use"] = False
    es = np.linspace(*E_WIN, 81)
    ds = np.linspace(*D_WIN, 61)
    zz = np.array([[du_of(key, params, e, d) for e in es] for d in ds])
    fig = plt.figure(figsize=(S.COL_W, 2.6))
    ax = fig.add_subplot(projection="3d")
    ee, dd = np.meshgrid(es, ds)
    top = np.abs(zz).max()
    ax.plot_surface(ee, dd, zz, cmap="RdBu_r", vmin=-top, vmax=top, rcount=61, ccount=81,
                    linewidth=0.1, edgecolor=(0.1, 0.1, 0.1, 0.25), antialiased=True)
    ax.set_xlabel(r"$e$ (K)", labelpad=-3)
    ax.set_ylabel(r"$\dot e$ (K/s)", labelpad=-3)
    ax.zaxis.set_rotate_label(False)
    ax.set_zlabel(r"$\Delta u$", labelpad=-2, rotation=0)
    ax.set_xticks([-5, 0, 5, 10, 15])
    ax.set_yticks([-3, -2, -1, 0, 1])
    ax.set_zticks(np.round(np.linspace(-top, top, 5), 2))
    ax.tick_params(pad=-2, labelsize=6.5)
    ax.view_init(elev=26, azim=-128)
    ax.set_box_aspect(None, zoom=0.92)
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.pane.set_facecolor((1, 1, 1, 0))
        axis.pane.set_edgecolor(S.GRID)
    ax.set_title(key, pad=0, y=0.98)
    fig.subplots_adjust(left=0.0, right=0.95, bottom=0.03, top=1.0)
    return first, S.save(fig, os.path.join(outdir, f"fig_surface_{tag}"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tuned", default=os.path.join(HERE, "results", "pure_pi15", "tuned_params.json"))
    ap.add_argument("--config", default="HACpurePI15+FF")
    args = ap.parse_args()
    with open(args.tuned, encoding="utf-8") as f:
        params = json.load(f)["controllers"][args.config]["params"]
    outdir = os.path.join(os.path.dirname(args.tuned), "paper")
    os.makedirs(outdir, exist_ok=True)
    print(write(args.config, params, outdir))
    print(*figures(args.config, params, outdir), sep="\n")
    print(semantization_figure(args.config, params, outdir))


if __name__ == "__main__":
    main()
