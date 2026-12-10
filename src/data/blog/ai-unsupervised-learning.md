---
title: "Unsupervised Learning"
slug: ai-unsupervised-learning
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-10T00:00:00+03:00
description: "How unsupervised learning finds structure in unlabeled data: K-Means clustering, Principal Component Analysis (PCA), and anomaly detection for security logs."
---

## Introduction

[Supervised Learning](/collections/ai-security/ai-supervised-learning) trains on labeled examples where every row has a known answer (benign or malicious). **Unsupervised learning** works on unlabeled data. Instead of predicting a label, the algorithm looks for structure on its own: grouping similar items together, compressing many features into fewer ones, or flagging unusual points that do not fit normal behavior.

In security work, labeled attack data is often scarce or missing for brand-new threats. Unsupervised models let you cluster unknown malware samples, shrink wide log tables before training another model, or spot abnormal host activity without having seen that exact attack before.

![Diagram of unlabeled security logs branching into three unsupervised learning tracks. Top blue track: K-Means Clustering groups rows around k centers to output cluster IDs for malware families or host profiles. Middle purple track: PCA combines correlated features into fewer principal components to output a compact table. Bottom orange track: Anomaly Detection models normal behavior with Isolation Forest, One-Class SVM, or LOF to output normal (1) or anomaly (-1) flags.](/images/ai-unsupervised-learning/unsupervised-overview.svg)

## K-Means Clustering

**K-Means** splits a dataset into `k` groups (clusters) based on how close points are to each other. You choose the number of clusters `k` in advance.

How K-Means groups data:

1. Pick `k` starting center points (called **centroids**).
2. Assign every data point to its nearest centroid.
3. Move each centroid to the average position of all points assigned to it.
4. Repeat steps 2 and 3 until the centroids stop moving.

Because K-Means relies on straight-line distance, scale numeric features with `StandardScaler` first so a large column like `bytes_sent` does not dominate smaller columns like `failed_logins`.

For example, suppose you feed four unlabeled hosts from network flow logs into K-Means with `k = 2`:

| Host | Outbound MB / hr | Unique dest IPs / hr | Assigned cluster | What the cluster represents |
|---|---|---|---|---|
| `ws-01` | `12` | `6` | `0` | Normal office workstation |
| `ws-02` | `18` | `9` | `0` | Normal office workstation |
| `srv-backup` | `420` | `85` | `1` | High-volume server or scanner |
| `host-unknown` | `390` | `110` | `1` | High-volume server or scanner |

K-Means never sees labels like "workstation" or "scanner". It only notices that `ws-01` and `ws-02` sit close together while `srv-backup` and `host-unknown` sit in a separate high-activity group. An analyst can then inspect cluster `1` to see why `host-unknown` behaves like a server.

### Choosing `k` with the elbow method and silhouette score

If `k` is too small, distinct behaviors get lumped together. If `k` is too large, one normal group gets split into meaningless pieces. Two common checks help you pick `k`:

- **Elbow method**: run K-Means for several values (such as `k = 1` through `10`) and plot **inertia** (how tightly points sit around their cluster centers). Inertia always drops as `k` grows, and the elbow is where adding more clusters stops giving a big drop.
- **Silhouette analysis**: scores each point from `-1` to `+1` based on how close it is to its own cluster versus the nearest neighboring cluster. Higher average scores mean cleaner, better-separated clusters.

### Security uses and limits

- **Malware triage**: grouping thousands of unknown binaries by API calls or byte statistics so analysts can inspect one representative per family.
- **Host profiling**: separating workstations, web servers, and database servers from raw network flow logs.
- **Limits**: K-Means assumes roughly round, similar-sized clusters and gets pulled off center by extreme outliers. Every point is forced into a cluster even if it belongs to none of them.

```python
from sklearn.cluster import KMeans
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

model = make_pipeline(
    StandardScaler(),
    KMeans(n_clusters=3, random_state=42),
)
# fit_predict learns the cluster centers and returns a cluster ID (0, 1, or 2) per row
cluster_ids = model.fit_predict(X)
```

## Principal Component Analysis (PCA)

Real security datasets often have dozens or hundreds of overlapping features: total bytes sent, bytes per second, packet count, and average packet size all rise together during a transfer. **Principal Component Analysis (PCA)** compresses many correlated features into a smaller set of new features called **principal components**.

PCA rotates the data to find the directions where the values spread out the most (the highest variance):

