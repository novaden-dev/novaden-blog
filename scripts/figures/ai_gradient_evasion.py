"""Figures for src/data/blog/ai-gradient-evasion.md.

Run from the repo root:
    scripts/figures/.venv/bin/python scripts/figures/ai_gradient_evasion.py

The digit is the MNIST 7 from ai_trojan.py. The perturbations in
seven-budgets.svg use random directions: they show the shape each budget
allows, not a real attack.
"""

import random
from pathlib import Path

import numpy as np
from ai_trojan import image
from style import BLUE, INK, MUTED, ORANGE, plt, save

OUT = Path("public/images/ai-gradient-evasion")
OUT.mkdir(parents=True, exist_ok=True)

GRAD = np.array([0.8, 0.45])


def budget_shapes():
    fig, axes = plt.subplots(1, 4, figsize=(12.4, 3.85))
    g = GRAD / np.linalg.norm(GRAD)
    t = np.linspace(0, 2 * np.pi, 400)
    panels = [
        ("L0 ≤ 1: count", "axes", np.array([1.0, 0.0]), "(1, 0)", (1.02, -0.26)),
        ("L1 ≤ 1: total", ([1, 0, -1, 0, 1], [0, 1, 0, -1, 0]), np.array([1.0, 0.0]), "(1, 0)", (1.14, -0.28)),
        ("L2 ≤ 1: length", (np.cos(t), np.sin(t)), g, f"({g[0]:.2f}, {g[1]:.2f})", (0.85, 1.08)),
        ("L∞ ≤ 1: each pixel", ([1, -1, -1, 1, 1], [1, 1, -1, -1, 1]), np.array([1.0, 1.0]), "(1, 1)", (1.0, 1.18)),
    ]
    for ax, (title, shape, best, coord, coord_pos) in zip(axes, panels):
        if shape == "axes":
            ax.plot([-1, 1], [0, 0], color=BLUE, linewidth=3, solid_capstyle="round")
            ax.plot([0, 0], [-1, 1], color=BLUE, linewidth=3, solid_capstyle="round")
        else:
            ax.fill(*shape, color=BLUE, alpha=0.14)
            ax.plot(*shape, color=BLUE, linewidth=2)
        # gradient direction: dashed arrow from the origin
        ax.annotate(
            "", xy=1.32 * g, xytext=(0, 0),
            arrowprops={"arrowstyle": "-|>", "color": MUTED, "linewidth": 1.5,
                        "linestyle": "--", "shrinkA": 0, "shrinkB": 0},
            zorder=4,
        )
        # chosen step: orange arrow and endpoint dot
        ax.annotate(
            "", xy=best, xytext=(0, 0),
            arrowprops={"arrowstyle": "-|>", "color": ORANGE, "linewidth": 2.2,
                        "shrinkA": 0, "shrinkB": 4},
            zorder=5,
        )
        ax.plot(*best, "o", color=ORANGE, markersize=6, zorder=6)
        ax.text(coord_pos[0], coord_pos[1], coord, color=ORANGE, fontsize=9,
                fontweight="bold", ha="center", va="center", zorder=7)
        ax.plot(0, 0, "o", color=INK, markersize=5, zorder=7)
        ax.set_xlim(-1.45, 1.45)
        ax.set_ylim(-1.45, 1.45)
        ax.set_aspect("equal")
        ax.set_xticks([-1, 0, 1])
        ax.set_yticks([-1, 0, 1])
        ax.set_xlabel("change to pixel 1")
        ax.set_title(title, fontsize=11)
    axes[0].set_ylabel("change to pixel 2")
    # Compact shared legend at top
    from matplotlib.lines import Line2D
    handles = [
        Line2D([0], [0], color=MUTED, linewidth=1.5, linestyle="--", label="gradient direction (0.8, 0.45)"),
        Line2D([0], [0], color=ORANGE, linewidth=2.2, marker="o", markersize=5, label="best step inside budget"),
    ]
    fig.legend(handles=handles, loc="upper center", ncol=2, frameon=False,
               fontsize=9.5, bbox_to_anchor=(0.5, 0.99))
    fig.tight_layout(rect=[0, 0.03, 1, 0.90])
    fig.savefig(OUT / "budget-shapes.svg", format="svg", metadata={"Date": None})
    plt.close(fig)


def norms(d):
    d = d.ravel()
    return (
        int(np.count_nonzero(np.abs(d) > 1e-9)),
        float(np.abs(d).sum()),
        float(np.sqrt((d**2).sum())),
        float(np.abs(d).max()),
    )


def seven_budgets():
    x = np.array(image(), dtype=float)
    rng = random.Random(7)
    nrng = np.random.default_rng(7)
    cells = [(r, c) for r in range(28) for c in range(28)]

    l0 = x.copy()
    for r, c in rng.sample(cells, 12):
        l0[r, c] = 1 - l0[r, c]

    l1 = x.copy()
    for r, c in rng.sample(cells, 40):
        l1[r, c] += rng.choice([-0.3, 0.3])

    l2 = x + nrng.normal(0, 0.08, x.shape)

    linf = x + nrng.choice([-0.1, 0.1], x.shape)

    versions = [("L0", l0), ("L1", l1), ("L2", l2), ("L∞", linf)]
    fig, axes = plt.subplots(1, 5, figsize=(12, 3.0))
    axes[0].imshow(x, cmap="gray", vmin=0, vmax=1)
    axes[0].set_title("original")
    for ax, (name, v) in zip(axes[1:], versions):
        v = np.clip(v, 0, 1)
        n0, n1, n2, ninf = norms(v - x)
        print(f"{name}: L0={n0} L1={n1:.1f} L2={n2:.2f} Linf={ninf:.2f}")
        ax.imshow(v, cmap="gray", vmin=0, vmax=1)
        ax.set_title(f"{name} budget")
    for ax in axes:
        ax.set_xticks([])
        ax.set_yticks([])
        ax.grid(False)
        for s in ax.spines.values():
            s.set_visible(False)
    save(fig, OUT / "seven-budgets.svg")


