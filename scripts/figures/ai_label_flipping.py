"""Figures for src/data/blog/ai-label-flipping.md.

Run from the repo root:
    scripts/figures/.venv/bin/python scripts/figures/ai_label_flipping.py
"""

from pathlib import Path

import numpy as np
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap

from style import plt, save

OUT = Path("public/images/ai-label-flipping")
OUT.mkdir(parents=True, exist_ok=True)

# Match Excalidraw white card and Nunito font used alongside this plot.
FONTS = Path(__file__).parent / "fonts"
for f in FONTS.glob("nunito-*.ttf"):
    font_manager.fontManager.addfont(str(f))

INK = "#1e1e1e"
MUTED = "#495057"
BLUE = "#1971c2"
ORANGE = "#e8590c"
WHITE = "#ffffff"

plt.rcParams.update(
    {
        "font.family": "Nunito ExtraLight",
        "figure.facecolor": WHITE,
        "axes.facecolor": WHITE,
        "savefig.facecolor": WHITE,
        "text.color": INK,
        "axes.labelcolor": INK,
        "axes.titlecolor": INK,
        "axes.edgecolor": MUTED,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "grid.color": "#e9ecef",
    }
)


def fit_logistic(X, y, lr=0.1, steps=2000, reg=1e-2):
    w = np.zeros(X.shape[1])
    b = 0.0
    n = len(y)
    for _ in range(steps):
        p = 1.0 / (1.0 + np.exp(-(X @ w + b)))
        err = p - y
        w -= lr * ((X.T @ err) / n + reg * w)
        b -= lr * err.mean()
    return w, b


def predict_proba(X, w, b):
    return 1.0 / (1.0 + np.exp(-(X @ w + b)))


def flipping():
    rng = np.random.default_rng(38)
    n_per_class = 80
    c0 = rng.normal(loc=[-1.7, -1.5], scale=0.75, size=(n_per_class, 2))
    c1 = rng.normal(loc=[1.7, 1.5], scale=0.75, size=(n_per_class, 2))
    X = np.vstack([c0, c1])
    y_clean = np.array([0] * n_per_class + [1] * n_per_class, dtype=float)

    # Flip 40% of labels at random within each class (matching balanced random flipping)
    n_flip_each = int(n_per_class * 0.40)
    flip0 = rng.choice(n_per_class, size=n_flip_each, replace=False)
    flip1 = n_per_class + rng.choice(n_per_class, size=n_flip_each, replace=False)
    flipped_mask = np.zeros(len(y_clean), dtype=bool)
    flipped_mask[np.concatenate([flip0, flip1])] = True
    y_flipped = y_clean.copy()
    y_flipped[flipped_mask] = 1.0 - y_flipped[flipped_mask]

    clf_clean = fit_logistic(X, y_clean)
    clf_flip = fit_logistic(X, y_flipped)

    xmin, xmax = -4.2, 4.2
    ymin, ymax = -3.8, 3.8
    xx, yy = np.meshgrid(np.linspace(xmin, xmax, 220), np.linspace(ymin, ymax, 220))
    grid = np.c_[xx.ravel(), yy.ravel()]

    cmap = LinearSegmentedColormap.from_list("blue_white_orange", [BLUE, WHITE, ORANGE])

    fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.3), sharex=True, sharey=True)
    panels = [
        (axes[0], clf_clean, y_clean, np.zeros(len(y_clean), dtype=bool), "Clean labels (0% flipped)"),
        (axes[1], clf_flip, y_flipped, flipped_mask, "40% random labels flipped"),
    ]

    for ax, (w, b), y, fmask, title in panels:
        probs = predict_proba(grid, w, b).reshape(xx.shape)
        ax.imshow(
            probs,
            origin="lower",
            extent=[xmin, xmax, ymin, ymax],
            cmap=cmap,
            vmin=0.0,
            vmax=1.0,
            alpha=0.38,
            aspect="auto",
        )
        ax.contour(xx, yy, probs, levels=[0.5], colors=[INK], linewidths=2.2)

        for cls, color, name in [(0, BLUE, "label 0 (not spam)"), (1, ORANGE, "label 1 (spam)")]:
            keep = (~fmask) & (y == cls)
            ax.scatter(
                X[keep, 0],
                X[keep, 1],
                c=color,
                s=34,
                edgecolors=WHITE,
                linewidths=0.6,
                label=name,
                zorder=4,
            )
            flp = fmask & (y == cls)
            if flp.any():
                ax.scatter(
                    X[flp, 0],
                    X[flp, 1],
                    c=color,
                    marker="x",
                    s=46,
                    linewidths=1.8,
                    zorder=5,
                )

        ax.set_title(title, fontsize=12.5, pad=8)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.grid(False)
        for spine in ax.spines.values():
            spine.set_visible(True)
            spine.set_color("#ced4da")

    axes[0].legend(loc="upper left", frameon=True, facecolor=WHITE, edgecolor="#e9ecef", fontsize=9.5)
    axes[1].text(
        0.03,
        0.95,
        "× = flipped label\nfaint shading = low confidence (40-60%)",
        transform=axes[1].transAxes,
        va="top",
        fontsize=9.2,
        color=MUTED,
        bbox=dict(boxstyle="round,pad=0.3", facecolor=WHITE, edgecolor="#e9ecef", alpha=0.92),
    )

    save(fig, OUT / "flipping.svg")


if __name__ == "__main__":
    flipping()
    print("wrote", sorted(p.name for p in OUT.iterdir()))
