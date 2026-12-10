"""Figures for src/data/blog/ai-privacy.md.

Run from the repo root:
    scripts/figures/.venv/bin/python scripts/figures/ai_privacy.py
"""

from pathlib import Path
import sys

import numpy as np
from style import BLUE, INK, MUTED, ORANGE, plt, save

OUT = Path("public/images/ai-privacy")
OUT.mkdir(parents=True, exist_ok=True)


def confidence_gap(preview_png=None):
    rng = np.random.default_rng(42)

    # Overfitted model: members pile up near 1.0, non-members spread lower
    overfit_members = np.clip(rng.beta(14.0, 1.1, size=2500), 0.05, 0.999)
    overfit_nonmembers = np.clip(rng.beta(4.8, 2.2, size=2500), 0.05, 0.999)

    # Well-generalized / regularized model: nearly identical distributions
    gen_members = np.clip(rng.beta(6.5, 2.1, size=2500), 0.05, 0.999)
    gen_nonmembers = np.clip(rng.beta(6.1, 2.2, size=2500), 0.05, 0.999)

    bins = np.linspace(0.15, 1.0, 30)

    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.6), sharey=True)

    # Left panel: Overfitted classifier
    ax = axes[0]
    ax.hist(
        overfit_nonmembers,
        bins=bins,
        density=True,
        color=BLUE,
        alpha=0.35,
        edgecolor=BLUE,
        linewidth=1.2,
        label="Unseen non-members",
    )
    ax.hist(
        overfit_members,
        bins=bins,
        density=True,
        color=ORANGE,
        alpha=0.45,
        edgecolor=ORANGE,
        linewidth=1.2,
        label="Training members",
    )
    thresh = 0.90
    ax.axvline(thresh, color=INK, linestyle="--", linewidth=1.6)
    ax.annotate(
        "Threshold = 0.90\nPredict 'member' to the right",
        xy=(thresh, 6.6),
        xytext=(0.32, 6.2),
        fontsize=9.5,
        color=INK,
        arrowprops={"arrowstyle": "-|>", "color": INK, "linewidth": 1.2},
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "#ffffff", "edgecolor": MUTED, "linewidth": 0.9},
    )
    ax.set_title("Overfitted model: wide confidence gap", pad=10)
    ax.set_xlabel("Model confidence in the true class")
    ax.set_ylabel("Density of records")
    ax.set_xlim(0.15, 1.01)
    ax.set_ylim(0, 10.2)
    ax.legend(loc="upper left", frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1", fontsize=9.5)

    # Right panel: Generalized / hardened model
    ax = axes[1]
    ax.hist(
        gen_nonmembers,
        bins=bins,
        density=True,
        color=BLUE,
        alpha=0.35,
        edgecolor=BLUE,
        linewidth=1.2,
        label="Unseen non-members",
    )
    ax.hist(
        gen_members,
        bins=bins,
        density=True,
        color=ORANGE,
        alpha=0.45,
        edgecolor=ORANGE,
        linewidth=1.2,
        label="Training members",
    )
    ax.text(
        0.22,
        6.2,
        "Distributions overlap:\nconfidence scores give\nlittle membership signal",
        fontsize=9.5,
        color=INK,
        bbox={"boxstyle": "round,pad=0.4", "facecolor": "#ffffff", "edgecolor": MUTED, "linewidth": 0.9},
    )
    ax.set_title("Generalized or private model: overlapping scores", pad=10)
    ax.set_xlabel("Model confidence in the true class")
    ax.set_xlim(0.15, 1.01)
    ax.legend(loc="upper left", frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1", fontsize=9.5)

    if preview_png:
        fig.tight_layout()
        fig.savefig(preview_png, dpi=160)

    save(fig, OUT / "confidence-gap.svg")


if __name__ == "__main__":
    preview = sys.argv[1] if len(sys.argv) > 1 else None
    confidence_gap(preview_png=preview)
