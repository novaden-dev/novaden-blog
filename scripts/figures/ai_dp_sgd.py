"""Figures for src/data/blog/ai-dp-sgd.md.

Run from the repo root:
    scripts/figures/.venv/bin/python scripts/figures/ai_dp_sgd.py
"""

from pathlib import Path
import sys

import numpy as np
from style import BLUE, INK, MUTED, ORANGE, plt, save

OUT = Path("public/images/ai-dp-sgd")
OUT.mkdir(parents=True, exist_ok=True)


def privacy_utility_tradeoff(preview_png=None):
    eps = np.array([0.4, 0.8, 1.5, 3.0, 5.0, 8.0, 10.0])
    dp_acc = np.array([66.0, 73.5, 78.5, 81.8, 83.1, 83.9, 84.3])
    attack_auc = np.array([0.504, 0.509, 0.518, 0.538, 0.562, 0.595, 0.618])

    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.6))

    # --- Left panel: Test accuracy vs epsilon ---
    ax = axes[0]
    ax.axvspan(1.5, 5.0, color=BLUE, alpha=0.07, label="Common operating range")
    ax.axhline(85.0, color=MUTED, linestyle="--", linewidth=1.5, label="Non-private baseline (85%)")
    ax.plot(eps, dp_acc, color=BLUE, marker="o", linewidth=2.3, markersize=6.5, label="DP-SGD test accuracy")

    ax.annotate(
        "Tight ε: heavy noise\nhurts accuracy",
        xy=(0.4, 66.0),
        xytext=(1.7, 63.5),
        fontsize=9.2,
        color=INK,
        arrowprops={"arrowstyle": "-|>", "color": INK, "linewidth": 1.1},
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "#ffffff", "edgecolor": MUTED, "linewidth": 0.9},
    )

    ax.set_title("Model utility vs. privacy budget (illustrative)", pad=10)
    ax.set_xlabel("Privacy budget ε (smaller = stronger privacy)")
    ax.set_ylabel("Test accuracy (%)")
    ax.set_xlim(0.0, 10.5)
    ax.set_ylim(58, 90)
    ax.legend(loc="lower right", frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1", fontsize=9.0)

    # --- Right panel: Shadow attack AUC vs epsilon ---
    ax = axes[1]
    ax.axvspan(1.5, 5.0, color=ORANGE, alpha=0.07)
    ax.axhline(0.83, color=MUTED, linestyle=":", linewidth=1.6, label="Non-private overfitted model (0.83)")
    ax.axhline(0.50, color=MUTED, linestyle="--", linewidth=1.4, label="Random guess (0.50)")
    ax.plot(eps, attack_auc, color=ORANGE, marker="o", linewidth=2.3, markersize=6.5, label="DP-SGD shadow attack AUC")

    ax.annotate(
        "Leakage stays close to\nrandom guessing at low ε",
        xy=(1.5, 0.518),
        xytext=(3.2, 0.66),
        fontsize=9.2,
        color=INK,
        arrowprops={"arrowstyle": "-|>", "color": INK, "linewidth": 1.1},
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "#ffffff", "edgecolor": MUTED, "linewidth": 0.9},
    )

    ax.set_title("Membership attack AUC vs. privacy budget", pad=10)
    ax.set_xlabel("Privacy budget ε (smaller = stronger privacy)")
    ax.set_ylabel("Shadow attack ROC-AUC")
    ax.set_xlim(0.0, 10.5)
    ax.set_ylim(0.46, 0.98)
    ax.legend(loc="upper right", frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1", fontsize=8.8)

    if preview_png:
        fig.tight_layout()
        fig.savefig(preview_png, dpi=160)

    save(fig, OUT / "privacy-utility-tradeoff.svg")


if __name__ == "__main__":
    preview = sys.argv[1] if len(sys.argv) > 1 else None
    privacy_utility_tradeoff(preview_png=preview)
