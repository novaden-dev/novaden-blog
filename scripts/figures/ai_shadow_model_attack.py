"""Figures for src/data/blog/ai-shadow-model-attack.md.

Run from the repo root:
    scripts/figures/.venv/bin/python scripts/figures/ai_shadow_model_attack.py
"""

from pathlib import Path
import sys

import numpy as np
from style import BLUE, INK, MUTED, ORANGE, plt, save

OUT = Path("public/images/ai-shadow-model-attack")
OUT.mkdir(parents=True, exist_ok=True)


def attack_roc_and_classes(preview_png=None):
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.6))

    # --- Left panel: ROC curves comparing threshold vs shadow model attack ---
    ax = axes[0]
    fpr = np.linspace(0.0, 1.0, 400)
    # Smooth concave ROC curves with realistic AUCs
    tpr_thresh = np.clip(fpr ** 0.38, 0.0, 1.0)
    tpr_shadow = np.clip(fpr ** 0.17, 0.0, 1.0)

    auc_thresh = float(np.trapezoid(tpr_thresh, fpr))
    auc_shadow = float(np.trapezoid(tpr_shadow, fpr))

    ax.plot([0, 1], [0, 1], color=MUTED, linestyle="--", linewidth=1.3, label="Random guess (AUC = 0.50)")
    ax.plot(fpr, tpr_thresh, color=BLUE, linewidth=2.1, label=f"Confidence threshold (AUC = {auc_thresh:.2f})")
    ax.plot(fpr, tpr_shadow, color=ORANGE, linewidth=2.4, label=f"Per-class shadow attack (AUC = {auc_shadow:.2f})")

    # Highlight the 5% FPR audit mark
    idx_5 = int(np.argmin(np.abs(fpr - 0.05)))
    ax.axvline(0.05, color=INK, linestyle=":", linewidth=1.1, alpha=0.7)
    ax.scatter([0.05, 0.05], [tpr_thresh[idx_5], tpr_shadow[idx_5]], color=[BLUE, ORANGE], s=36, zorder=5)
    ax.annotate(
        f"At 5% FPR:\nshadow TPR = {tpr_shadow[idx_5]:.0%}\nthreshold TPR = {tpr_thresh[idx_5]:.0%}",
        xy=(0.05, tpr_shadow[idx_5]),
        xytext=(0.30, 0.36),
        fontsize=9.2,
        color=INK,
        arrowprops={"arrowstyle": "-|>", "color": INK, "linewidth": 1.1},
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "#ffffff", "edgecolor": MUTED, "linewidth": 0.9},
    )

    ax.set_title("Attack ROC curve: shadow model vs. threshold", pad=10)
    ax.set_xlabel("False Positive Rate (non-members flagged)")
    ax.set_ylabel("True Positive Rate (members caught)")
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.02, 1.03)
    ax.legend(loc="lower right", frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1", fontsize=9.0)

    # --- Right panel: Per-class attack accuracy showing uneven leakage ---
    ax = axes[1]
    classes = ["Class 0\n(common)", "Class 1\n(common)", "Class 2", "Class 3", "Class 4\n(rare)", "Class 5\n(rare)"]
    accuracies = [58, 62, 69, 74, 81, 86]
    colors = [BLUE if a < 70 else ORANGE for a in accuracies]

    x = np.arange(len(classes))
    bars = ax.bar(x, accuracies, width=0.58, color=colors, alpha=0.82, edgecolor=INK, linewidth=0.9)
    ax.axhline(50.0, color=MUTED, linestyle="--", linewidth=1.4, label="Random guess (50%)")

    for bar, val in zip(bars, accuracies):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            val + 1.8,
            f"{val:.0f}%",
            ha="center",
            va="bottom",
            fontsize=9.5,
            fontweight="bold",
            color=INK,
        )

    ax.set_title("Per-class attack accuracy (illustrative)", pad=10)
    ax.set_ylabel("Attack accuracy (%)")
    ax.set_xticks(x)
    ax.set_xticklabels(classes, fontsize=9.0)
    ax.set_ylim(0, 100)
    ax.legend(loc="upper left", frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1", fontsize=9.0)

    if preview_png:
        fig.tight_layout()
        fig.savefig(preview_png, dpi=160)

    save(fig, OUT / "attack-roc-and-classes.svg")


if __name__ == "__main__":
    preview = sys.argv[1] if len(sys.argv) > 1 else None
    attack_roc_and_classes(preview_png=preview)
