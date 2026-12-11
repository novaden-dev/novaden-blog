"""Figures for src/data/blog/ai-elasticnet.md.

Run from the repo root:
    scripts/figures/.venv/bin/python scripts/figures/ai_elasticnet.py
"""

from pathlib import Path

import numpy as np
from style import BLUE, INK, MUTED, ORANGE, plt, save

OUT = Path("public/images/ai-elasticnet")
OUT.mkdir(parents=True, exist_ok=True)


def soft_threshold_and_beta_tradeoff(preview_png=None):
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.6))

    # --- Left panel: Soft thresholding operator S_tau(d) ---
    ax = axes[0]
    tau = 0.25
    d = np.linspace(-0.75, 0.75, 400)
    shrunk = np.sign(d) * np.maximum(np.abs(d) - tau, 0.0)

    ax.axvspan(-tau, tau, color=ORANGE, alpha=0.10, zorder=1)
    ax.axhline(0, color=MUTED, linewidth=0.9, zorder=2)
    ax.axvline(0, color=MUTED, linewidth=0.9, zorder=2)
    ax.plot(d, d, color=MUTED, linestyle="--", linewidth=1.4, label="No shrinkage (y = d)", zorder=3)
    ax.plot(d, shrunk, color=BLUE, linewidth=2.6, label="Soft-thresholded shift", zorder=4)

    ax.plot([-tau, tau], [0, 0], "o", color=ORANGE, markersize=6, zorder=5)
    ax.annotate(
        "dead zone\n[-t, +t] -> 0",
        xy=(0.0, 0.02),
        xytext=(0.0, 0.36),
        color=ORANGE,
        fontsize=9.5,
        fontweight="bold",
        ha="center",
        arrowprops={"arrowstyle": "-|>", "color": ORANGE, "linewidth": 1.4},
    )
    ax.annotate(
        "shifted inward\nby t",
        xy=(0.55, 0.30),
        xytext=(0.24, 0.56),
        color=BLUE,
        fontsize=9.2,
        ha="center",
        arrowprops={"arrowstyle": "-|>", "color": BLUE, "linewidth": 1.3},
    )

    ax.set_xlim(-0.75, 0.75)
    ax.set_ylim(-0.62, 0.72)
    ax.set_xlabel("Candidate pixel shift before thresholding (d)")
    ax.set_ylabel("Kept pixel shift after thresholding")
    ax.set_title("Soft thresholding snaps small shifts to zero")
    ax.legend(loc="lower right", frameon=True, facecolor="#ffffff", edgecolor="#e2e8f0", fontsize=9)

    # --- Right panel: Effect of beta on L0 (pixels changed) vs L2 ---
    ax = axes[1]
    betas = np.array([0.0, 0.005, 0.01, 0.02, 0.05, 0.10])
    x_pos = np.arange(len(betas))
    # Representative trade-off curve on MNIST-scale images (784 pixels)
    l0_pct = np.array([62.0, 28.0, 17.5, 11.0, 6.2, 4.1])
    l2_vals = np.array([1.45, 1.62, 1.82, 2.15, 2.70, 3.25])

    bars = ax.bar(x_pos, l0_pct, width=0.52, color=BLUE, alpha=0.80, label="% of pixels changed (L0)")
    ax.set_xticks(x_pos)
    ax.set_xticklabels([f"{b:g}" for b in betas])
    ax.set_xlabel("L1 sparsity weight (beta)")
    ax.set_ylabel("Changed pixels (% of image)", color=BLUE)
    ax.tick_params(axis="y", labelcolor=BLUE)
    ax.set_ylim(0, 76)
    ax.set_title("Higher beta cuts L0 but raises L2")

    for bar, val in zip(bars, l0_pct):
        if val >= 25:
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                val - 4.8,
                f"{val:.0f}%",
                ha="center",
                va="top",
                fontsize=8.5,
                color="#ffffff",
                fontweight="bold",
            )
        else:
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                val + 1.8,
                f"{val:.0f}%",
                ha="center",
                va="bottom",
                fontsize=8.5,
                color=BLUE,
                fontweight="bold",
            )

    ax2 = ax.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_color(ORANGE)
    ax2.plot(x_pos, l2_vals, color=ORANGE, marker="o", linewidth=2.3, markersize=6, label="Mean L2 distance")
    ax2.set_ylabel("Mean L2 distance", color=ORANGE)
    ax2.tick_params(axis="y", labelcolor=ORANGE)
    ax2.set_ylim(0, 3.8)
    ax2.grid(False)

    ax.annotate(
        "beta = 0\n(pure L2)",
        xy=(0, 62.0),
        xytext=(1.1, 66.5),
        color=MUTED,
        fontsize=8.8,
        ha="left",
        arrowprops={"arrowstyle": "-|>", "color": MUTED, "linewidth": 1.2},
    )

    # Combined legend
    lines1, labels1 = ax.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(
        lines1 + lines2,
        labels1 + labels2,
        loc="upper right",
        frameon=True,
        facecolor="#ffffff",
        edgecolor="#e2e8f0",
        fontsize=8.8,
    )

    if preview_png:
        fig.tight_layout()
        fig.savefig(preview_png, dpi=150)
    save(fig, OUT / "soft-thresholding.svg")


if __name__ == "__main__":
    import sys

    preview = sys.argv[1] if len(sys.argv) > 1 else None
    soft_threshold_and_beta_tradeoff(preview)
    print(f"Wrote {OUT / 'soft-thresholding.svg'}")
