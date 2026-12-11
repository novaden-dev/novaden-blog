"""Figures for src/data/blog/ai-svms.md.

Run from the repo root:
    scripts/figures/.venv/bin/python scripts/figures/ai_svms.py
"""

from pathlib import Path

import numpy as np

from style import BLUE, INK, MUTED, ORANGE, plt, save

OUT = Path("public/images/ai-svms")
OUT.mkdir(parents=True, exist_ok=True)

# Exact hard-margin SVM in the post:
#   score = 0.06 * subdomain_len + 0.08 * unique_subdomains - 3.0
# Weight length = sqrt(0.06^2 + 0.08^2) = 0.10, so half-margin = 10.0, total margin = 20.0.
W = np.array([0.06, 0.08])
B = -3.0

# Training points for the DNS tunneling example.
# Support vectors sit exactly on score = -1 and score = +1:
#   Benign SVs:    (12, 16), (20, 10)
#   Tunneling SVs: (28, 29)
BENIGN_PTS = np.array(
    [
        [6, 5],
        [8, 5],
        [7, 11],
        [10, 8],
        [14, 5],
        [16, 4],
        [11, 13],
        [12, 16],  # support vector (score = -1.0)
        [20, 10],  # support vector (score = -1.0)
        [18, 6],
    ],
    dtype=float,
)

TUNNEL_PTS = np.array(
    [
        [28, 29],  # support vector (score = +1.0)
        [32, 34],
        [36, 26],
        [38, 33],
        [41, 29],
        [44, 38],
        [45, 25],
        [34, 40],
        [40, 42],
        [47, 34],
    ],
    dtype=float,
)


def _line_y(xs, w, b, offset=0.0):
    """y along w[0]*x + w[1]*y + b = offset."""
    return (offset - b - w[0] * xs) / w[1]


def _fit_linear_svm_hinge(X, y, C, lr=0.004, steps=35000):
    """Fit a soft-margin linear SVM on standardized features via subgradient descent."""
    mu = X.mean(axis=0)
    sd = X.std(axis=0)
    Xs = (X - mu) / sd

    w = np.zeros(2)
    b = 0.0
    for step in range(1, steps + 1):
        eta = lr / (1.0 + 0.0002 * step)
        margins = y * (Xs @ w + b)
        active = margins < 1.0
        grad_w = w - C * (Xs[active].T @ y[active])
        grad_b = -C * y[active].sum()
        w -= eta * grad_w
        b -= eta * grad_b

    w_orig = w / sd
    b_orig = b - np.dot(w_orig, mu)
    return w_orig, b_orig


def _fit_rbf_svm(X, y, gamma, C=10.0, steps=5000):
    """Solve the RBF SVM dual via projected gradient ascent on alpha in [0, C]."""
    n = len(y)
    sq_dists = np.sum((X[:, None, :] - X[None, :, :]) ** 2, axis=2)
    K = np.exp(-gamma * sq_dists)
    Q = (y[:, None] * y[None, :]) * K

    alpha = np.zeros(n)
    L = float(np.linalg.eigvalsh(Q).max()) + 1e-6
    step_size = 1.0 / L

    for _ in range(steps):
        grad = 1.0 - Q @ alpha
        alpha = np.clip(alpha + step_size * grad, 0.0, C)
        for _ in range(4):
            diff = np.dot(y, alpha) / n
            alpha = np.clip(alpha - diff * y, 0.0, C)

    free = (alpha > 1e-3) & (alpha < C - 1e-3)
    if not np.any(free):
        free = alpha > 1e-3
    scores_no_b = K @ (alpha * y)
    b = float(np.mean(y[free] - scores_no_b[free]))
    return alpha, b


def _rbf_decision(grid_pts, X_train, y_train, alpha, b, gamma):
    sq_dists = np.sum((grid_pts[:, None, :] - X_train[None, :, :]) ** 2, axis=2)
    K = np.exp(-gamma * sq_dists)
    return K @ (alpha * y_train) + b


