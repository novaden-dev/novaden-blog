---
title: "Private Aggregation of Teacher Ensembles (PATE)"
slug: ai-pate
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-11T00:00:00+03:00
description: "How PATE isolates private training data inside disjoint teacher models, adds noise to teacher vote counts, filters uncertain queries with Confident-GNMax, trains a public student model, and compares with DP-SGD."
---

## Introduction

[Differential Privacy and DP-SGD](/collections/ai-security/ai-dp-sgd) protects training data by clipping each example's gradient and adding noise on every training step. That works well for neural networks where you control the training loop, yet it breaks down when you want to use non-gradient models (like decision trees or random forests), black-box training pipelines, or architectures that do not support fast per-sample gradients.

**Private Aggregation of Teacher Ensembles (PATE)** (Papernot et al., 2017, 2018) takes a different approach. Instead of modifying the training loop, PATE splits the private dataset into separate non-overlapping chunks, trains a separate **teacher** model on each chunk using normal training, and keeps every teacher locked away. To build a model you can actually deploy, you ask the teachers to vote on **unlabeled public data**, add calibrated random noise to their vote counts, and train a fresh **student** model on those noisy labels. Only the student model is ever released.

![Two-row pipeline diagram showing how PATE isolates private data behind noisy teacher votes. Top row in blue, Private side: disjoint shards and teacher ensemble (never deployed), flows left to right through 1. Split Private Data (divide sensitive records into N disjoint shards so each person appears in exactly one shard), 2. Train N Teachers (train one separate model per shard with normal training; any model family works), and 3. Vote on Public Inputs (send an unlabeled public input to all N teachers and count the votes for each class). A dashed horizontal line separates the private side from the public side, labeled Privacy boundary: raw records and teacher weights stay above this line, with a downward arrow from box 3 to box 4. Bottom row in orange, Public side: noisy aggregation and student deployment, flows right to left through 4. Noisy Aggregation (add Gaussian noise to class vote counts, skip split votes, and output the noisy winner), 5. Train Student Model (train a fresh student model on the public inputs paired with those noisy labels), and 6. Deploy Only Student (release the student and retire the teachers; post-processing keeps the epsilon-delta bound). A dashed footer notes that changing one person alters only 1 shard, so any class vote count shifts by at most 1.](/images/ai-pate/pate-pipeline.svg)

## Data Partitioning and Teacher Training

PATE starts by splitting the private dataset into `N` **disjoint shards** (non-overlapping pieces). Every person's record goes into exactly one shard, and no two teachers share a single training row.

Strict isolation between shards is what makes the privacy math work. If Alice's medical chart is added to or removed from the dataset, **only one teacher** out of `N` changes its training data. Every other teacher trains on the exact same records as before and produces the exact same predictions.

- **One person, one shard**: if the same user or patient has multiple rows in the dataset (for example, five clinic visits), keep all of that person's rows inside the same shard if you want user-level privacy. Splitting one person across five shards lets that person influence five teachers instead of one.
- **Stratified splitting**: preserve the class balance inside every shard so each teacher sees roughly the same mix of classes.
- **Any model family works**: because teachers are trained with normal, non-private training and never released, you can train neural networks, gradient-boosted trees, random forests, or SVMs as teachers. You can even mix different architectures across the ensemble.
- **Choosing the number of teachers (`N`)**: more teachers give larger vote counts, which makes the vote tally easier to protect with noise without drowning out the winning class. At the same time, splitting a fixed dataset into too many shards leaves each teacher with too few rows to learn well. On `50,000` records, `50` teachers get `1,000` rows each (often strong enough for tabular data or simple vision tasks), whereas `500` teachers get only `100` rows each and may underfit.

The helper below partitions a dataset into `num_teachers` balanced, disjoint shards using scikit-learn's `StratifiedKFold` (which splits rows into non-overlapping folds with matching class proportions):

```python
import numpy as np
from sklearn.model_selection import StratifiedKFold


def split_into_teacher_shards(features, labels, num_teachers, seed=42):
    """Split private data into disjoint, class-balanced shards for PATE teachers."""
    splitter = StratifiedKFold(n_splits=num_teachers, shuffle=True, random_state=seed)
    shards = []
    for _, shard_indices in splitter.split(features, labels):
        shards.append((features[shard_indices], labels[shard_indices]))
    return shards
```

