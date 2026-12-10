"""Figures for src/data/blog/ai-deepfool.md.

Run from the repo root:
    scripts/figures/.venv/bin/python scripts/figures/ai_deepfool.py
"""

from pathlib import Path

import numpy as np
from style import BLUE, INK, MUTED, ORANGE, plt, save

OUT = Path("public/images/ai-deepfool")
OUT.mkdir(parents=True, exist_ok=True)


def boundary_line(ax, n, d, xlim, ylim, **kwargs):
    """Plot the straight line n · p = d clipped to [xlim, ylim]."""
    xs = np.linspace(xlim[0], xlim[1], 400)
    if abs(n[1]) > 1e-6:
        ys = (d - n[0] * xs) / n[1]
        mask = (ys >= ylim[0]) & (ys <= ylim[1])
        ax.plot(xs[mask], ys[mask], **kwargs)
    else:
        x0 = d / n[0]
        ax.plot([x0, x0], [ylim[0], ylim[1]], **kwargs)


def curved_gap(p):
    """Score gap f_B(p) - f_A(p): negative in class A, positive in class B.

    Curves away from the origin near the initial tangent direction so step 1
    lands visibly short of the true boundary and step 2 bends to cross it.
    """
    return -0.60 + 0.85 * p[0] + 0.35 * p[1] - 0.55 * (p[0] - 0.55 * p[1]) ** 2


def curved_grad(p):
    """Gradient of curved_gap(p) = grad(f_B) - grad(f_A)."""
    u = p[0] - 0.55 * p[1]
    dfdx = 0.85 - 2 * 0.55 * u
    dfdy = 0.35 - 2 * 0.55 * u * (-0.55)
    return np.array([dfdx, dfdy])