def margin_and_support_vectors():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 5.2), sharex=True, sharey=True)
    xs = np.linspace(0, 52, 200)

    for ax in (ax1, ax2):
        ax.set_xlim(0, 52)
        ax.set_ylim(0, 48)
        ax.set_aspect("equal", adjustable="box")
        ax.grid(True, alpha=0.55)
        ax.scatter(
            BENIGN_PTS[:, 0],
            BENIGN_PTS[:, 1],
            color=BLUE,
            marker="o",
            s=56,
            edgecolor="white",
            linewidth=0.8,
            zorder=4,
            label="benign domain",
        )
        ax.scatter(
            TUNNEL_PTS[:, 0],
            TUNNEL_PTS[:, 1],
            color=ORANGE,
            marker="^",
            s=66,
            edgecolor="white",
            linewidth=0.8,
            zorder=4,
            label="DNS tunneling",
        )
        ax.set_xlabel("average subdomain length (characters)")

    ax1.set_ylabel("unique subdomains per minute")

    # Left panel: two poor separating lines plus the widest-margin line.
    # Line A (dashed): steep, passes just right of (20, 10)
    y_a = 10.5 - 3.6 * (xs - 21.3)
    # Line B (dotted): shallow, grazes just below (36, 26) and (45, 25)
    y_b = 24.3 - 0.12 * (xs - 36.0)
    y_best = _line_y(xs, W, B, 0.0)

    ax1.plot(xs, y_a, color="#64748b", lw=1.7, ls="--", zorder=2)
    ax1.plot(xs, y_b, color="#64748b", lw=1.7, ls=":", zorder=2)
    ax1.plot(xs, y_best, color=INK, lw=2.4, zorder=3)

    ax1.annotate(
        "grazes benign side",
        xy=(22.5, 10.5 - 3.6 * (22.5 - 21.3)),
        xytext=(28.5, 4.0),
        fontsize=9,
        color=MUTED,
        arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.9),
    )
    ax1.annotate(
        "grazes tunneling side",
        xy=(35.0, 24.3 - 0.12 * (35.0 - 36.0)),
        xytext=(2.5, 20.5),
        fontsize=9,
        color=MUTED,
        arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.9),
    )
    ax1.annotate(
        "widest margin",
        xy=(8.0, _line_y(8.0, W, B, 0.0)),
        xytext=(15.5, 42.0),
        fontsize=9.5,
        color=INK,
        weight="bold",
        arrowprops=dict(arrowstyle="-", color=INK, lw=1.0),
    )
    ax1.set_title("Many lines separate the training data")

    # Right panel: exact SVM boundary, margin street, and circled support vectors
    y_mid = _line_y(xs, W, B, 0.0)
    y_neg = _line_y(xs, W, B, -1.0)
    y_pos = _line_y(xs, W, B, +1.0)

    ax2.fill_between(xs, 0, y_mid, color="#dbeafe", alpha=0.45, zorder=0)
    ax2.fill_between(xs, y_mid, 48, color="#ffedd5", alpha=0.45, zorder=0)
    ax2.fill_between(xs, y_neg, y_pos, color="#e2e8f0", alpha=0.55, zorder=1)

    ax2.plot(xs, y_mid, color=INK, lw=2.4, zorder=3)
    ax2.plot(xs, y_neg, color=BLUE, lw=1.4, ls="--", zorder=2)
    ax2.plot(xs, y_pos, color=ORANGE, lw=1.4, ls="--", zorder=2)

    svs = np.array([[12, 16], [20, 10], [28, 29]], dtype=float)
    ax2.scatter(
        svs[:, 0],
        svs[:, 1],
        s=210,
        facecolors="none",
        edgecolors=INK,
        linewidths=1.8,
        zorder=5,
        label="support vector",
    )

    ax2.annotate(
        "",
        xy=(27.5, 28.4),
        xytext=(16.5, 13.7),
        arrowprops=dict(arrowstyle="<->", color=INK, lw=1.6),
        zorder=5,
    )
    ax2.text(
        22.7,
        19.0,
        "margin = 20.0",
        fontsize=9.2,
        color=INK,
        weight="bold",
        rotation=53,
        ha="center",
        va="center",
        bbox=dict(boxstyle="round,pad=0.18", facecolor="#f8fafc", edgecolor="none", alpha=0.88),
        zorder=6,
    )

    ax2.text(2.5, 25.0, "score = -1", fontsize=8.8, color=BLUE, weight="bold")
    ax2.text(2.5, 38.0, "score = 0", fontsize=8.8, color=INK, weight="bold")
    ax2.text(14.0, 42.8, "score = +1", fontsize=8.8, color=ORANGE, weight="bold")

    ax2.annotate(
        "support vectors\n(only these 3 set the line)",
        xy=(20.6, 9.7),
        xytext=(27.0, 3.2),
        fontsize=8.8,
        color=INK,
        bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor="none", alpha=0.85),
        arrowprops=dict(arrowstyle="-", color=INK, lw=0.9),
        zorder=6,
    )

    ax2.set_title("SVM picks the widest margin")

    handles, labels = ax2.get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="lower center",
        ncol=3,
        frameon=True,
        facecolor="white",
        fontsize=9,
        bbox_to_anchor=(0.5, 0.01),
    )
    fig.tight_layout(rect=[0, 0.08, 1, 0.96])
    fig.savefig(OUT / "margin-and-support-vectors.svg", format="svg", metadata={"Date": None})
    plt.close(fig)


