---
title: "Support Vector Machines"
slug: ai-svms
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-08T00:00:00+03:00
description: "How Support Vector Machines separate classes with the widest possible margin: support vectors, hinge loss and the C setting, curved boundaries with the RBF kernel and gamma, scaling and tuning in scikit-learn, and how attackers target the boundary."
---

## Introduction

A Support Vector Machine (SVM) is a classification model that draws a [decision boundary](/collections/ai-security/ai-logistic-regression#the-decision-boundary) with the widest empty gap between the two classes. That gap is called the **margin**, and the few training examples sitting right on its edges are called **support vectors**.

[Logistic Regression](/collections/ai-security/ai-logistic-regression) fits a straight boundary by matching probabilities across every training point. An SVM ignores points sitting safely inside their own class and places the boundary using only the points closest to the split. With a kernel (covered below), the same idea produces curved and closed boundaries when no straight cut separates the classes.

The running example is a detector for DNS tunneling. Attackers sometimes hide command-and-control traffic or stolen data inside DNS lookups by encoding bytes into subdomains like `a9f3c104e8b2.data.evil.example`. For each queried domain over a 5-minute window, the detector tracks two features:

- **Average subdomain length** in characters: normal domains use short labels such as `mail` or `cdn` (4 to 20 characters), while tunneling fills subdomains with encoded data (28 to 50 characters).
- **Unique subdomains per minute**: normal hosts repeat a handful of subdomains, while tunneling sends a fresh encoded label on almost every query.

## The Widest-Margin Boundary

When two classes can be separated by a straight line, many different lines get 100% accuracy on the training data. A line that passes right next to a benign domain leaves almost no buffer: a slight burst of normal queries pushes a benign host onto the tunneling side. An SVM picks the line that stays as far as possible from the nearest examples of both classes.

![Two scatter plots of domains plotted by average subdomain length and unique subdomains per minute. Left panel, Many lines separate the training data: benign domains cluster in the lower left and DNS tunneling domains in the upper right, separated by three lines, two dashed lines grazing either side and one solid widest-margin line in the middle. Right panel, SVM picks the widest margin: the solid decision boundary at score 0 sits between two dashed margin rails at score -1 and score +1, forming a shaded street of width 20.0. Three points sitting on the rails are circled as support vectors: two benign domains at (12, 16) and (20, 10), and one tunneling domain at (28, 29).](/images/ai-svms/margin-and-support-vectors.svg)

### Margin rails and support vectors

Like logistic regression, a linear SVM computes a weighted sum plus a bias, called the score:

```text
score = w1 × subdomain length + w2 × unique subdomains + b
```

- **score = 0**: the decision boundary. Positive scores predict DNS tunneling; negative scores predict benign.
- **score = +1**: the tunneling margin rail. Every tunneling training example should sit at `+1` or higher.
- **score = -1**: the benign margin rail. Every benign training example should sit at `-1` or lower.

Suppose training on the 20 domains in the figure above produces `w1 = 0.06`, `w2 = 0.08`, and `b = -3.0`:

```text
score = 0.06 × subdomain length + 0.08 × unique subdomains - 3.0
```

Checking four domains from the dataset:

| Domain | Subdomain length | Unique / min | Score | Role |
|---|---|---|---|---|
| Normal corporate site | 8 | 5 | `0.48 + 0.40 - 3.0 = -2.12` | Safe benign point |
| Busy CDN | 12 | 16 | `0.72 + 1.28 - 3.0 = -1.00` | Benign support vector |
| Low-rate DNS tunnel | 28 | 29 | `1.68 + 2.32 - 3.0 = +1.00` | Tunneling support vector |
| Heavy exfiltration tunnel | 44 | 38 | `2.64 + 3.04 - 3.0 = +2.68` | Safe tunneling point |

Only the three domains that sit on the rails (`(12, 16)`, `(20, 10)`, and `(28, 29)`) fix the position and angle of the boundary. Deleting the normal corporate site at `(8, 5)` or moving the heavy exfiltration tunnel further to the upper right does not move the boundary at all. Those boundary-defining points are the **support vectors**.

With more than two features, the boundary keeps the same flat shape in higher dimensions: a plane for 3 features, and a hyperplane for 4 or more.

## Soft Margins and the C Setting

Real security logs rarely split cleanly. A benign cloud-monitoring service might embed random session IDs into DNS lookups, putting one benign domain at length `29` and `23` unique subdomains per minute, right next to the tunneling cluster.

A strict **hard-margin** SVM forbids any training point from crossing its margin rail. If one benign domain overlaps the tunneling side, a hard-margin SVM fails to find any solution; even if a thin straight line still barely fits between them, that line tilts sharply and shrinks the margin for every other host.

A **soft-margin** SVM allows examples to enter the margin or land on the wrong side, charging each violation a penalty called **hinge loss**:

```text
hinge loss = max(0, 1 - true_sign × score)
```

Here `true_sign` is `+1` for DNS tunneling and `-1` for benign.

| Domain | True label | Score | `true_sign × score` | Hinge loss |
|---|---|---|---|---|
| Heavy exfiltration tunnel | Tunneling (`+1`) | `+2.68` | `+2.68` | `0.00` (outside margin) |
| Quiet DNS tunnel | Tunneling (`+1`) | `+0.40` | `+0.40` | `0.60` (correct side, inside margin) |
| Noisy cloud monitor | Benign (`-1`) | `+0.56` | `-0.56` | `1.56` (wrong side of boundary) |

Points sitting safely outside their margin rail pay `0`. Points inside the margin pay a small penalty, and points on the wrong side of the boundary pay a penalty greater than `1` that grows linearly with how far across the line they went.

Training balances two competing goals: keeping the margin as wide as possible, and keeping `C × sum of hinge losses` small.

The setting `C` controls how expensive each margin violation is, in the same direction as `C` in [Logistic Regression](/collections/ai-security/ai-logistic-regression#training):

| `C` | Margin | Effect on outliers | Risk |
|---|---|---|---|
| Small (such as `0.08`) | Wide | Allows a few noisy points inside the margin or across the boundary | Underfitting if too small, missing real separation |
| Large (such as `250`) | Narrow | Forces the boundary to tilt and shrink to rescue individual outliers | Overfitting to training noise |

![Two scatter plots showing the same DNS dataset with one noisy benign outlier at (29, 23). Left panel, Small C (0.08): wide margin of width 35.9 keeps the clean diagonal split and allows the single noisy benign domain to sit past the boundary. Right panel, Large C (250): narrow margin of width 5.1 tilts sharply to put the single noisy benign point onto the benign side.](/images/ai-svms/soft-margin-c.svg)

With `C = 0.08`, the SVM accepts one misclassified noisy domain and keeps a wide `35.9`-unit buffer between normal hosts and tunneling. With `C = 250`, the boundary swings almost horizontal to put that single point on the benign side, collapsing the margin to `5.1` units and leaving the tunneling cluster sitting right against the line.

## Curved Boundaries and the Kernel Trick

Some patterns cannot be split by any straight line. [Logistic Regression](/collections/ai-security/ai-logistic-regression#hyperplanes) showed this with seconds between login attempts: scripts fire in under 1 second, humans retype passwords every 5 to 60 seconds, and low-and-slow attacks wait over 600 seconds. In two dimensions, the same thing happens with API client behavior: normal clients sit in a middle cluster (moderate request rate, moderate payload size), while attack traffic surrounds them (high-rate tiny credential probes, oversized exfiltration payloads, and slow scanners).

### Lifting data into a higher dimension

Take the 1D login-gap example: attacks sit below `2` seconds and above `80` seconds, while humans sit between `10` and `50` seconds. No single threshold cut separates the middle from both ends.

If you add one derived feature, `(gap - 30)²` (squared distance from a typical 30-second human pause), every point lifts onto a U-shaped curve:

| Login gap (seconds) | Label | `(gap - 30)²` |
|---|---|---|
| `1` | Script attack | `841` |
| `20` | Human | `100` |
| `40` | Human | `100` |
| `90` | Low-and-slow attack | `3600` |

Now every human sits below `400` and every attack sits above `784`. A flat horizontal line at `600` separates them cleanly. Drawn back on the original 1D line, that single flat cut becomes two boundaries wrapping the human range.

### How kernels avoid building huge feature vectors

Adding one squared column by hand works for a single feature. With 50 features, adding all degree-3 polynomial combinations produces tens of thousands of new columns, and some useful mappings have infinitely many derived features.

An SVM gets around this because its training and prediction math only ever needs the [dot product](/collections/ai-security/ai-math#dot-product) (a single number measuring similarity) between pairs of examples. A **kernel function** computes what the dot product *would* be in the expanded higher-dimensional space directly from the original features, without ever constructing those giant feature vectors. That shortcut is called the **kernel trick**.

![Two horizontal tracks comparing the explicit route against the kernel trick. Top track, Explicit route (slow or impossible): Original features (two examples, 50 features each) flow into Build expanded vectors (thousands of new columns, or infinitely many for RBF), then Dot product (multiply and sum all expanded columns), then Similarity score (one number used by the SVM). Bottom track, Kernel trick (direct): the same Original features flow directly into a single orange Kernel function box that computes the expanded dot product from the original 50 features and produces the exact same similarity score with zero extra columns.](/images/ai-svms/kernel-trick.svg)

The three kernels you will see most often in scikit-learn:

| Kernel | What it compares | Typical use |
|---|---|---|
| `linear` | Plain dot product of the original features | Text tables with tens of thousands of mostly-zero columns (such as [TF-IDF](/collections/ai-security/ai-preparing-text#tf-idf)), or large numeric tables |
| `poly` | Multiplies features together up to a chosen power (`degree`, such as `2` or `3`) | Feature interactions with a known low degree |
| `rbf` | Radial Basis Function: similarity based on straight-line distance | Default starting point when the boundary may be curved or closed |

### The RBF kernel and gamma

The **RBF (Radial Basis Function)** kernel scores how close two examples are using their squared straight-line distance:

```text
similarity = e^(-gamma × squared distance)
```

Here `e` is the same fixed number from the sigmoid (about `2.718`), and scikit-learn computes the formula for you. With `gamma = 0.5`:

| Straight-line distance between two examples | Squared distance | Similarity score |
|---|---|---|
| `0` (identical) | `0` | `1.00` |
| `1` | `1` | `0.61` |
| `2` | `4` | `0.14` |
| `4` | `16` | `0.0003` |

Close points score near `1`, and distant points drop smoothly toward `0`. During prediction, each support vector acts like a smooth hill (for positive examples) or valley (for negative examples) centered on that training point, and the SVM adds them up to get the final score. Where the total crosses `0` is the decision boundary, which can curve or close into loops around clusters.

The setting **`gamma`** controls how quickly that similarity drops off with distance, meaning how narrow each support vector's hill is:

- **Small `gamma`**: similarity stays high across long distances, so the boundary is broad and smooth (if too small, it flattens out and underfits).
- **Large `gamma`**: similarity drops to nearly `0` just outside each training point, so the boundary pinches into tight islands around individual training examples and overfits.

![Two plots of API clients by scaled request rate and scaled average payload size, with normal clients in a central cluster surrounded by attack clients. Left panel, RBF kernel with moderate gamma 0.18: a smooth closed decision boundary wraps cleanly around the normal cluster with dashed margin rings around it. Right panel, RBF kernel with large gamma 8.0: the boundary breaks into tight, pinched islands hugging individual normal training points.](/images/ai-svms/kernels-and-gamma.svg)

In scikit-learn, `gamma="scale"` (the default) sets `gamma` automatically based on the number of features and their variance, which gives a sensible starting point before tuning.

## Training an SVM in scikit-learn

### Scale features first

Because SVMs maximize perpendicular distance to the hyperplane, and the RBF kernel measures straight-line distances between points, feature units directly change the model. If `bytes_sent` runs from `100` to `50,000` while `unique_subdomains` runs from `1` to `30`, `bytes_sent` dominates every distance calculation and the second feature has almost no effect.

Put `StandardScaler` and `SVC` inside a `Pipeline` so the scaler fits only on the training fold and applies the same mean and standard deviation to validation and test data (avoiding the data leakage covered in [Datasets and Preprocessing](/collections/ai-security/ai-datasets)):

```python
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

model = make_pipeline(
    StandardScaler(),
    SVC(kernel="rbf", C=1.0, gamma="scale"),
)
model.fit(X_train, y_train)
predictions = model.predict(X_test)
```

### Tuning C and gamma

`C` and `gamma` interact, so tune them together using values spaced by a factor of 10 with `GridSearchCV` from [Jupyter, scikit-learn and PyTorch](/collections/ai-security/ai-tools#grid-search):

```python
from sklearn.model_selection import GridSearchCV

param_grid = {
    "svc__C": [0.1, 1, 10, 100],
    "svc__gamma": [0.01, 0.1, 1, "scale"],
}

search = GridSearchCV(model, param_grid, cv=5, scoring="f1")
search.fit(X_train, y_train)
best_model = search.best_estimator_
```

### Scores, probabilities, and large datasets

An SVM outputs signed distance scores via `decision_function(X_test)`. If your workflow needs probability thresholds (like alerting at `0.2` and blocking at `0.9` in [Logistic Regression](/collections/ai-security/ai-logistic-regression#choosing-the-threshold)), pass `probability=True` to `SVC`. scikit-learn then fits a small logistic regression step on top of the SVM scores to turn them into probabilities (called Platt scaling), using 5-fold cross-validation internally. That enables `predict_proba` at the cost of slower training.

For linear boundaries on large datasets or wide [TF-IDF](/collections/ai-security/ai-preparing-text#tf-idf) text tables (tens of thousands of rows or features), use `LinearSVC` instead of `SVC(kernel="linear")`. `SVC` compares every training row against every other training row and slows down sharply as row count grows, while `LinearSVC` optimizes the linear weights directly and stays fast:

```python
from sklearn.svm import LinearSVC

fast_linear = make_pipeline(
    StandardScaler(with_mean=False),  # needed for mostly-zero tables like TF-IDF text
    LinearSVC(C=1.0, class_weight="balanced"),
)
```

## SVMs and Attackers

Like logistic regression, a linear SVM splits space with a fixed hyperplane. An attacker who learns which features the detector measures can lower one feature or raise another until `score` crosses `0` and the alert disappears. In the DNS tunneling example (`score = 0.06 × subdomain length + 0.08 × unique subdomains - 3.0`), throttling a tunnel from length `28` and `29` unique subdomains per minute (`score = +1.00`) down to length `22` and `18` unique subdomains per minute drops the score to `-0.24`, crossing into the benign region. A wider margin resists accidental flips from normal jitter, though it does not stop an attacker who deliberately adjusts their traffic past the boundary.

Support vectors also create a concentrated poisoning target. Because points far from the boundary have zero effect on the hyperplane, injecting mislabeled rows deep inside a cluster barely moves the model, while placing a small number of poisoned rows right near the margin can tilt the entire boundary (as described in [Label Flipping](/collections/ai-security/ai-label-flipping)). When `C` is large, training shifts the boundary sharply to put every training point on the right side, which gives each poisoned boundary sample even more influence over the final split.

## What SVMs Need from the Data

| Property | What it means in practice |
|---|---|
| Feature scaling required | Always standardize numeric features with `StandardScaler` inside a pipeline; unscaled large-range columns overwhelm smaller ones |
| Strong in high dimensions | Linear SVMs (`LinearSVC`) handle datasets with tens of thousands of features, such as TF-IDF text vectors, even when row counts are moderate |
| Sensitive to `C` and `gamma` | Default settings are a starting point; tune both on a validation set or via cross-validation |
| No native probabilities | Outputs signed margin scores (`decision_function`); set `probability=True` in `SVC` or wrap `LinearSVC` in `CalibratedClassifierCV` (which adds the same probability conversion step) |
| Kernel training slows down on large datasets | Kernel `SVC` compares pairs of training examples, so doubling the rows can take 4 to 8 times longer; past ~50,000 rows, switch to `LinearSVC` or [random forests](/collections/ai-security/ai-random-forests) |
| Class imbalance | Set `class_weight="balanced"` so missing a rare attack carries a higher hinge-loss penalty than missing a common benign row |
| Multi-class classification | SVMs are natively two-class; scikit-learn handles more classes automatically using one-vs-one in `SVC` (one classifier per pair of classes, and each pair votes) and [one-vs-rest](/collections/ai-security/ai-logistic-regression#more-than-two-classes) in `LinearSVC` |
