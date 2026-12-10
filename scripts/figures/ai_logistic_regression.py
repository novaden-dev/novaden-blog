"""Figures for src/data/blog/ai-logistic-regression.md.

Run from the repo root:
    scripts/figures/.venv/bin/python scripts/figures/ai_logistic_regression.py
"""

from pathlib import Path

import numpy as np

from style import BLUE, INK, MUTED, ORANGE, plt, save

OUT = Path("public/images/ai-logistic-regression")
OUT.mkdir(parents=True, exist_ok=True)

# The model in the post: z = 0.3 * failed + 0.8 * usernames - 6
W1, W2, B = 0.3, 0.8, -6.0


def sigmoid(z):
    return 1 / (1 + np.exp(-z))


def boundary():
    # Only the named sources from the post's tables, plus one benign source the model gets wrong.
    sources = [
        # (failed, usernames, label, attack, label offset in points, alignment)
        (5, 1, "user who forgot a password", False, (0, 14), "center"),
        (20, 1, "brute force", True, (0, 20), "center"),
        (8, 1, "the same brute force, slowed down", True, (0, -14), "center"),
        (2, 7, "password spraying", True, (10, 6), "left"),
        (12, 6, "brute force plus spraying", True, (10, 4), "left"),
        (10, 5, "admin testing 5 accounts (benign)", False, (10, -4), "left"),
    ]
    xs = np.array([0, 25])
    line = (-B - W1 * xs) / W2  # usernames where the score is exactly 0

    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.grid(False)
    ax.set_xlim(0, 25)
    ax.set_ylim(0, 10)
    ax.fill_between(xs, 0, line, color="#dbeafe", zorder=0)
    ax.fill_between(xs, line, 10, color="#ffedd5", zorder=0)
    ax.plot(xs, line, color=INK, lw=2.5, zorder=2)
    ax.text(1, 3.0, "not flagged\nscore below 0", fontsize=11, color=BLUE, weight="bold", va="bottom")
    ax.text(24.5, 9.5, "flagged\nscore above 0", fontsize=11, color=ORANGE, weight="bold", ha="right", va="top")
    # Horizontal label off the line, with a pointer, so it never overlaps the line.
    ax.annotate("decision boundary\nscore = 0, p = 0.5", xy=(13, (-B - W1 * 13) / W2), xytext=(14.6, 3.3),
                fontsize=10, color=INK, ha="left", va="center",
                arrowprops=dict(arrowstyle="-", color=INK, lw=1), zorder=5)
    ax.annotate("", xy=(8.35, 1), xytext=(19.65, 1),
                arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.8, mutation_scale=16), zorder=3)
    for f, u, label, attack, off, ha in sources:
        p = sigmoid(W1 * f + W2 * u + B)
        if attack:
            ax.scatter(f, u, color=ORANGE, marker="^", s=90, zorder=4, edgecolor="white", linewidth=0.8)
        else:
            ax.scatter(f, u, color=BLUE, marker="o", s=70, zorder=4, edgecolor="white", linewidth=0.8)
        ax.annotate(f"{label}: p = {p:.2f}".replace("p = 0.02", "p = 0.024"), (f, u), xytext=off,
                    textcoords="offset points", ha=ha, va="center", fontsize=9.5, color=INK, zorder=5)
    ax.scatter([], [], color=BLUE, marker="o", s=60, label="benign source")
    ax.scatter([], [], color=ORANGE, marker="^", s=70, label="attack source")
    ax.legend(loc="upper center", frameon=True, facecolor="white", fontsize=9)
    ax.set_xlabel("failed logins in the last 10 minutes")
    ax.set_ylabel("distinct usernames tried")
    ax.set_title("The decision boundary")
    save(fig, OUT / "boundary.svg")


def separation():
    # Perfect separation: every benign source tried 1-4 usernames, every attack 5-9.
    benign = [1, 1, 2, 2, 3, 4]
    attack = [5, 6, 6, 7, 8, 9]
    cut = 4.5
    u = np.linspace(0, 10, 400)
    fig, ax = plt.subplots(figsize=(8, 4.4))
    ax.set_xlim(0, 10)
    ax.set_ylim(-0.08, 1.08)
    for (w, color, lw), ty in zip([(1, "#94a3b8", 2), (3, MUTED, 2.2), (10, INK, 2.6)], [0.22, 0.38, 0.54]):
        ax.plot(u, sigmoid(w * (u - cut)), color=color, lw=lw, zorder=2)
        p5 = sigmoid(w * (5 - cut))
        ax.scatter(5, p5, color=color, s=40, zorder=6, edgecolor="white", linewidth=0.8)
        ax.annotate(f"weight {w}: 5 usernames gives {p5:.2f}", (5, p5), xytext=(6.3, ty),
                    va="center", fontsize=9.5, color=INK,
                    arrowprops=dict(arrowstyle="-", color=color, lw=1, shrinkA=2, shrinkB=4))
    ax.scatter(benign, [0] * len(benign), color=BLUE, s=60, zorder=5, label="benign source in training", clip_on=False)
    ax.scatter(attack, [1] * len(attack), color=ORANGE, marker="^", s=75, zorder=5, label="attack source in training", clip_on=False)
    ax.axvline(cut, color=MUTED, lw=1, ls=":", zorder=1)
    ax.set_xlabel("distinct usernames tried")
    ax.set_ylabel("probability of attack")
    ax.set_title("Perfect separation: the weight keeps growing")
    ax.legend(loc="upper left", frameon=True, facecolor="white", fontsize=9)
    save(fig, OUT / "separation.svg")


if __name__ == "__main__":
    boundary()
    separation()
    for f, u in [(5, 1), (12, 6), (20, 1), (2, 7), (8, 1), (10, 5)]:
        z = W1 * f + W2 * u + B
        print(f"failed={f} users={u} z={z:.2f} p={sigmoid(z):.3f}")
    print("odds x per failed", np.exp(W1), "per username", np.exp(W2))
    print("wrote", sorted(p.name for p in OUT.iterdir()))
