"""Figures for src/data/blog/ai-pate.md.

Run from the repo root:
    scripts/figures/.venv/bin/python scripts/figures/ai_pate.py
"""

from pathlib import Path
import sys

import numpy as np
from style import BLUE, INK, MUTED, ORANGE, plt, save

OUT = Path("public/images/ai-pate")
OUT.mkdir(parents=True, exist_ok=True)


def consensus_and_privacy(preview_png=None):
    fig, axes = plt.subplots(1, 2, figsize=(11.4, 4.6))

    # --- Left panel: Strong consensus vs split vote (50 teachers, 3 classes) ---
    ax = axes[0]
    classes = ["Class A", "Class B", "Class C"]
    x = np.arange(len(classes))
    width = 0.36

    strong_votes = [47, 2, 1]
    split_votes = [26, 23, 1]

    bars_strong = ax.bar(
        x - width / 2, strong_votes, width,
        color=BLUE, alpha=0.88, edgecolor=BLUE, linewidth=1.2,
        label="Strong consensus (47-2-1): low privacy cost",
    )
    bars_split = ax.bar(
        x + width / 2, split_votes, width,
        color=ORANGE, alpha=0.85, edgecolor=ORANGE, linewidth=1.2,
        label="Close split (26-23-1): high privacy cost",
    )

    for bar in bars_strong:
        h = bar.get_height()
        ax.text(
            bar.get_x() + bar.get_width() / 2, h + 1.1, f"{h}",
            ha="center", va="bottom", fontsize=9.2, color=INK, fontweight="bold",
        )
    for bar in bars_split:
        h = bar.get_height()
        ax.text(
            bar.get_x() + bar.get_width() / 2, h + 1.1, f"{h}",
            ha="center", va="bottom", fontsize=9.2, color=INK, fontweight="bold",
        )

    ax.annotate(
        "1 flipped teacher cannot\nchange the winner (47 vs 2)",
        xy=(0 - width / 2, 47),
        xytext=(0.75, 42),
        fontsize=8.8,
        color=INK,
        arrowprops={"arrowstyle": "-|>", "color": BLUE, "linewidth": 1.1},
        bbox={"boxstyle": "round,pad=0.3", "facecolor": "#ffffff", "edgecolor": BLUE, "linewidth": 0.9},
    )

    ax.set_title("Teacher vote margins (50 teachers)", pad=10)
    ax.set_xticks(x)
    ax.set_xticklabels(classes)
    ax.set_ylabel("Number of teacher votes")
    ax.set_ylim(0, 57)
    ax.legend(loc="upper right", frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1", fontsize=8.4)

    # --- Right panel: Cumulative epsilon vs answered queries (illustrative) ---
    ax = axes[1]
    queries = np.array([100, 250, 500, 1000, 1500, 2000, 3000])
    # Illustrative data-independent GNMax vs data-dependent Confident-GNMax curves
    eps_gnmax = 0.085 * np.sqrt(queries) + 0.15
    eps_confident = 0.036 * np.sqrt(queries) + 0.10

    ax.plot(
        queries, eps_gnmax, color=ORANGE, marker="o", linewidth=2.3, markersize=6.0,
        label="Standard GNMax (answers every query)",
    )
    ax.plot(
        queries, eps_confident, color=BLUE, marker="s", linewidth=2.3, markersize=6.0,
        label="Confident-GNMax (skips split votes)",
    )
    ax.fill_between(queries, eps_confident, eps_gnmax, color=BLUE, alpha=0.07)

    ax.annotate(
        "Skipping uncertain queries\ncuts cumulative ε in half",
        xy=(2000, eps_confident[5]),
        xytext=(1150, 0.45),
        fontsize=8.8,
        color=INK,
        arrowprops={"arrowstyle": "-|>", "color": INK, "linewidth": 1.1},
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "#ffffff", "edgecolor": MUTED, "linewidth": 0.9},
    )

    ax.set_title("Privacy spend vs. answered queries (illustrative)", pad=10)
    ax.set_xlabel("Answered student queries (labeled public examples)")
    ax.set_ylabel("Cumulative privacy budget ε (smaller = stronger)")
    ax.set_xlim(0, 3150)
    ax.set_ylim(0, 5.4)
    ax.legend(loc="upper left", frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1", fontsize=8.5)

    if preview_png:
        fig.tight_layout()
        fig.savefig(preview_png, dpi=160)

    save(fig, OUT / "consensus-and-privacy.svg")


if __name__ == "__main__":
    preview = sys.argv[1] if len(sys.argv) > 1 else None
    consensus_and_privacy(preview_png=preview)