def soft_margin_c():
    # Clean dataset plus one noisy benign domain (cloud monitoring with random subdomains)
    # at (29, 23): inside the tunneling region, yet still separable if C is huge.
    benign_noisy = np.vstack([BENIGN_PTS, [[29, 23]]])
    tunnel_noisy = TUNNEL_PTS.copy()

    X = np.vstack([benign_noisy, tunnel_noisy])
    y = np.array([-1] * len(benign_noisy) + [1] * len(tunnel_noisy), dtype=float)

    configs = [
        (0.08, "Small C (0.08): wide margin, ignores outlier"),
        (250.0, "Large C (250): narrow margin, tilts for outlier"),
    ]

    fig, axes = plt.subplots(1, 2, figsize=(11.2, 5.2), sharex=True, sharey=True)
    xs = np.linspace(0, 52, 200)

    for idx, (ax, (C_val, title)) in enumerate(zip(axes, configs)):
        w, b = _fit_linear_svm_hinge(X, y, C=C_val, lr=0.003, steps=45000)
        y_mid = _line_y(xs, w, b, 0.0)
        y_neg = _line_y(xs, w, b, -1.0)
        y_pos = _line_y(xs, w, b, +1.0)

        ax.set_xlim(0, 52)
        ax.set_ylim(0, 48)
        ax.set_aspect("equal", adjustable="box")
        ax.grid(True, alpha=0.55)

        ax.fill_between(xs, 0, np.clip(y_mid, 0, 48), color="#dbeafe", alpha=0.45, zorder=0)
        ax.fill_between(xs, np.clip(y_mid, 0, 48), 48, color="#ffedd5", alpha=0.45, zorder=0)
        ax.fill_between(xs, np.clip(y_neg, 0, 48), np.clip(y_pos, 0, 48), color="#e2e8f0", alpha=0.55, zorder=1)

        ax.plot(xs, y_mid, color=INK, lw=2.3, zorder=3)
        ax.plot(xs, y_neg, color=BLUE, lw=1.3, ls="--", zorder=2)
        ax.plot(xs, y_pos, color=ORANGE, lw=1.3, ls="--", zorder=2)

        ax.scatter(
            benign_noisy[:-1, 0],
            benign_noisy[:-1, 1],
            color=BLUE,
            marker="o",
            s=54,
            edgecolor="white",
            linewidth=0.8,
            zorder=4,
            label="benign domain",
        )
        ax.scatter(
            tunnel_noisy[:, 0],
            tunnel_noisy[:, 1],
            color=ORANGE,
            marker="^",
            s=64,
            edgecolor="white",
            linewidth=0.8,
            zorder=4,
            label="DNS tunneling",
        )
        ax.scatter(
            [29],
            [23],
            color=BLUE,
            marker="o",
            s=80,
            edgecolor=INK,
            linewidth=1.8,
            zorder=5,
            label="noisy benign outlier",
        )

        margin_width = 2.0 / np.linalg.norm(w)
        outlier_score = float(w @ np.array([29.0, 23.0]) + b)
        print(f"soft_margin C={C_val}: margin={margin_width:.2f}, outlier_score={outlier_score:+.2f}")

        if idx == 0:
            ax.annotate(
                "noisy benign domain\n(allowed past boundary)",
                xy=(29.0, 22.3),
                xytext=(24.0, 4.2),
                fontsize=8.8,
                color=INK,
                bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor="none", alpha=0.85),
                arrowprops=dict(arrowstyle="-", color=INK, lw=0.9),
                zorder=6,
            )
        else:
            ax.annotate(
                "boundary tilts to put\nthis one point on benign side",
                xy=(29.0, 22.3),
                xytext=(23.0, 4.2),
                fontsize=8.8,
                color=INK,
                bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor="none", alpha=0.85),
                arrowprops=dict(arrowstyle="-", color=INK, lw=0.9),
                zorder=6,
            )

        ax.text(
            3.0,
            43.0,
            f"margin width: {margin_width:.1f}",
            fontsize=9.2,
            color=INK,
            weight="bold",
            bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor=MUTED, lw=0.8),
        )
        ax.set_xlabel("average subdomain length (characters)")
        ax.set_title(title)

    axes[0].set_ylabel("unique subdomains per minute")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="lower center",
        ncol=3,
        frameon=True,
        facecolor="white",
        fontsize=9,
        bbox_to_anchor=(0.5, 0.01),
    )
    fig.tight_layout(rect=[0, 0.08, 1, 0.96])
    fig.savefig(OUT / "soft-margin-c.svg", format="svg", metadata={"Date": None})
    plt.close(fig)


