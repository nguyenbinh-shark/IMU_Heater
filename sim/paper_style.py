"""IEEE figure style for the heater paper, same conventions as the earlier
pick-and-place paper (docs/research): IEEEtran column 3.487 in, text width
7.141 in, 8 pt Times-metric serif with Computer Modern math, fonts embedded.

Colour always comes with a second channel (line style and marker), so a
grayscale print stays readable: HAC blue solid circle, FC orange dashed
square, PI green dash-dot triangle, vendor grey dotted.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COL_W = 3.487
TEXT_W = 7.141

INK = "#1a1a1a"
MUTED = "#6b6a66"
GRID = "#e3e2de"

STYLE = {
    "HAC": dict(color="#2a78d6", ls="-", marker="o", label="HAC"),
    "Fuzzy": dict(color="#eb6834", ls=(0, (4.0, 1.6)), marker="s", label="FC"),
    "PI": dict(color="#1baf7a", ls=(0, (5, 1.5, 1.2, 1.5)), marker="^", label="PI"),
    "Vendor": dict(color="#8a8984", ls=(0, (1.2, 1.2)), marker="x", label="Vendor"),
}


def apply():
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Liberation Serif", "Nimbus Roman", "Times New Roman", "STIXGeneral"],
        "mathtext.fontset": "cm",
        "font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8,
        "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8,
        "axes.linewidth": 0.6, "axes.edgecolor": INK, "axes.labelcolor": INK,
        "xtick.color": INK, "ytick.color": INK,
        "xtick.major.width": 0.6, "ytick.major.width": 0.6,
        "xtick.major.size": 2.5, "ytick.major.size": 2.5,
        "xtick.direction": "out", "ytick.direction": "out",
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.5,
        "axes.axisbelow": True,
        "lines.linewidth": 1.0, "lines.markersize": 3.5,
        "legend.frameon": False, "legend.handlelength": 2.2,
        "figure.dpi": 150, "savefig.dpi": 600,
        "pdf.fonttype": 42, "ps.fonttype": 42,
        "figure.constrained_layout.use": True,
    })


def panel(ax, letter, x=-0.02, y=1.0):
    ax.text(x, y, f"({letter})", transform=ax.transAxes, ha="right", va="bottom",
            fontsize=8, fontweight="bold", color=INK)


def save(fig, path):
    """<path>.pdf (vector, for LaTeX) and <path>.png (300 dpi, for checking)."""
    fig.savefig(str(path) + ".pdf")
    fig.savefig(str(path) + ".png", dpi=300)
    plt.close(fig)
    return str(path) + ".pdf"
