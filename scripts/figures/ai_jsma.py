"""Figures for src/data/blog/ai-jsma.md.

Run from the repo root:
    scripts/figures/.venv/bin/python scripts/figures/ai_jsma.py
"""

from pathlib import Path

import numpy as np
from style import BLUE, INK, MUTED, ORANGE, plt, save

OUT = Path("public/images/ai-jsma")
OUT.mkdir(parents=True, exist_ok=True)


def saliency_quadrant(preview_png=None):
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.7))

    # --- Left panel: Saliency score alpha * |beta| in (alpha, beta) plane ---
    ax = axes[0]
    a_vals = np.linspace(-1.0, 2.2, 300)
    b_vals = np.linspace(-2.2, 1.0, 300)
    A, B = np.meshgrid(a_vals, b_vals)
    S = np.where((A > 0) & (B < 0), A * np.abs(B), np.nan)

    # Shade invalid regions lightly
    ax.axvspan(-1.0, 0.0, color=MUTED, alpha=0.07, zorder=1)
    ax.axhspan(0.0, 1.0, color=MUTED, alpha=0.07, zorder=1)

    cs = ax.contourf(A, B, S, levels=[0.0, 0.4, 1.0, 1.8, 2.8, 4.0, 5.0],
                     cmap="Oranges", alpha=0.72, zorder=2)
    ax.contour(A, B, S, levels=[0.4, 1.0, 1.8, 2.8], colors=ORANGE, linewidths=0.9, alpha=0.7, zorder=3)

    ax.axhline(0, color=INK, linewidth=1.2, zorder=4)
    ax.axvline(0, color=INK, linewidth=1.2, zorder=4)

    # Worked-example points matching the post table
    pts = [
        (1.2, -1.5, "P1\n(score 1.80)", ORANGE, (-10, 14)),
        (1.6, -0.4, "P2\n(score 0.64)", BLUE, (-10, -18)),
        (0.9, 0.5, "P3\n(rejected: b > 0)", MUTED, (8, 6)),
        (-0.5, -1.4, "P4\n(rejected: a < 0)", MUTED, (8, 12)),
    ]
    for x, y, label, color, offset in pts:
        ax.plot(x, y, "o", color=color, markersize=7.5, markeredgecolor="#ffffff", markeredgewidth=1.0, zorder=6)
        ax.annotate(
            label,
            xy=(x, y),
            xytext=offset,
            textcoords="offset points",
            fontsize=8.6,
            color=INK if color != MUTED else MUTED,
            fontweight="bold" if color == ORANGE else "normal",
            ha="left" if offset[0] >= 0 else "right",
            va="center",
            zorder=7,
        )

    ax.text(1.10, -2.06, "Valid quadrant (a > 0, b < 0)\nscore = a * |b|",
            color=INK, fontsize=8.8, fontweight="bold", ha="center", va="bottom", zorder=7)
    ax.text(-0.50, 0.55, "Rejected\n(score = 0)", color=MUTED, fontsize=9, ha="center", va="center", zorder=7)

    ax.set_xlim(-1.0, 2.2)
    ax.set_ylim(-2.2, 1.0)
    ax.set_xlabel("Target class gradient (alpha)")
    ax.set_ylabel("Sum of other classes' gradients (beta)")
    ax.set_title("Increasing-pixel saliency map (theta > 0)")

    # --- Right panel: Pairwise vs Single-pixel search cost ---
    ax = axes[1]
    resolutions = ["16x16\n(256)", "28x28\n(784)", "32x32x3\n(3,072)", "64x64x3\n(12,288)"]
    n_vals = np.array([256, 784, 3072, 12288], dtype=float)
    single_ops = n_vals
    pair_ops = n_vals * (n_vals - 1) / 2.0

    x = np.arange(len(resolutions))
    w = 0.36
    b1 = ax.bar(x - w / 2, single_ops, width=w, color=BLUE, alpha=0.85, label="Single-pixel: N")
    b2 = ax.bar(x + w / 2, pair_ops, width=w, color=ORANGE, alpha=0.85, label="Pairwise: N*(N-1)/2")

    ax.set_yscale("log")
    ax.set_xticks(x)
    ax.set_xticklabels(resolutions)
    ax.set_ylabel("Candidates checked per step (log scale)")
    ax.set_xlabel("Image size (total features N)")
    ax.set_title("Pairwise JSMA grows quadratically with pixels")
    ax.set_ylim(1e2, 4e8)

    for bar, val in zip(b1, single_ops):
        lbl = f"{int(val):,}" if val < 10000 else f"{val/1e3:.1f}k"
        ax.text(bar.get_x() + bar.get_width() / 2, val * 1.25, lbl,
                ha="center", va="bottom", fontsize=8.2, color=BLUE, fontweight="bold")
    for bar, val in zip(b2, pair_ops):
        if val >= 1e6:
            lbl = f"{val/1e6:.1f}M"
        elif val >= 1e3:
            lbl = f"{val/1e3:.0f}k"
        else:
            lbl = f"{int(val)}"
        ax.text(bar.get_x() + bar.get_width() / 2, val * 1.25, lbl,
                ha="center", va="bottom", fontsize=8.2, color=ORANGE, fontweight="bold")

    ax.legend(loc="upper left", frameon=True, facecolor="#ffffff", edgecolor="#e2e8f0", fontsize=9)

    if preview_png:
        fig.tight_layout()
        fig.savefig(preview_png, dpi=150)
    save(fig, OUT / "saliency-map.svg")


if __name__ == "__main__":
    import sys

    preview = sys.argv[1] if len(sys.argv) > 1 else None
    saliency_quadrant(preview)
    print(f"Wrote {OUT / 'saliency-map.svg'}")
