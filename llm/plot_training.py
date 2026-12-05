"""Training curve and evaluation chart for the report. Run after training + evaluate."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
INK, INK2, GRID, BLUE, GREY = "#191919", "#666666", "#e6e6e6", "#257de0", "#9a9a9a"


def style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, colors=INK2)


def loss_curve(dest):
    hist = json.loads((OUT / "train_log_history.json").read_text())
    tr = [(h["step"], float(h["loss"])) for h in hist if "loss" in h and "eval_loss" not in h]
    ev = [(h["step"], float(h["eval_loss"])) for h in hist if "eval_loss" in h]
    fig, ax = plt.subplots(figsize=(9, 4.6), dpi=200)
    ax.plot(*zip(*tr), color=GREY, lw=1.6, label="training loss")
    if ev:
        ax.plot(*zip(*ev), color=BLUE, lw=2.4, marker="o", ms=5, label="held-out loss")
        ax.text(ev[-1][0], ev[-1][1] + 0.03, f"{ev[-1][1]:.3f}", color=INK, ha="center", fontsize=10, fontweight="bold")
    ax.set_xlabel("Training step", color=INK2)
    ax.set_ylabel("Loss (lower is better)", color=INK2)
    ax.set_ylim(bottom=0)
    ax.set_title("ERO's own model learns the coaching tasks within the first epoch", loc="left",
                 color=INK, fontsize=13, fontweight="bold", pad=26)
    ax.text(0, 1.03, "LoRA fine-tune of Qwen2.5-1.5B-Instruct on 3,380 examples, RTX 5060 Laptop (8 GB)",
            transform=ax.transAxes, color=INK2, fontsize=10)
    ax.legend(frameon=False, loc="upper right")
    style(ax)
    fig.tight_layout()
    fig.savefig(dest)
    plt.close(fig)


def eval_bars(dest):
    r = json.loads((OUT / "eval_results.json").read_text())
    if "ero_local_model" not in r:
        return
    a, b = r["offline_rules_parser"], r["ero_local_model"]
    metrics = [("All fields correct", "all_fields_correct_%"), ("Red flags caught", "red_flag_recall_%"),
               ("Valid JSON", "valid_json_%")]
    fig, ax = plt.subplots(figsize=(9, 4.4), dpi=200)
    x = range(len(metrics))
    w = 0.36
    for i, (name, k) in enumerate(metrics):
        for dx, src, c in ((-w / 2, a, GREY), (w / 2, b, BLUE)):
            v = src[k]
            ax.bar(i + dx, v, w * 0.92, color=c)
            ax.text(i + dx, v + 1.5, f"{v:.0f}%", ha="center", color=INK, fontsize=10, fontweight="bold")
    ax.set_xticks(list(x), [m[0] for m in metrics], color=INK2)
    ax.set_ylim(0, 110)
    ax.set_ylabel("% of 300 held-out messages", color=INK2)
    ax.set_title("Understanding check-ins worded in ways it never saw in training", loc="left",
                 color=INK, fontsize=13, fontweight="bold", pad=26)
    ax.text(0, 1.03, "Grey: rule-based parser  ·  Blue: ERO's own fine-tuned model (runs locally)",
            transform=ax.transAxes, color=INK2, fontsize=10)
    style(ax)
    fig.tight_layout()
    fig.savefig(dest)
    plt.close(fig)


if __name__ == "__main__":
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    loss_curve(dest / "fig_training_loss.png")
    eval_bars(dest / "fig_parser_eval.png")
    print("saved charts to", dest)