def score(p):
    """Positive on the correct-class side of a curved boundary."""
    return 1.1 - p[0] - 0.4 * p[1] + 0.6 * (p[1] - 0.6) ** 2


def score_grad(p):
    return np.array([-1.0, -0.4 + 1.2 * (p[1] - 0.6)])


def fgsm_vs_deepfool():
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 4.7))
    xs, ys = np.meshgrid(np.linspace(-1.2, 2.0, 300), np.linspace(-1.2, 1.6, 300))
    zs = score((xs, ys))
    origin = np.array([0.0, 0.0])
    for ax in axes:
        ax.contourf(xs, ys, zs, levels=[-10, 0, 10], colors=[ORANGE, BLUE], alpha=0.12)
        ax.contour(xs, ys, zs, levels=[0], colors=[INK], linewidths=2)
        ax.plot(*origin, "o", color=INK, markersize=8, zorder=7)
        ax.text(0.0, -0.18, "input", color=INK, fontsize=10, ha="center")
        ax.text(-1.1, 1.42, "correct class", color=BLUE, fontsize=10)
        ax.text(1.9, 1.42, "wrong class", color=ORANGE, fontsize=10, ha="right")
        ax.set_xlim(-1.2, 2.0)
        ax.set_ylim(-1.2, 1.6)
        ax.set_aspect("equal")
        ax.set_xlabel("pixel 1")
    axes[0].set_ylabel("pixel 2")

    # Left panel: FGSM
    ax = axes[0]
    for eps, style in [(0.5, "--"), (1.0, "-")]:
        sq = ([-eps, eps, eps, -eps, -eps], [-eps, -eps, eps, eps, -eps])
        ax.plot(*sq, color=MUTED, linewidth=1.3, linestyle=style)
    # Single step arrow to the ε = 1 corner; ε = 0.5 is marked as a shorter stop on the same diagonal
    c05 = np.array([0.5, 0.5])
    c10 = np.array([1.0, 1.0])
    ax.annotate("", xy=c10, xytext=origin,
                arrowprops={"arrowstyle": "-|>", "color": ORANGE, "linewidth": 2.2,
                            "shrinkA": 0, "shrinkB": 5}, zorder=5)
    ax.plot(*c05, "o", color="#f8fafc", markeredgecolor=MUTED, markeredgewidth=2,
            markersize=8, zorder=6)
    ax.plot(*c10, "o", color=ORANGE, markersize=8, zorder=6)
    print(f"FGSM eps=0.5: score={score(c05):.3f} L2={np.linalg.norm(c05):.2f}")
    print(f"FGSM eps=1.0: score={score(c10):.3f} L2={np.linalg.norm(c10):.2f}")
    ax.text(0.42, 0.62, "ε = 0.5\nstill correct", color=MUTED, fontsize=9.5, ha="right", va="bottom")
    ax.text(1.12, 1.02, "ε = 1: (1, 1)\nwrong class", color=ORANGE, fontsize=9.5,
            fontweight="bold", ha="left", va="center")
    ax.set_title("FGSM: one step to a corner of the ε square", fontsize=11)

    # Right panel: DeepFool
    ax = axes[1]
    # Dashed straight-line approximation of the boundary at the origin
    g0 = score_grad(origin)
    s0 = score(origin)
    y_line = np.linspace(-0.25, 1.5, 100)
    x_line = -(s0 + g0[1] * y_line) / g0[0]
    ax.plot(x_line, y_line, color=MUTED, linewidth=1.3, linestyle="--", zorder=3)
    ax.text(1.02, -0.52, "straight-line\napproximation", color=MUTED, fontsize=9, ha="center", va="top")

    p = origin.copy()
    total = np.zeros(2)
    pts = [origin.copy()]
    for step in (1, 2, 3):
        g = score_grad(p)
        r = -score(p) / (g @ g) * g
        total += r
        new = origin + total * 1.02
        print(f"DeepFool step {step}: point={new.round(3)} score={score(new):.4f}")
        ax.annotate("", xy=new, xytext=p,
                    arrowprops={"arrowstyle": "-|>", "color": ORANGE, "linewidth": 2.2,
                                "shrinkA": 0, "shrinkB": 5}, zorder=5)
        ax.plot(*new, "o", color=ORANGE, markersize=7, zorder=6)
        pts.append(new.copy())
        p = new
        if score(p) < 0:
            break
    print(f"DeepFool L2={np.linalg.norm(p):.2f}")
    ax.text(0.24, 0.68, "step 1\n(still short)",
            color=MUTED, fontsize=9.5, ha="right", va="center")
    ax.text(pts[2][0] + 0.14, pts[2][1] + 0.16,
            f"step 2: ({pts[2][0]:.2f}, {pts[2][1]:.2f})\njust past boundary",
            color=ORANGE, fontsize=9.5, fontweight="bold", ha="left", va="bottom")
    ax.set_title("DeepFool: shortest steps to the boundary", fontsize=11)
    save(fig, OUT / "fgsm-vs-deepfool.svg")


if __name__ == "__main__":
    budget_shapes()
    seven_budgets()
    fgsm_vs_deepfool()