Once you have the shards, train one independent model on each shard with standard training code (no clipping, no noise, no special layers). Store the trained teachers in an isolated environment and never expose them directly to users.

## Noisy Aggregation and Privacy Guarantees

After the teachers are trained, you pass an unlabeled **public** example `x` (such as a public photo or an anonymized open dataset row) to all `N` teachers. Each teacher outputs a single hard class prediction (its vote), and the aggregator counts how many teachers voted for each class.

Suppose `50` teachers classify a public image across three classes (`cat`, `dog`, `bird`) and produce the vote count `[38, 10, 2]`. Why can you not just return `cat` directly? If a vote were close, like `[25, 25, 0]`, a single teacher trained on Alice's record could be the tie-breaker. Returning the raw majority vote would leak information about that one teacher's private shard.

To hide any single teacher's vote, PATE uses **Gaussian Noisy Max (GNMax)**:

1. Count each class's teacher votes (`vote_count[class]`).
2. Add independent random Gaussian noise (with mean `0` and standard deviation `sigma`) to every class's vote count.
3. Return **only** the class with the highest noisy count (never the raw counts or probabilities).

```text
noisy_count[class] = vote_count[class] + GaussianNoise(std = sigma)
published_label    = class with the largest noisy_count
```

### Why one record can move the vote by at most 1

In differential privacy, **sensitivity** is the maximum amount a single training record can change a calculation's output. Because Alice's record lives in only one teacher's shard, changing or removing Alice can flip **at most one teacher's vote**: one class count goes down by `1` and another goes up by `1`. Every other teacher is untouched.

That gives the vote counts a tight, fixed sensitivity of `1` per class regardless of how extreme Alice's features are. Unlike DP-SGD, PATE never needs gradient clipping to cap outliers.

Suppose `50` teachers vote on two different public inputs, and you add Gaussian noise with `sigma = 6.0` (so typical noise values fall between `-12` and `+12`):

| Public query | Raw votes (`cat`, `dog`, `bird`) | Sampled noise (`sigma = 6.0`) | Noisy votes | Returned label | Did noise flip the winner? |
|---|---|---|---|---|---|
| Clear image | `44, 4, 2` | `-5.1, +4.2, +1.8` | `38.9, 8.2, 3.8` | `cat` | No (margin of `40` easily absorbs the noise) |
| Ambiguous image | `26, 23, 1` | `-4.8, +5.3, -1.2` | `21.2, 28.3, -0.2` | `dog` | Yes (small margin of `3` is hidden by noise) |

When the teachers strongly agree, the noise rarely changes the winning label, so the student receives accurate labels. When the teachers are split, the noise randomly flips close calls so no attacker can tell which way a single teacher leaned.

```python
import numpy as np


def gnmax_aggregate(teacher_predictions, num_classes, noise_std, rng):
    """Aggregate teacher votes for one query using Gaussian Noisy Max (GNMax)."""
    vote_counts = np.bincount(teacher_predictions, minlength=num_classes).astype(float)
    noisy_counts = vote_counts + rng.normal(loc=0.0, scale=noise_std, size=num_classes)
    return int(np.argmax(noisy_counts)), vote_counts
```

