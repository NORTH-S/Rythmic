"""Charts for the slide / report. Run after sim.run_experiments."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parent.parent / "out"
C = {"personal": "#257de0", "shared": "#f47230", "rules": "#00b894", "recent_avg": "#f2a600"}
NAME = {"personal": "Shared + personal state (ours)", "shared": "Shared model only",
        "rules": "Fixed rules", "recent_avg": "Her recent average"}
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": GRID,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2})


def style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def learning_curve(r, path):
    lc = r["learning_curve"]
    fig, ax = plt.subplots(figsize=(9, 4.8), dpi=200)
    x = list(range(1, len(lc["personal"]) + 1))
    order = ["recent_avg", "rules", "shared", "personal"]
    for m in order:
        ax.plot(x, lc[m], color=C[m], lw=2.6 if m == "personal" else 2, solid_capstyle="round")
        ax.text(x[-1] + 0.4, lc[m][-1], NAME[m], color=INK, va="center", fontsize=10,
                fontweight="bold" if m == "personal" else "normal")
    ax.set_xlim(1, len(x) + 8.5)
    ax.set_ylim(0, 1.4)
    ax.set_xticks([1, 6, 12, 18, 24])
    ax.set_xlabel("Session number for a new user (about 3 sessions a week)")
    ax.set_ylabel("Prediction error (RPE points, 0–10 scale)")
    ax.set_title("Predicting how hard the next session will feel", loc="left", color=INK, fontsize=13, fontweight="bold", pad=26)
    ax.text(0, 1.025, "Mean absolute error · 300 held-out synthetic users · lower is better",
            transform=ax.transAxes, color=INK2, fontsize=10)
    style(ax)
    fig.text(0.01, 0.01, "Synthetic users test the software logic only; they are not evidence about real women or training benefit.",
             color=INK2, fontsize=8.5)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path)
    plt.close(fig)


def closed_loop(r, path):
    cl = r["closed_loop"]
    order = ["rules", "shared", "personal"]
    vals = [cl[m]["pct_within_1_of_target"] for m in order]
    fig, ax = plt.subplots(figsize=(7, 4.2), dpi=200)
    bars = ax.bar(range(3), vals, width=0.55, color=[C[m] for m in order], edgecolor="white", linewidth=2)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.0f}%", ha="center", color=INK, fontsize=12, fontweight="bold")
    ax.set_xticks(range(3), [NAME[m].replace(" (ours)", "\n(ours)") for m in order])
    ax.set_ylim(0, 100)
    ax.set_ylabel("% of sessions within ±1 of target effort")
    ax.set_title("Choosing the plan: sessions that land near today's target", loc="left", color=INK, fontsize=13, fontweight="bold", pad=26)
    ax.text(0, 1.025, "Simulated closed loop, sessions 7–24 · higher is better", transform=ax.transAxes, color=INK2, fontsize=10)
    style(ax)
    fig.text(0.01, 0.01, "Synthetic users; tests that better predictions lead to better-matched plans in the software, not real outcomes.",
             color=INK2, fontsize=8.5)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path)
    plt.close(fig)


if __name__ == "__main__":
    r = json.loads((OUT / "results.json").read_text())
    learning_curve(r, OUT / "fig_learning_curve.png")
    closed_loop(r, OUT / "fig_closed_loop.png")
    print("saved")
