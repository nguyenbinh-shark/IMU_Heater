"""Figures for the four controller families in the reviewed saved run."""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from controllers import TUNABLE, hedge_semantics4

def draw(params, traces, out):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "pdf.fonttype": 42})
    choices = [("PI", "PI", "#2563a6"), ("HACpure", r"HAC-$u$", "#7b7b7b"),
               ("HACpurePI4H", r"HAC-$\Delta u$", "#13875e"),
               ("FuzzypurePI4H", r"FC-$\Delta u$", "#c15a21")]
    for ff in (False, True):
        fig, axes = plt.subplots(2, 3, figsize=(11, 5.8), layout="constrained")
        for col, (scenario, end, title) in enumerate([
                ("cold_start_25", 180, "Nominal cold start, 25 °C"),
                ("cold_start_15", 180, "Unseen cold start, 15 °C"),
                ("airflow", 1800, "Airflow disturbance")]):
            for cfg, label, color in choices:
                tr = traces[(cfg + ("+FF" if ff else ""), scenario)]
                mask = tr["t"] <= end
                axes[0, col].plot(tr["t"][mask], tr["T"][mask], label=label, color=color, lw=1.3)
                axes[1, col].step(tr["t"][mask], tr["u"][mask], where="post", color=color, lw=1)
            axes[0, col].axhline(40, color="black", ls="--", lw=.7)
            axes[0, col].axhspan(39.5, 40.5, color="black", alpha=.06)
            axes[0, col].set_title(title)
            axes[1, col].set_xlabel("Time (s)")
            if scenario == "airflow":
                axes[0, col].set_ylim(37, 41)
                for ax in axes[:, col]:
                    ax.axvspan(600, 1200, color="#92b1cc", alpha=.18)
            for ax in axes[:, col]:
                ax.set_xlim(0, end)
                ax.grid(alpha=.2)
        axes[0, 0].set_ylabel("True die temperature (°C)")
        axes[1, 0].set_ylabel("Normalized command $u$")
        axes[0, 0].legend(fontsize=8, loc="lower right")
        for ext in ("pdf", "png"):
            fig.savefig(out / ("fig_responses" + ("_ff" if ff else "") + "." + ext), dpi=160)
        plt.close(fig)
    fig, axes = plt.subplots(2, 3, figsize=(11, 6), layout="constrained")
    for cfg, label, color in choices[2:]:
        pars = params["controllers"][cfg]["params"]
        for col, (theta, lo, hi, title) in enumerate([
                (.25, -5, 15, "Error $e$ (K)"), (.75, -3, 1, r"Error rate $\dot e$ (K/s)"),
                (.5, -1, 1, r"Increment $\Delta u$ per update")]):
            knots = lo + (hi-lo) * hedge_semantics4(theta, *pars[3*col:3*col+3])
            axes[0, col].plot(knots, np.arange(11), "o-", ms=3, color=color, label=label)
            axes[0, col].set_xlabel(title)
            axes[0, col].set_yticks([0, 5, 10], ["−5", "W", "+5"])
            axes[0, col].axvline(0, color="black", lw=.6, ls="--")
            axes[0, col].grid(alpha=.2)
    axes[0, 0].set_ylabel("Ordered label index")
    axes[0, 0].legend(fontsize=8)
    e, d = np.linspace(-5, 15, 91), np.linspace(-3, 1, 71)
    ee, dd = np.meshgrid(e, d)
    for ax, (cfg, label, _) in zip(axes[1], choices[1:]):
        ctrl = TUNABLE[cfg](params["controllers"][cfg]["params"])
        if cfg == "HACpure":
            z = np.array([[ctrl.infer(np.clip((x+15)/30, 0, 1), np.clip((y+3)/6, 0, 1)) for x in e] for y in d])
            limits, output = (0, 1), "$u$"
        else:
            z = np.array([[2*ctrl.infer((x+5)/20, (y+3)/4)-1 for x in e] for y in d])
            limits, output = (-1, 1), r"$\Delta u$"
        panel = ax.contourf(ee, dd, z, levels=np.linspace(*limits, 17), cmap="coolwarm")
        fig.colorbar(panel, ax=ax, label=output, shrink=.8)
        ax.set_title(label)
        ax.set_xlabel("Error $e$ (K)")
        ax.set_ylabel(r"$\dot e$ (K/s)")
    for ext in ("pdf", "png"):
        fig.savefig(out / ("fig_selected_surfaces." + ext), dpi=160)
    plt.close(fig)