Every time you query the teacher ensemble and release a noisy label, you spend part of your `(ε, δ)` privacy budget (the same `ε` privacy loss and `δ` failure probability covered in [Differential Privacy and DP-SGD](/collections/ai-security/ai-dp-sgd#differential-privacy-fundamentals)). Answering `500` public queries spends less privacy budget than answering `5,000` queries.

## Training and Deploying the Student Model

If you simply exposed the noisy teacher ensemble as a live API, every user request would query the teachers and spend more privacy budget. Eventually `ε` would grow so large that the privacy guarantee would become meaningless.

PATE avoids an unbounded privacy spend by introducing a **student model**:

1. Collect a pool of **unlabeled public data** that comes from the same domain as the task (for example, public street images or synthetic tabular records) and contains zero private user data.
2. Query the noisy teacher aggregator on a **fixed, small number** of those public examples (for instance, `1,000` to `4,000` queries) to obtain noisy labels.
3. Train a fresh student model using those public inputs paired with the noisy labels.
4. **Retire or delete the teachers** and deploy only the student model.

Once the student finishes training, **post-processing immunity** (a core property of differential privacy) applies: because the student only ever saw the `(ε, δ)`-private noisy labels and public inputs, the trained student carries the exact same `(ε, δ)` privacy guarantee. Users can query the deployed student millions of times, and an attacker can even inspect its weights or run a [Shadow Model Attack](/collections/ai-security/ai-shadow-model-attack), without spending a single extra drop of privacy budget.

> **Note:** Because every labeled query costs privacy budget, you want the student to learn as much as possible from a small number of labeled public rows. In practice, PATE pairs well with **semi-supervised learning** (such as pseudo-labeling or FixMatch) or fine-tuning a public pretrained model, which lets the student learn from thousands of extra **unlabeled** public rows for free (zero privacy cost) alongside the small set of teacher-labeled rows.

The snippet below labels a capped number of public inputs with `gnmax_aggregate` and prepares the student's training set:

```python
import numpy as np


def label_public_data_for_student(teachers, public_features, num_classes, noise_std, max_queries, seed=0):
    """Collect noisy consensus labels for up to max_queries public inputs."""
    rng = np.random.default_rng(seed)
    selected_features = public_features[:max_queries]

    # Shape: (num_teachers, max_queries)
    all_teacher_preds = np.array([teacher.predict(selected_features) for teacher in teachers])

    noisy_labels = []
    all_vote_counts = []
    for query_idx in range(len(selected_features)):
        preds_for_query = all_teacher_preds[:, query_idx]
        label, counts = gnmax_aggregate(preds_for_query, num_classes, noise_std, rng)
        noisy_labels.append(label)
        all_vote_counts.append(counts)

    return selected_features, np.array(noisy_labels), np.array(all_vote_counts)
```

After this step finishes, train any standard classifier (a PyTorch network, logistic regression, or tree model) on `(selected_features, noisy_labels)` and ship that model to production.

## Consensus Analysis and Confident Aggregation

In standard GNMax, every answered query is charged the same worst-case privacy cost, even when `49` out of `50` teachers agreed. Yet a `49-1` vote behaves very differently from a `26-24` split:

- On a **strong consensus** (`47-2-1`), flipping any single teacher changes the counts to `46-3-1`. The winning class stays `Class A` by a `43`-vote margin. Even with moderate noise, the probability that the output changes when one person is added or removed is tiny, so the **actual privacy cost** of answering this query is very small.
- On a **close split** (`26-23-1`), flipping one teacher narrows the gap to `25-24-1`. The output is far more sensitive to an individual shard, so answering this query leaks more privacy while also being more likely to hand the student a wrong label.

![Two side-by-side plots showing why teacher consensus controls privacy spend in PATE. Left panel, Teacher vote margins (50 teachers): a grouped bar chart across Class A, Class B, and Class C compares Strong consensus (47-2-1, low privacy cost) in blue against Close split (26-23-1, high privacy cost) in orange, with a callout noting that 1 flipped teacher cannot change the winner when votes are 47 vs 2. Right panel, Privacy spend vs. answered queries (illustrative): cumulative privacy budget epsilon plotted against answered student queries from 100 to 3000 shows Standard GNMax (orange) climbing steeply from about 1.0 to 4.8 while Confident-GNMax (blue, skipping split votes) rises much more slowly from about 0.5 to 2.1, with a callout noting that skipping uncertain queries cuts cumulative epsilon in half.](/images/ai-pate/consensus-and-privacy.svg)

**Confident-GNMax** (Papernot et al., 2018) turns this observation into a two-step filter that skips split votes instead of answering them:

1. **Consensus check (gate)**: take the highest class vote count (`max_votes`), add Gaussian noise with standard deviation `threshold_noise` (`σ₁`), and compare the noisy maximum against a threshold `T`.
   - If `max_votes + noise_1 < T`, **skip the query** (return no label to the student).
2. **Label release (selection)**: only if the query passes the gate, run standard GNMax on the full vote counts using a second noise level `selection_noise` (`σ₂`) and return the winning class.

Because the gate itself uses noisy counts, deciding whether to skip or answer is also differentially private. You still pay a small privacy cost for running the gate on skipped queries, yet it is far cheaper than releasing a noisy label on a close split, and the student only trains on high-confidence labels.

Suppose `50` teachers vote across three classes, with threshold `T = 35`, `threshold_noise = 8.0`, and `selection_noise = 5.0`:

| Public query | Raw votes | `max_votes` | Noisy gate (`max_votes + noise_1`) | Passes `>= 35`? | Action and privacy effect |
|---|---|---|---|---|---|
| Query 1 (clear) | `47, 2, 1` | `47` | `47 - 4.0 = 43.0` | Yes | Runs GNMax (`σ₂ = 5.0`), returns `Class A`; very low privacy cost |
| Query 2 (borderline) | `37, 11, 2` | `37` | `37 - 5.5 = 31.5` | No | Skipped; avoids releasing a shaky label |
| Query 3 (split) | `26, 23, 1` | `26` | `26 + 3.2 = 29.2` | No | Skipped; saves privacy budget and keeps noisy label out of student |

```python
import numpy as np


def confident_gnmax_aggregate(
    teacher_predictions,
    num_classes,
    threshold,
    threshold_noise_std,
    selection_noise_std,
    rng,
):
    """Return a noisy consensus label only when teacher agreement clears the noisy threshold."""
    vote_counts = np.bincount(teacher_predictions, minlength=num_classes).astype(float)
    noisy_max = float(np.max(vote_counts)) + rng.normal(loc=0.0, scale=threshold_noise_std)

    if noisy_max < threshold:
        return None, vote_counts

    noisy_counts = vote_counts + rng.normal(loc=0.0, scale=selection_noise_std, size=num_classes)
    return int(np.argmax(noisy_counts)), vote_counts
```

A common rule of thumb is to set `threshold_noise_std` (`σ₁`) larger than `selection_noise_std` (`σ₂`) (for example, `σ₁ = 15` to `20` and `σ₂ = 4` to `8` when using `100+` teachers) and set `threshold` (`T`) around `60%` to `80%` of the number of teachers.

## Tuning PATE and Comparing Approaches

### Tuning PATE parameters

Five knobs control the balance between student accuracy and cumulative `ε`:

| Parameter | What it controls | Effect of increasing it |
|---|---|---|
| Number of teachers (`N`) | How many disjoint shards split the private data | Larger vote margins and stronger privacy per query, while each teacher gets fewer rows and may lose accuracy |
| Selection noise (`σ₂`) | Noise added to vote counts when picking a label | Lower `ε` per answered query (stronger privacy), while raising the chance of flipping the student's training labels |
| Consensus threshold (`T`) | Minimum noisy vote count needed to answer a query | Higher label quality and lower privacy cost per answered query, while skipping more public queries (requiring a larger public pool) |
| Threshold noise (`σ₁`) | Noise added inside the Confident-GNMax gate | Lower privacy cost for checking queries, while making the pass/skip boundary fuzzier |
| Number of answered queries | How many labeled public examples the student receives | Better student accuracy up to a point, while steadily increasing cumulative `ε` |

### PATE vs. DP-SGD

Both PATE and [DP-SGD](/collections/ai-security/ai-dp-sgd) deliver formal `(ε, δ)`-differential privacy, yet they fit different real-world setups:

| Dimension | DP-SGD | PATE |
|---|---|---|
| **Where privacy happens** | Inside the training loop (clipping per-sample gradients and adding Gaussian noise every step) | At the label boundary between private teachers and a public student (noisy majority voting) |
| **Supported model families** | Gradient-based models only (neural networks, logistic regression); needs per-sample gradients (no `BatchNorm`) | Any model family for teachers or student (trees, random forests, SVMs, neural nets, mixed ensembles) |
| **Public data requirement** | None (trains directly on private data) | Requires an unlabeled public dataset from a similar distribution to train the student |
| **Private dataset size** | Works on medium datasets (thousands to tens of thousands of rows) | Needs enough private rows to split across dozens or hundreds of disjoint teachers without starving them |
| **Compute cost** | Slower per step due to per-sample gradients and virtual batching | Trains `N` separate teachers (easy to parallelize across machines) plus one standard student |
| **Data isolation** | Deployed weights were trained directly on private data (protected by noise) | Deployed student never sees a single private record; teachers can be deleted after distillation |

Choose **DP-SGD** when you are training a neural network and have no public unlabeled dataset. Choose **PATE** when you want to use non-neural models (such as gradient-boosted trees), when you already have abundant unlabeled public data, or when organizational policy requires keeping raw private data completely separated from the deployed model's training pipeline.

## PATE Privacy Evaluation

Evaluating a PATE deployment involves two complementary checks: computing the formal `(ε, δ)` privacy bound from the teacher vote logs, and auditing the deployed student empirically against privacy attacks.

### Data-independent vs. data-dependent accounting

Like DP-SGD, PATE tracks cumulative privacy loss across queries using **Rényi Differential Privacy (RDP)** accounting (which combines many queries much more tightly than naive addition) and converts the final total into `(ε, δ)` for a target `δ < 1 / dataset_size`.

- **Data-independent bound**: assumes every single query was a worst-case tie (`25-25`) and depends only on the number of queries and the noise scale `sigma`. It is simple to compute, yet very pessimistic.
- **Data-dependent bound**: uses the actual vote margins observed across your queries (how strongly the teachers agreed on each public input) to compute a much tighter `ε`. Because the vote margins themselves depend on the private data, you must be careful not to leak them: either keep the exact data-dependent `ε` internal or sanitize it with a small extra privacy cost before publishing it.

In Python, you can compute the RDP privacy cost directly from the saved `all_vote_counts` array using established accountants (such as the PATE analysis module in `opacus.accountants.analysis.pate` or `tensorflow-privacy`'s PATE analyzer):

```python
import numpy as np


def summarize_teacher_consensus(all_vote_counts):
    """Inspect vote margins before running formal RDP accounting."""
    totals = all_vote_counts.sum(axis=1)
    top_votes = all_vote_counts.max(axis=1)
    agreement_rates = top_votes / totals

    return {
        "num_queries": int(len(all_vote_counts)),
        "mean_agreement": float(np.mean(agreement_rates)),
        "pct_above_80pct": float(np.mean(agreement_rates >= 0.80) * 100.0),
        "pct_close_split": float(np.mean(agreement_rates < 0.60) * 100.0),
    }
```

If `pct_close_split` is high (many queries where fewer than `60%` of teachers agree), your teachers are either underfitting because there are too many shards, or your public dataset does not match the private data distribution well. Fix that before spending your privacy budget.

### Empirical attack audits and common mistakes

Formal `(ε, δ)` accounting proves what the math allows **assuming the implementation matches the assumptions**. Pairing the formal bound with an empirical [Shadow Model Attack](/collections/ai-security/ai-shadow-model-attack) against the deployed student model (testing whether an attacker can distinguish private teacher training rows from held-out non-members) catches real-world bugs that break PATE's guarantee:

- **Overlapping teacher shards**: accidentally sampling teachers with replacement (bagging / bootstrap sampling) or putting the same person's records into multiple shards breaks the `sensitivity = 1` assumption.
- **Leaking private data into the "public" pool**: reusing validation rows from the private dataset as student queries bypasses the noisy aggregation boundary completely.
- **Releasing raw vote counts or teacher probabilities**: returning `[38, 10, 2]` or averaged softmax probabilities instead of the single noisy winning label leaks far more information than GNMax accounts for.
- **Unbudgeted hyperparameter tuning**: running dozens of PATE labeling passes on the private teachers to pick the best `threshold` and `noise_std`, then reporting only the final run's `ε`, understates true privacy loss. Tune teacher architecture and shard count on synthetic or public proxy data first, then budget every pass that touches the real private teachers.
