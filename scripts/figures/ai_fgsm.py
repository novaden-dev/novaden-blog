"""Figures for src/data/blog/ai-fgsm.md.

Run from the repo root:
    scripts/figures/.venv/bin/python scripts/figures/ai_fgsm.py
"""

from pathlib import Path

import numpy as np
from style import BLUE, INK, MUTED, ORANGE, plt, save

OUT = Path("public/images/ai-fgsm")
OUT.mkdir(parents=True, exist_ok=True)


def score(p):
    """Positive on the correct-class side; negative inside a curved wrong-class region."""
    return 0.55 - 0.72 * p[0] + 0.78 * (p[1] + 0.62 * p[0] - 0.15) ** 2


def loss_grad(p):
    """Gradient of -score(p) (raising loss lowers score)."""
    u = p[1] + 0.62 * p[0] - 0.15
    dfdx = -0.72 + 2 * 0.78 * 0.62 * u
    dfdy = 2 * 0.78 * u
    return np.array([-dfdx, -dfdy])


def fgsm_vs_ifgsm():
    fig, axes = plt.subplots(1, 2, figsize=(10.6, 4.7))
    xs, ys = np.meshgrid(np.linspace(-1.25, 1.72, 350), np.linspace(-1.25, 1.35, 350))
    zs = score((xs, ys))
    origin = np.array([0.0, 0.0])
    sq = ([-1, 1, 1, -1, -1], [-1, -1, 1, 1, -1])

    for ax in axes:
        ax.contourf(xs, ys, zs, levels=[-10, 0, 10], colors=[ORANGE, BLUE], alpha=0.13)
        ax.contour(xs, ys, zs, levels=[0], colors=[INK], linewidths=2)
        ax.plot(*sq, color=MUTED, linewidth=1.4, linestyle="--")
        ax.plot(*origin, "o", color=INK, markersize=8, zorder=7)
        ax.text(-0.08, -0.17, "input", color=INK, fontsize=10, ha="center")
        ax.text(-1.15, 1.18, "correct class", color=BLUE, fontsize=10)
        ax.text(1.66, -0.82, "wrong class", color=ORANGE, fontsize=10, ha="right")
        ax.text(-0.94, -0.94, "ε = 1 box", color=MUTED, fontsize=9, ha="left", va="bottom")
        ax.set_xlim(-1.25, 1.72)
        ax.set_ylim(-1.25, 1.35)
        ax.set_aspect("equal")
        ax.set_xlabel("change to pixel 1")
    axes[0].set_ylabel("change to pixel 2")

    # Left panel: single-step FGSM
    ax = axes[0]
    g0 = loss_grad(origin)
    fgsm_pt = np.clip(origin + 1.0 * np.sign(g0), -1.0, 1.0)
    ax.annotate(
        "", xy=fgsm_pt, xytext=origin,
        arrowprops={"arrowstyle": "-|>", "color": ORANGE, "linewidth": 2.2,
                    "shrinkA": 0, "shrinkB": 5},
        zorder=5,
    )
    ax.plot(*fgsm_pt, "o", color="#f8fafc", markeredgecolor=ORANGE, markeredgewidth=2.2,
            markersize=8, zorder=6)
    ax.text(0.92, 1.11, "FGSM: (1, 1)\nstill correct", color=ORANGE, fontsize=9.5,
            fontweight="bold", ha="right", va="bottom")
    print(f"FGSM: g0={g0.round(3)} pt={fgsm_pt} score={score(fgsm_pt):.3f}")
    ax.set_title("FGSM: one big step (ε = 1)", fontsize=11)

    # Right panel: 3-step I-FGSM (alpha = 0.35, clipped to eps = 1)
    ax = axes[1]
    p = origin.copy()
    alpha = 0.35
    pts = [origin.copy()]
    for step in range(1, 4):
        g = loss_grad(p)
        new = np.clip(p + alpha * np.sign(g), -1.0, 1.0)
        ax.annotate(
            "", xy=new, xytext=p,
            arrowprops={"arrowstyle": "-|>", "color": ORANGE, "linewidth": 2.2,
                        "shrinkA": 0, "shrinkB": 5},
            zorder=5,
        )
        ax.plot(*new, "o", color=ORANGE, markersize=7, zorder=6)
        pts.append(new.copy())
        print(f"I-FGSM step {step}: grad={g.round(3)} pt={new.round(2)} score={score(new):.3f}")
        p = new

    ax.text(pts[1][0], pts[1][1] + 0.13, "step 1", color=MUTED, fontsize=9, ha="center")
    ax.text(pts[2][0] + 0.04, pts[2][1] + 0.14, "step 2", color=MUTED, fontsize=9, ha="center")
    ax.text(0.62, -0.48,
            f"step 3: ({pts[3][0]:.2g}, {pts[3][1]:.2f})\nwrong class",
            color=ORANGE, fontsize=9.5, fontweight="bold", ha="right", va="top")
    ax.set_title("I-FGSM: 3 small steps (α = 0.35, ε = 1)", fontsize=11)

    save(fig, OUT / "fgsm-vs-ifgsm.svg")


if __name__ == "__main__":
    fgsm_vs_ifgsm()