- **PC1 (first principal component)**: the direction that captures the largest share of variation in the data.
- **PC2 (second principal component)**: the next largest direction of variation, at a right angle to PC1 so it carries no duplicate information.
- Remaining components capture progressively smaller details and noise, so you can drop them and keep only the top components that preserve most of the information (for example, `95%` of the variance).

For example, look at four log columns from an outbound file transfer:

| Session | Total KB | Packets | KB / sec | Avg packet bytes | Compressed into `PC1` |
|---|---|---|---|---|---|
| Normal browsing | `40` | `50` | `2` | `800` | `-1.8` (low volume) |
| Small API call | `65` | `75` | `3` | `860` | `-1.5` (low volume) |
| Data exfiltration | `9,500` | `8,200` | `410` | `1,150` | `+3.3` (high volume) |

All four original columns move up and down together. PCA merges that shared movement into a single number (`PC1`), cutting four redundant columns down to one while keeping the separation between normal traffic and exfiltration.

### Why use PCA

- **Faster training and less noise**: shrinking 200 correlated log features down to 20 components speeds up classifiers and removes redundant columns.
- **Visualization**: projecting high-dimensional data down to 2 or 3 components lets you plot clusters or attack traffic on a 2D chart.
- **Tradeoff**: the new components are blends of the original columns, so you lose direct readability (you can no longer point to a single feature like `failed_logins` in the reduced table).

Always standardize features before PCA, because PCA chases variance and an unscaled column with huge numbers will dominate PC1.

```python
from sklearn.decomposition import PCA
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

reducer = make_pipeline(
    StandardScaler(),
    # Keep enough components to preserve 95% of the data's variance
    PCA(n_components=0.95),
)
X_reduced = reducer.fit_transform(X)
```

## Anomaly Detection

**Anomaly detection** learns what normal data looks like and flags points that stand far outside that pattern. In security, this is useful for catching zero-day exploits, insider data theft, or compromised accounts that do not match any known attack signature.

Four common approaches:

| Method | How it spots anomalies | Typical use |
|---|---|---|
| **Statistical / threshold** | Flags values far from the average (for example, a user downloading 50 times their usual daily volume) | Simple single-feature alerts |
| **One-Class SVM** | Learns a tight boundary around normal data and flags anything that falls outside | High-dimensional data when you have clean normal-only training logs |
| **Local Outlier Factor (LOF)** | Compares a point's local neighborhood density against its neighbors; flags points sitting in sparser pockets | Datasets where normal clusters have different densities |
| **Isolation Forest** | Builds random decision trees and measures how few splits it takes to isolate a point; rare outliers get isolated in very few splits | Fast default for tabular security data |

For example, suppose an Isolation Forest learns normal employee activity from 30 days of VPN logs and then scores three new sessions:

| User session | Login hour | Downloaded MB | Internal hosts touched | Model output |
|---|---|---|---|---|
| Alice (Tuesday) | `10:00` | `25` | `2` | `1` (normal) |
| Bob (Wednesday) | `14:00` | `42` | `3` | `1` (normal) |
| Alice (Sunday) | `03:15` | `2,400` | `19` | `-1` (anomaly) |

Alice's Sunday session sits far outside every normal range, so a random tree isolates it in just one or two splits and flags it as `-1`.

```python
from sklearn.ensemble import IsolationForest

# contamination is the rough expected share of anomalies in the data (here 1%)
detector = IsolationForest(contamination=0.01, random_state=42)
detector.fit(X_normal)

# predict returns 1 for normal and -1 for anomaly
flags = detector.predict(X_new)
```

### Security reality check

- **High false positives**: unusual does not always mean malicious. A legitimate backup job, software update, or developer running a one-off script looks anomalous to the model.
- **Poisoning the baseline**: if an attacker is already inside the network while you collect "normal" training logs, the detector learns malicious behavior as normal.
- **Low-and-slow evasion**: attackers can stay inside normal thresholds by throttling scans or exfiltrating small chunks over days instead of spiking in one burst.

## Comparing the Three Techniques

| Technique | Goal | Output | Common security use |
|---|---|---|---|
| **K-Means** | Group similar items | Cluster ID (`0`, `1`, ..., `k-1`) | Grouping malware families or host types |
| **PCA** | Compress features | Smaller table of principal components | Reducing noisy log features or plotting data in 2D |
| **Anomaly Detection** | Spot outliers | Normal (`1`) or anomaly (`-1`) | Flagging unusual logins, traffic spikes, or unknown attacks |
