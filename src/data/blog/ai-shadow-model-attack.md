---
title: "Shadow Model Attack"
slug: ai-shadow-model-attack
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-08T00:00:00+03:00
description: "How shadow model membership inference attacks train clone classifiers on auxiliary data to generate labeled attack datasets, implementing the full pipeline in PyTorch and scikit-learn, evaluating per-class leakage, and defending models against it."
---

## Introduction

A **shadow model attack**, introduced by Shokri et al. (2017), is a black-box [membership inference](/collections/ai-security/ai-privacy#membership-inference) technique that trains a second classifier (the **attack model**) to inspect a target model's prediction probabilities and decide whether a given input was part of the target's training set (`in`) or unseen (`out`).

A single global confidence threshold (like the `0.90` baseline in [Measuring Privacy Leakage](/collections/ai-security/ai-privacy#measuring-privacy-leakage)) misses information in the model's outputs. Easy or common classes often score `0.92` even on unseen test examples, while harder or rarer classes might score `0.78` on real training members. The spread across runner-up class probabilities also shifts between members and non-members.

Training a binary classifier directly on the target model's outputs would solve this, except the attacker does not know which records were inside or outside the target's private training set. Shadow models supply those missing labels: the attacker trains look-alike clone models on auxiliary data they control, records each clone's outputs on its own known training and test rows, and uses that labeled table to train the attack classifier before querying the real target.

## How the Shadow Model Attack Works

The attack runs in three stages. Stages 1 and 2 happen entirely offline on the attacker's own hardware and auxiliary data; the target model is only queried in Stage 3.

![Three-stage pipeline diagram for the shadow model membership inference attack. Stage 1 in blue, Train shadow models (offline): Auxiliary Shadow Pool (same distribution as target data, disjoint from target training rows, split 50/50 into shadow_train and shadow_test per shadow model) flows down into K Shadow Models (train K clones matching the target architecture and training setup where you know the exact in/out split). A stepped arrow leads into Stage 2 in orange, Train attack classifier (offline): Labeled Attack Dataset (query each shadow model on its own shadow_train rows labeled 1 for in and shadow_test rows labeled 0 for out, saving probability vectors and classes) flows down into Attack Classifier(s) (train one binary classifier per class or one global model to separate member from non-member confidence patterns). Stage 3 in purple, Attack the target (black-box): Query Target Model (send candidate records to the black-box target API and collect returned probability vectors without access to weights or training files) flows down into Membership Prediction, which also receives an arrow from Attack Classifier(s) to output a P(member) score and in vs. out decision per record. A dashed footer notes that Stages 1 and 2 run completely offline on the attacker's data and the target model is only queried in Stage 3.](/images/ai-shadow-model-attack/shadow-attack-pipeline.svg)

### What the attack dataset looks like

Consider a 3-class classifier (`cat`, `dog`, `bird`). After training a shadow model on its `shadow_train` slice, you query that shadow model on records from `shadow_train` (labeled `1`) and records from `shadow_test` (labeled `0`). Each query becomes one training row for the attack classifier:

| Record | True class | Shadow probabilities `[cat, dog, bird]` | Top-1 confidence | Top-1 minus top-2 gap | Attack label |
|---|---|---|---|---|---|
| Row A | `cat` | `[0.96, 0.03, 0.01]` | `0.96` | `0.93` | `1` (member) |
| Row B | `cat` | `[0.71, 0.21, 0.08]` | `0.71` | `0.50` | `0` (non-member) |
| Row C | `bird` | `[0.12, 0.09, 0.79]` | `0.79` | `0.67` | `1` (member) |
| Row D | `bird` | `[0.42, 0.11, 0.47]` | `0.47` | `0.05` | `0` (non-member) |

Compare Row B and Row C. Both sit in the `0.70` to `0.80` confidence range, yet Row C (`bird`, `0.79`) is a training member while Row B (`cat`, `0.71`) is an unseen non-member. A single global threshold at `0.80` misses Row C; lowering the threshold to `0.70` falsely flags Row B. Because `cat` is easier for the model than `bird`, separating members from non-members works much better when the attack classifier knows the class label and sees the full probability vector.

## Setup Overview

An honest lab setup or internal privacy audit keeps target data and shadow data strictly separate. If the shadow models accidentally train on copies of the target's training rows, the attack classifier learns record-specific artifacts and inflates your measured accuracy.

- **Disjoint target and shadow pools**: split the full dataset into two non-overlapping halves first: a **target pool** (further split 50/50 into `target_train` and `target_test`) and an **auxiliary shadow pool** (used only by the attacker).
- **Matching the target's training behavior**: shadow models transfer best when they use the same architecture, optimizer, learning rate, and epoch count as the target. When an attacker does not know the exact architecture, Salem et al. (2019) showed that a reasonable substitute network trained on similar data still transfers membership signals because [overfitting](/collections/ai-security/ai-supervised-learning#generalization-overfitting-and-underfitting) produces similar probability gaps across standard classifiers.
- **Number of shadow models (`K`)**: a single shadow model (`K = 1`) can already train a working attack classifier on large datasets. Training `4` to `10` shadow models on different random 50/50 splits of the shadow pool generates more attack rows and smooths out random noise from any single training run, at a cost of `K` extra training runs.

The helper below creates a clean, non-overlapping split between the target model's data and the attacker's shadow pool.

```python
import torch
from torch.utils.data import Subset


def split_target_and_shadow_pools(dataset, seed=42):
    """Split a dataset into disjoint target (train/test) and shadow pools."""
    n = len(dataset)
    generator = torch.Generator().manual_seed(seed)
    indices = torch.randperm(n, generator=generator).tolist()

    half = n // 2
    target_indices = indices[:half]
    shadow_indices = indices[half:]

    target_mid = len(target_indices) // 2
    target_train = Subset(dataset, target_indices[:target_mid])
    target_test = Subset(dataset, target_indices[target_mid:])
    shadow_pool = Subset(dataset, shadow_indices)

    return target_train, target_test, shadow_pool
```

Once `target_train` is set aside, train the target classifier on `target_train` only. Keep `target_test` untouched until final evaluation so the target model never sees it.

## Training Shadow Models

Each shadow model repeats the same cycle on a fresh random 50/50 split of `shadow_pool`:

1. Draw a new 50/50 split (`shadow_train` and `shadow_test`) from `shadow_pool` using a different seed for each shadow model.
2. Initialize a new model from scratch and train it on `shadow_train` with the same training loop used for the target.
3. Switch the trained shadow model to [eval mode](/collections/ai-security/ai-neural-networks#train-and-eval-modes) (disabling dropout and locking BatchNorm statistics), query it on `shadow_train` and `shadow_test`, and convert raw class scores into probabilities with `torch.softmax`.
4. Label every `shadow_train` output as `1` (member) and every `shadow_test` output as `0` (non-member).

Splitting inference collection from the shadow loop keeps both pieces easy to reuse when you query the target model later.

```python
import numpy as np
import torch
from torch.utils.data import DataLoader


def collect_confidence_vectors(model, loader, device="cpu"):
    """Return softmax probability vectors and true labels for a DataLoader."""
    model.eval()
    all_probs = []
    all_labels = []

    with torch.no_grad():
        for inputs, labels in loader:
            logits = model(inputs.to(device))
            probs = torch.softmax(logits, dim=1).cpu().numpy()
            all_probs.append(probs)
            all_labels.append(labels.numpy())

    return np.vstack(all_probs), np.concatenate(all_labels)
```

With `collect_confidence_vectors` ready, `build_shadow_attack_data` trains `num_shadows` independent shadow models and stacks all of their member and non-member outputs into one labeled attack dataset.

```python
def build_shadow_attack_data(
    make_model, train_model, shadow_pool, num_shadows=5, batch_size=64, device="cpu"
):
    """Train K shadow models and collect labeled (probs, class, is_member) rows."""
    probs_list, classes_list, members_list = [], [], []
    n = len(shadow_pool)
    half = n // 2

    for s in range(num_shadows):
        gen = torch.Generator().manual_seed(100 + s)
        perm = torch.randperm(n, generator=gen).tolist()
        s_train = Subset(shadow_pool, perm[:half])
        s_test = Subset(shadow_pool, perm[half:])

        train_loader = DataLoader(s_train, batch_size=batch_size, shuffle=True)
        eval_train_loader = DataLoader(s_train, batch_size=batch_size, shuffle=False)
        eval_test_loader = DataLoader(s_test, batch_size=batch_size, shuffle=False)

        shadow_model = make_model().to(device)
        train_model(shadow_model, train_loader, device=device)

        in_probs, in_classes = collect_confidence_vectors(shadow_model, eval_train_loader, device)
        out_probs, out_classes = collect_confidence_vectors(shadow_model, eval_test_loader, device)

        probs_list.extend([in_probs, out_probs])
        classes_list.extend([in_classes, out_classes])
        members_list.extend([np.ones(len(in_probs), dtype=int), np.zeros(len(out_probs), dtype=int)])

    return np.vstack(probs_list), np.concatenate(classes_list), np.concatenate(members_list)
```

Pass `eval_train_loader` with `shuffle=False` when collecting confidence vectors so row order stays predictable if you inspect individual records afterward.

## Building the Attack Classifier

The attack classifier takes a probability vector (and optionally summary features derived from it) and outputs `P(member)`, the estimated probability that the record was in training.

### Per-class vs. global attack models

You can organize the attack classifier in two ways:

| Design | How it works | When to use it |
|---|---|---|
| **Per-class attack models** (Shokri et al., 2017) | Train one separate binary classifier for each target class (for example, one for `cat`, one for `dog`, one for `bird`) | Default choice when each class has enough shadow examples (roughly 200+ rows per class); captures class-specific difficulty and confidence curves cleanly |
| **Single global attack model** | Train one binary classifier across all classes using sorted probabilities, true-class confidence, and correctness (optionally with one-hot class IDs) | Better when the dataset has many classes (such as 100+ classes) or rare classes with too few shadow rows to train their own classifier |

Simple binary classifiers such as [Logistic Regression](/collections/ai-security/ai-logistic-regression), a shallow [Random Forest](/collections/ai-security/ai-random-forests), or a small two-layer neural network work well as attack models. Deeper models rarely improve transfer to the target and tend to overfit to quirks of the shadow models.

### Feature engineering and training

Raw unsorted probabilities already work, and adding three lightweight features gives the attack model sharper signals without leaking extra information:

- **Sorted probability vector**: descending class probabilities (`[top-1, top-2, ..., top-k]`) capture how sharply peaked the model's prediction is.
- **True-class confidence**: the probability assigned specifically to the record's true label (which stays informative even when the model misclassifies a non-member).
- **Top-1 minus top-2 margin and correctness**: how far ahead the winning class sits above the runner-up, plus `1.0` if the prediction matched the true class and `0.0` otherwise.

```python
from sklearn.ensemble import RandomForestClassifier


def extract_attack_features(probs, true_classes):
    """Build compact membership features from softmax probability vectors."""
    rows = np.arange(len(probs))
    sorted_probs = np.sort(probs, axis=1)[:, ::-1]
    true_conf = probs[rows, true_classes].reshape(-1, 1)
    top_gap = (sorted_probs[:, 0] - sorted_probs[:, 1]).reshape(-1, 1)
    is_correct = (probs.argmax(axis=1) == true_classes).astype(float).reshape(-1, 1)

    return np.hstack([sorted_probs, true_conf, top_gap, is_correct])


def train_per_class_attack_models(attack_probs, true_classes, member_labels):
    """Train one binary Random Forest attack model per target class."""
    features = extract_attack_features(attack_probs, true_classes)
    attack_models = {}

    for cls in np.unique(true_classes):
        mask = true_classes == cls
        clf = RandomForestClassifier(n_estimators=100, max_depth=8, random_state=42)
        clf.fit(features[mask], member_labels[mask])
        attack_models[int(cls)] = clf

    return attack_models
```

Setting `max_depth=8` stops the trees from memorizing tiny fluctuations in the shadow models' outputs so the learned rules transfer cleanly to the real target model.

## Executing and Evaluating the Attack

To execute the attack against the target model, query the target on a balanced set of `target_train` rows (ground-truth `1`) and `target_test` rows (ground-truth `0`), transform the target's confidence vectors with the exact same `extract_attack_features` function, and score each row with its matching per-class attack classifier.

```python
from sklearn.metrics import roc_auc_score, roc_curve


def evaluate_shadow_attack(attack_models, target_probs, target_classes, is_member):
    """Run trained attack models on target outputs and compute overall and per-class metrics."""
    features = extract_attack_features(target_probs, target_classes)
    member_scores = np.zeros(len(target_probs), dtype=float)

    for cls, clf in attack_models.items():
        mask = target_classes == cls
        if mask.any():
            member_scores[mask] = clf.predict_proba(features[mask])[:, 1]

    preds = (member_scores >= 0.50).astype(int)
    tpr = preds[is_member == 1].mean()
    fpr = preds[is_member == 0].mean()

    fpr_curve, tpr_curve, _ = roc_curve(is_member, member_scores)
    tpr_at_1pct_fpr = tpr_curve[fpr_curve <= 0.01][-1]

    per_class = {}
    for cls in sorted(attack_models):
        mask = target_classes == cls
        if mask.any() and len(np.unique(is_member[mask])) == 2:
            per_class[cls] = {
                "accuracy": float((preds[mask] == is_member[mask]).mean()),
                "roc_auc": float(roc_auc_score(is_member[mask], member_scores[mask])),
            }

    return {
        "accuracy": float((preds == is_member).mean()),
        "advantage": float(tpr - fpr),
        "roc_auc": float(roc_auc_score(is_member, member_scores)),
        "tpr_at_1pct_fpr": float(tpr_at_1pct_fpr),
        "per_class": per_class,
    }
```

### Reading the results

Inspecting both the ROC curve and the per-class breakdown reveals leakage patterns that a single overall accuracy score hides.

![Two side-by-side plots illustrating shadow model attack evaluation. Left panel, Attack ROC curve comparing shadow model vs. threshold: dashed gray diagonal marks random guessing (AUC = 0.50), blue curve shows a single confidence threshold (AUC = 0.72), and orange curve shows a per-class shadow attack (AUC = 0.85); a dotted vertical line at 5% FPR highlights that the shadow attack catches 60% of members compared to 32% for the threshold. Right panel, Per-class attack accuracy (illustrative): a bar chart across six classes with a dashed horizontal line at 50% random guessing shows common Classes 0 and 1 at 58% and 62% (blue), Class 2 at 69% (blue), Class 3 at 74% (orange), and rare Classes 4 and 5 climbing to 81% and 86% (orange).](/images/ai-shadow-model-attack/attack-roc-and-classes.svg)

- **Rare and harder classes leak far more than common classes**: when a class has fewer training rows, the target model has to memorize individual examples to fit them. Overall attack accuracy might be `68%`, while the per-class breakdown reaches `85%` or higher on rare subgroups.
- **Overfitting sets the attack ceiling**: a target model with `99%` train accuracy and `68%` test accuracy leaves a wide probability gap that shadow models exploit cleanly. If train and test accuracy are nearly identical (`84%` vs. `82%`), average attack accuracy drops close to `50%`, so checking `tpr_at_1pct_fpr` becomes the main check for outlier leakage.
- **Imbalanced evaluation splits inflate raw accuracy**: evaluating all of `target_train` against a smaller `target_test` (such as a `2:1` split) raises the majority-class baseline to `66.7%`. An attack model that predicts `member` on almost every row can report `69%` accuracy while its `ROC-AUC` sits near `0.58`. Either evaluate on a balanced `1:1` member/non-member sample or rely on `ROC-AUC` and `TPR - FPR`.
- **Inspecting the attack model's learned threshold**: when using a global attack classifier fed `[probabilities, one_hot(true_class)]` (for example `[0.90, 0.10, 1, 0]` on a binary classifier), sweeping synthetic confidence values from `0.50` to `1.00` for each class shows the exact confidence level where `P(member)` crosses `0.50`. That check reveals quickly whether the attack classifier learned a real per-class cutoff or collapsed toward predicting one side.

### When shadow attacks underperform

If your attack scores near `0.50` ROC-AUC on a model you suspect is overfitting, check three common setup issues:

- **Distribution mismatch**: if the shadow pool comes from a different population or preprocessing pipeline than the target's training data (such as different image normalization or feature scaling), the shadow models' confidence curves will not match the target's.
- **Mismatched overfitting level**: training shadow models for 5 epochs when the target was trained for 80 epochs makes the shadow models far less overconfident than the target, weakening transfer.
- **Missing true labels at attack time**: the feature builder above assumes the attacker knows (or guesses) the candidate record's true class. When true labels are unknown, drop `true_conf` and `is_correct` and train a global attack classifier on the sorted probability vector and top-1/top-2 margin alone.

## Remediation

Stopping shadow model membership inference combines cutting off the probability signals the attack classifier learns from with reducing or mathematically bounding how much individual training records shape the model's weights.

- **Return hard labels instead of full probability vectors**: when clients only need the predicted class, strip softmax scores from inference API responses (or round top-1 confidence coarsely) so attackers cannot extract runner-up probabilities and margins.
- **Reduce overfitting during training**: apply L2 weight decay, dropout, data augmentation, and early stopping to narrow the train/test confidence gap, especially on smaller or imbalanced classes.
- **Train sensitive models with formal differential privacy**: use [Differential Privacy and DP-SGD](/collections/ai-security/ai-dp-sgd) (clipping per-sample gradients and injecting calibrated noise during training) or [PATE](/collections/ai-security/ai-pate) (distilling noisy consensus votes from isolated teacher models into a student model) to place a mathematical `(ε, δ)`-DP bound on membership leakage.
- **Harden inference APIs**: enforce authentication, per-user rate limits, and logging on prediction endpoints ([AI Defense](/collections/ai-security/ai-defense)) to raise the cost of querying large batches of candidate records.
- **Audit per-class leakage before deployment**: run a shadow model audit internally against held-out test splits and review per-class ROC-AUC and TPR at low FPR (`1%` or `0.1%`) instead of checking only overall accuracy.