def multiclass_boundaries(preview_png=None):
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.9))
    xlim = (-1.35, 1.55)
    ylim = (-1.25, 1.45)
    origin = np.array([0.0, 0.0])

    # --- Left panel: comparing distances to 3 competing boundaries ---
    ax = axes[0]
    xs, ys = np.meshgrid(np.linspace(*xlim, 350), np.linspace(*ylim, 350))

    nB = np.array([0.88, 0.475])
    nB /= np.linalg.norm(nB)
    dB = 0.62

    nC = np.array([-0.55, 0.835])
    nC /= np.linalg.norm(nC)
    dC = 0.96

    nD = np.array([0.22, -0.975])
    nD /= np.linalg.norm(nD)
    dD = 1.05

    gB = nB[0] * xs + nB[1] * ys - dB
    gC = nC[0] * xs + nC[1] * ys - dC
    gD = nD[0] * xs + nD[1] * ys - dD
    inside_A = (gB < 0) & (gC < 0) & (gD < 0)

    ax.contourf(xs, ys, inside_A.astype(float), levels=[-0.5, 0.5, 1.5],
                colors=[ORANGE, BLUE], alpha=0.11)
    boundary_line(ax, nB, dB, xlim, ylim, color=ORANGE, linewidth=2.2)
    boundary_line(ax, nC, dC, xlim, ylim, color=MUTED, linewidth=1.6, linestyle="--")
    boundary_line(ax, nD, dD, xlim, ylim, color=MUTED, linewidth=1.6, linestyle="--")

    pB = dB * nB
    pC = dC * nC
    pD = dD * nD

    for pt, color, ls, lw in [
        (pC, MUTED, "--", 1.5),
        (pD, MUTED, "--", 1.5),
        (pB, ORANGE, "-", 2.4),
    ]:
        ax.annotate(
            "", xy=pt, xytext=origin,
            arrowprops={"arrowstyle": "-|>", "color": color, "linewidth": lw,
                        "linestyle": ls, "shrinkA": 0, "shrinkB": 3},
            zorder=5,
        )

    ax.plot(*origin, "o", color=INK, markersize=8, zorder=7)
    ax.plot(*pB, "o", color=ORANGE, markersize=7, zorder=7)

    ax.text(-0.14, -0.15, "input\n(class A)", color=INK, fontsize=9.5, ha="right", va="top")
    ax.text(0.24, 0.28, f"d = {dB:.2f}\n(closest)", color=ORANGE, fontsize=9.5,
            fontweight="bold", ha="center", va="bottom")
    ax.text(-0.56, 0.44, f"d = {dC:.2f}", color=MUTED, fontsize=9, ha="right", va="center")
    ax.text(0.24, -0.62, f"d = {dD:.2f}", color=MUTED, fontsize=9, ha="left", va="center")

    ax.text(1.44, 1.15, "class B", color=ORANGE, fontsize=10, fontweight="bold", ha="right")
    ax.text(-1.26, 1.28, "class C", color=MUTED, fontsize=10, ha="left")
    ax.text(0.58, -1.16, "class D", color=MUTED, fontsize=10, ha="center")

    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_aspect("equal")
    ax.set_xlabel("change to pixel 1")
    ax.set_ylabel("change to pixel 2")
    ax.set_title("1. Pick the closest linearized boundary", fontsize=11)

    # --- Right panel: stepping toward a curved boundary + overshoot ---
    ax = axes[1]
    zs = curved_gap((xs, ys))
    ax.contourf(xs, ys, zs, levels=[-10, 0, 10], colors=[BLUE, ORANGE], alpha=0.13)
    ax.contour(xs, ys, zs, levels=[0], colors=[INK], linewidths=2.2)

    # Linearized tangent line at origin
    f0 = curved_gap(origin)
    g0 = curved_grad(origin)
    boundary_line(ax, g0, -f0, xlim, ylim, color=MUTED, linewidth=1.4, linestyle="--")

    # DeepFool steps
    p = origin.copy()
    pts = [origin.copy()]
    r_tot = np.zeros(2)
    for step_idx in range(1, 5):
        f_val = curved_gap(p)
        if f_val >= -1e-3:
            break
        g_val = curved_grad(p)
        r_i = (-f_val / np.dot(g_val, g_val)) * g_val
        r_tot = r_tot + r_i
        p = origin + r_tot
        pts.append(p.copy())
        print(f"DeepFool step {step_idx}: pt={p.round(3)} gap={curved_gap(p):.4f} L2={np.linalg.norm(p):.3f}")

    # Apply overshoot so the final point sits visibly past the curved boundary
    p_over = origin + 1.14 * r_tot
    print(f"Overshoot: pt={p_over.round(3)} gap={curved_gap(p_over):.4f} L2={np.linalg.norm(p_over):.3f}")

    for i in range(len(pts) - 1):
        ax.annotate(
            "", xy=pts[i + 1], xytext=pts[i],
            arrowprops={"arrowstyle": "-|>", "color": ORANGE, "linewidth": 2.3,
                        "shrinkA": 0, "shrinkB": 4},
            zorder=5,
        )
        ax.plot(*pts[i + 1], "o", color=ORANGE, markersize=6.5, zorder=6)

    ax.annotate(
        "", xy=p_over, xytext=pts[-1],
        arrowprops={"arrowstyle": "-|>", "color": BLUE, "linewidth": 2.3,
                    "shrinkA": 0, "shrinkB": 3},
        zorder=7,
    )
    ax.plot(*p_over, "o", color=BLUE, markersize=7.5, zorder=8)
    ax.plot(*origin, "o", color=INK, markersize=8, zorder=7)

    ax.text(-0.10, -0.14, "input", color=INK, fontsize=9.5, ha="right", va="top")
    ax.text(-1.25, 1.28, "class A\n(original)", color=BLUE, fontsize=10, ha="left", va="top")
    ax.text(1.44, 1.28, "class B\n(flipped)", color=ORANGE, fontsize=10, fontweight="bold", ha="right", va="top")

    ax.annotate(
        "flat estimate\nat input",
        xy=(0.94, -0.57),
        xytext=(0.15, -0.88),
        color=MUTED,
        fontsize=9,
        ha="left",
        va="top",
        arrowprops={"arrowstyle": "-", "color": MUTED, "linewidth": 1.0},
    )

    if len(pts) >= 2:
        ax.annotate(
            "step 1 (short)",
            xy=pts[1],
            xytext=(0.14, -0.44),
            color=ORANGE,
            fontsize=9,
            ha="center",
            va="top",
            arrowprops={"arrowstyle": "-", "color": ORANGE, "linewidth": 1.0},
        )
    if len(pts) >= 3:
        ax.annotate(
            "step 2 (hits curve)",
            xy=pts[2],
            xytext=(-0.22, 0.62),
            color=ORANGE,
            fontsize=9,
            ha="center",
            va="bottom",
            arrowprops={"arrowstyle": "-", "color": ORANGE, "linewidth": 1.0},
        )

    ax.annotate(
        "overshoot\n(cleanly across)",
        xy=p_over,
        xytext=(1.12, 0.78),
        color=BLUE,
        fontsize=9.2,
        fontweight="bold",
        ha="center",
        va="bottom",
        arrowprops={"arrowstyle": "->", "color": BLUE, "linewidth": 1.3},
    )

    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_aspect("equal")
    ax.set_xlabel("change to pixel 1")
    ax.set_title("2. Follow a curved boundary and overshoot", fontsize=11)

    if preview_png:
        fig.tight_layout()
        fig.savefig(preview_png, format="png", dpi=150)
    save(fig, OUT / "multiclass-boundaries.svg")


if __name__ == "__main__":
    import sys
    png = sys.argv[1] if len(sys.argv) > 1 else None
    multiclass_boundaries(preview_png=png)
    print("wrote", sorted(p.name for p in OUT.iterdir()))