def kernels_and_gamma():
    # API client behavior: normal clients sit in a central cluster; attacks wrap around them.
    rng = np.random.default_rng(7)

    normal = np.array(
        [
            [3.8, 5.1],
            [4.2, 6.2],
            [4.8, 5.5],
            [5.5, 6.3],
            [6.2, 5.4],
            [6.1, 4.3],
            [5.3, 3.7],
            [4.4, 4.1],
            [4.9, 4.7],
            [5.6, 5.0],
            [3.6, 4.1],
            [6.4, 6.1],
        ],
        dtype=float,
    )

    angles_a = np.linspace(0.15, 2 * np.pi + 0.15, 20, endpoint=False)
    radii_a = rng.uniform(2.9, 3.9, size=20)
    attacks = np.column_stack([5.0 + radii_a * np.cos(angles_a), 5.0 + radii_a * np.sin(angles_a)])

    X = np.vstack([normal, attacks])
    y = np.array([-1] * len(normal) + [1] * len(attacks), dtype=float)

    gx = np.linspace(0.2, 9.8, 160)
    gy = np.linspace(0.2, 10.3, 160)
    XX, YY = np.meshgrid(gx, gy)
    grid_pts = np.column_stack([XX.ravel(), YY.ravel()])

    fig, axes = plt.subplots(1, 2, figsize=(11.2, 5.2), sharex=True, sharey=True)
    panels = [
        (0.18, "RBF kernel, moderate gamma (0.18)"),
        (8.0, "RBF kernel, large gamma (8.0): overfits"),
    ]

    for idx, (ax, (gamma, title)) in enumerate(zip(axes, panels)):
        alpha, b = _fit_rbf_svm(X, y, gamma=gamma, C=10.0, steps=5000)
        Z = _rbf_decision(grid_pts, X, y, alpha, b, gamma).reshape(XX.shape)

        ax.set_xlim(0.2, 9.8)
        ax.set_ylim(0.2, 10.3)
        ax.set_aspect("equal", adjustable="box")
        ax.grid(False)

        ax.contourf(XX, YY, Z, levels=[-100, 0, 100], colors=["#dbeafe", "#ffedd5"], alpha=0.55, zorder=0)
        ax.contour(XX, YY, Z, levels=[0], colors=[INK], linewidths=2.2, zorder=3)
        if idx == 0:
            ax.contour(XX, YY, Z, levels=[-1, 1], colors=[BLUE, ORANGE], linewidths=1.1, linestyles="--", zorder=2)

        ax.scatter(
            normal[:, 0],
            normal[:, 1],
            color=BLUE,
            marker="o",
            s=52,
            edgecolor="white",
            linewidth=0.8,
            zorder=4,
            label="normal API client",
        )
        ax.scatter(
            attacks[:, 0],
            attacks[:, 1],
            color=ORANGE,
            marker="^",
            s=62,
            edgecolor="white",
            linewidth=0.8,
            zorder=4,
            label="attack client",
        )

        ax.set_xlabel("request rate (scaled)")
        ax.set_title(title)

    axes[0].set_ylabel("average payload size (scaled)")
    axes[0].annotate(
        "smooth closed boundary\naround normal traffic",
        xy=(5.9, 6.95),
        xytext=(0.5, 9.2),
        fontsize=8.8,
        color=INK,
        bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor="none", alpha=0.85),
        arrowprops=dict(arrowstyle="-", color=INK, lw=0.9),
        zorder=6,
    )
    axes[1].annotate(
        "tight islands around\nindividual training points",
        xy=(6.35, 6.25),
        xytext=(0.5, 9.2),
        fontsize=8.8,
        color=INK,
        bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor="none", alpha=0.85),
        arrowprops=dict(arrowstyle="-", color=INK, lw=0.9),
        zorder=6,
    )

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="lower center",
        ncol=2,
        frameon=True,
        facecolor="white",
        fontsize=9,
        bbox_to_anchor=(0.5, 0.01),
    )
    fig.tight_layout(rect=[0, 0.08, 1, 0.96])
    fig.savefig(OUT / "kernels-and-gamma.svg", format="svg", metadata={"Date": None})
    plt.close(fig)


if __name__ == "__main__":
    margin_and_support_vectors()
    soft_margin_c()
    kernels_and_gamma()
    print("wrote", sorted(p.name for p in OUT.iterdir()))
    examples = [
        ("Normal corporate site", 8, 5),
        ("Busy CDN (support vector)", 12, 16),
        ("Low-rate DNS tunnel (support vector)", 28, 29),
        ("Heavy exfiltration tunnel", 44, 38),
    ]
    w_norm = float(np.linalg.norm(W))
    print(f"||w|| = {w_norm:.4f}, margin = {2.0 / w_norm:.2f}")
    for name, x1, x2 in examples:
        score = W[0] * x1 + W[1] * x2 + B
        dist = abs(score) / w_norm
        print(f"  {name:38s} len={x1:2d} uniq={x2:2d} score={score:+.2f} dist={dist:.1f}")
