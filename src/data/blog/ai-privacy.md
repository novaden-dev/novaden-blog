---
title: "AI Privacy"
slug: ai-privacy
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-08T00:00:00+03:00
description: "How trained machine learning models leak information about their training data through membership inference, attribute inference, model inversion, and training data extraction, why overfitting and memorization cause leakage, how to measure privacy risk, and where defenses like DP-SGD and PATE apply."
---

## Introduction

**AI privacy** focuses on protecting information about the people and records inside a model's training dataset. Organizations often lock down raw databases, strip identifiers, or delete training files after a model finishes training, assuming the deployed model file only holds abstract math. In practice, a trained model's weights retain traces of specific individuals and unusual examples from its training data, and querying the deployed model can expose those traces without ever touching the underlying database.

Privacy attacks target a different asset than the other attacks in this handbook. Data poisoning ([Label Flipping](/collections/ai-security/ai-label-flipping), [Clean Label Attacks](/collections/ai-security/ai-clean-label)) corrupts the training process, [Evasion Attacks](/collections/ai-security/ai-evasion) fool predictions at inference time, and [Model Reverse Engineering](/collections/ai-security/ai-model-reverse-engineering) copies the model's behavior. Privacy attacks aim directly at the **training data** behind the model.

## Four Privacy Attack Classes

An attacker interacting with a deployed model can try to recover four kinds of private information from its training set.

![Two columns showing how a trained model leaks training data through four privacy attacks. On the left in blue, Private Training Data (medical charts, customer rows, photos, or internal text) flows down into Trained Model (learns general patterns while weights keep traces of individual and rare records), which flows down into Exposed Surface (prediction API with scores or labels, generated outputs, or accessible weights and gradients). Branching arrows connect Exposed Surface to four orange attack cards on the right: 1. Membership Inference asks whether a specific record was in the training set and reveals inclusion in a sensitive group such as a clinic cohort; 2. Attribute Inference uses partial public fields to recover a hidden sensitive trait like income bracket or health status; 3. Model Inversion finds inputs that produce high confidence for class X to reconstruct representative inputs such as a recognizable face; 4. Training Data Extraction uses prompts to pull exact memorized text, PII, or secrets out of generative models. A dashed footer notes that deleting raw training files after training does not remove these risks because deployed weights and outputs still carry traces.](/images/ai-privacy/privacy-attacks-map.svg)

| Attack class | Attacker's question | Common target | What leaks | Example impact |
|---|---|---|---|---|
| **Membership inference** | Was this specific record in the training set? | Classifiers, tabular and vision models, LLMs | Binary membership (in vs. out) | Knowing a patient was in a cancer study dataset exposes their diagnosis |
| **Attribute inference** | Given known public fields, what is a hidden field? | Classifiers trained on user profiles or tabular data | Missing sensitive features | Inferring income bracket, health status, or political leaning from public attributes |
| **Model inversion** | What input produces a high score for class `X`? | Face recognition, medical imaging, identity classifiers | Reconstructed representative inputs | Recovering a recognizable face image tied to a person's class label |
| **Training data extraction** | Can prompts pull memorized sequences out verbatim? | LLMs, code models, diffusion models | Exact text, secrets, or training images | Prompting a language model to repeat an API key, email address, or private chat |

### Membership inference

A membership inference attack (Shokri et al., 2017) takes a candidate record and asks whether that exact record was part of the model's training dataset.

Knowing that someone was in a training set is already a privacy breach whenever membership itself carries sensitive meaning. A hospital model trained on records from an oncology ward, a fraud model trained on accounts flagged for investigation, or a salary classifier trained on one employer's payroll all reveal private facts as soon as an attacker confirms a person's record was used to train them. Membership inference also serves as a building block and audit metric for stronger attacks: if a model leaks whether a record was seen during training, it often leaks details about that record too.

### Attribute inference

In an attribute inference attack, the attacker already knows several public fields about a target person (such as age, postal code, and browsing history) and knows the person's record was in the training set, then uses the model to guess a hidden sensitive attribute (such as annual income or medical condition).

The attacker fills in each candidate value for the missing attribute, queries the model with each completed record, and compares the resulting predictions or confidence scores. Because the model learned correlations from the training set (and fits the true training record more tightly than fabricated variants), the candidate value that produces the most confident, lowest-loss prediction is often the real hidden value.

### Model inversion

Model inversion (Fredrikson et al., 2015) runs inference backward: given a target class label (such as a specific employee's ID in a face recognition classifier), the attacker searches for an input that maximizes the model's predicted probability for that class.

When each class corresponds to a single individual, optimizing a blank or noisy image until the classifier outputs 99% confidence for `Alice` can recover a blurry yet recognizable likeness of Alice's face. With white-box access, the attacker follows the [input gradient](/collections/ai-security/ai-gradient-evasion#the-gradient-with-respect-to-the-input) (the direction in pixel space that raises `Alice`'s score). With black-box access, the attacker pairs a generative model trained on public faces (such as a GAN) with queries to the target API so the search stays within realistic faces instead of noisy artifacts.

### Training data extraction

Generative models predict sequences (text tokens or image patches) directly, so memorization surfaces as verbatim repetition rather than subtle probability shifts. Carlini et al. (2021) showed that prompting an LLM with short prefixes or open-ended text causes it to emit full names, street addresses, phone numbers, and code snippets copied from its training corpus.

Extraction risk rises sharply with **data duplication**: a secret or paragraph that appears 10 or 50 times in a pretraining or fine-tuning corpus is far more likely to be repeated verbatim than a string that appeared once.

## Why Models Leak Training Data

### Overfitting and the confidence gap

During supervised training, an optimizer adjusts weights to push the loss down on the training set. When a model [overfits](/collections/ai-security/ai-supervised-learning#generalization-overfitting-and-underfitting) (fits training examples more closely than unseen test examples), its predictions behave differently on records it saw during training compared to fresh records from the same population.

On a training member, an overfitted classifier tends to assign very high probability to the true class (for example, `0.97` vs. `0.03`) and produce a very small loss. On an unseen non-member, the same model is less certain (for example, `0.72` vs. `0.28`) and makes more mistakes. That gap between member scores and non-member scores gives an attacker a clean statistical signal.

![Two side-by-side histograms comparing model confidence in the true class for training members in orange and unseen non-members in blue. Left panel, Overfitted model with a wide confidence gap: training members pile up sharply between 0.90 and 1.00 while unseen non-members spread broadly between 0.40 and 0.90, with a dashed vertical threshold line at 0.90 separating most members to the right. Right panel, Generalized or private model with overlapping scores: both training members and unseen non-members peak together around 0.75 to 0.90 and overlap almost completely, leaving little membership signal.](/images/ai-privacy/confidence-gap.svg)

### Memorization of rare outliers

Keeping average train accuracy and test accuracy close reduces leakage on typical records, yet does not eliminate privacy risk. Feldman (2020) showed that in datasets with a long tail of rare subgroups or unique cases, a classifier often has to memorize individual outliers to achieve high accuracy on those rare patterns.

Because an outlier has few or no nearby examples to average against, the network stores its specific features directly in its weights. A model with a `2%` average train/test gap can still expose its rarest 1% of training records (such as patients with an uncommon condition or customers with unusual transaction patterns) with high certainty.

### High-dimensional outputs

A multi-class classifier outputs a probability for every class via softmax (all class scores summing to `1.0`). Even when the model picks the right top class on both a member and a non-member, the spread of the runner-up probabilities and the entropy (uncertainty) of that vector differ between training records and unseen records. Returning full probability vectors or raw class scores gives attackers much more signal to train an attack classifier than returning only the winning label.

## Attacker Access and Threat Models

The strength of a privacy attack depends on what the attacker can observe from the model and what outside data they hold.

| Access level | What the attacker sees | Typical privacy attacks |
|---|---|---|
| **Black-box (confidence scores)** | Full probability vector or top-k scores per query | Confidence-threshold and shadow model membership inference, attribute inference, query-based model inversion |
| **Black-box (label-only)** | Predicted class label only (`approved` / `denied`), no scores | Boundary-distance membership inference (measuring how large a perturbation is needed to flip the label; members often sit deeper inside their class region) |
| **White-box** | Full architecture, trained weights, intermediate activations, or per-batch gradients | Gradient-based model inversion, activation/gradient membership inference, gradient inversion in federated learning |

Label-only access slows an attacker down and raises their query count, yet does not make a model private on its own. An attacker can perturb a candidate record step by step until the returned label flips (similar to the distance idea behind [decision boundaries](/collections/ai-security/ai-logistic-regression#the-decision-boundary)): training members frequently require larger perturbations to cross the boundary than unseen non-members.

Attackers also combine model access with **auxiliary data**: a separate dataset drawn from a similar distribution (such as public records, older data dumps, or synthetic samples). Auxiliary data lets an attacker train their own look-alike **shadow models** where they know exactly which records were inside or outside training, then transfer what they learn to attack the real target model.

## Measuring Privacy Leakage

Evaluating privacy risk starts with testing how well an attacker can distinguish real training members from unseen non-members drawn from the same distribution.

Suppose you audit a trained classifier using a balanced probe set of `200` records: `100` actual training members and `100` held-out non-members. You apply a simple baseline rule: predict `member` whenever the model's confidence in the record's true class is at least `0.90`.

| Actual status | Predicted `member` (`conf >= 0.90`) | Predicted `non-member` (`conf < 0.90`) | Row total |
|---|---|---|---|
| **Training member** | `78` (True Positive) | `22` (False Negative) | `100` |
| **Unseen non-member** | `26` (False Positive) | `74` (True Negative) | `100` |

Four metrics summarize what this audit tells you:

- **Attack accuracy**: `(78 + 74) / 200 = 76.0%`. On a balanced 50/50 probe set, random guessing scores `50.0%`, so `76.0%` shows the classifier is leaking membership.
- **Precision and recall (TPR)**: precision is `78 / (78 + 26) = 75.0%` (three out of four flagged records were genuinely in training), and recall (true positive rate, `TPR`) is `78 / 100 = 78.0%`.
- **Membership advantage**: `TPR - FPR = 0.78 - 0.26 = 0.52`, where `FPR` is the false positive rate (`26 / 100 = 0.26`). Advantage ranges from `0.00` (random guessing) to `1.00` (perfect identification) and directly measures how far the attacker beats chance at a chosen threshold.
- **ROC-AUC (area under the receiver operating characteristic curve)**: measures separability across every possible confidence threshold instead of locking in `0.90`. An AUC of `0.50` means the score distributions are indistinguishable; `1.00` means members and non-members separate cleanly.

### Why average accuracy can hide real leaks

Carlini et al. (2022) showed that average accuracy and overall AUC can understate privacy danger. Imagine a model where an attacker sets a strict threshold that flags `10` out of `100` real training members (the rarest outliers) and only `1` out of `100` non-members (`1%` false positive rate):

- **Average accuracy**: `(10 + 99) / 200 = 54.5%`, barely above a coin flip.
- **Precision on flagged records**: `10 / (10 + 1) = 90.9%`.

Even though the attack looks weak on average, the attacker identified 10 specific individuals in the training set with over 90% certainty. Privacy audits pair overall AUC with **TPR at low FPR** (such as TPR at `1%` or `0.1%` FPR) to catch leaks affecting vulnerable outliers.

### Running a quick confidence-threshold audit

Before building a full shadow model attack, a short threshold audit gives you a baseline measurement of how much a classifier's confidence scores separate training members from unseen test records.

```python
import numpy as np
from sklearn.metrics import roc_auc_score, roc_curve


def audit_confidence_leakage(member_conf, nonmember_conf, threshold=0.90):
    """Measure basic membership leakage from true-class confidence scores."""
    scores = np.concatenate([member_conf, nonmember_conf])
    is_member = np.concatenate([
        np.ones(len(member_conf), dtype=int),
        np.zeros(len(nonmember_conf), dtype=int),
    ])

    preds = (scores >= threshold).astype(int)
    tpr = preds[is_member == 1].mean()
    fpr = preds[is_member == 0].mean()

    auc = roc_auc_score(is_member, scores)
    fpr_curve, tpr_curve, _ = roc_curve(is_member, scores)
    tpr_at_1pct_fpr = tpr_curve[fpr_curve <= 0.01][-1]

    return {
        "accuracy": float((preds == is_member).mean()),
        "advantage": float(tpr - fpr),
        "roc_auc": float(auc),
        "tpr_at_1pct_fpr": float(tpr_at_1pct_fpr),
    }
```

Pass the classifier's predicted probability for each record's true label on a sample of training rows (`member_conf`) and held-out test rows (`nonmember_conf`). If `roc_auc` sits well above `0.50` or `tpr_at_1pct_fpr` climbs far above `0.01`, the model is already leaking membership through its confidence scores alone.

## Where Privacy Defenses Fit

Privacy defenses split into two broad tiers: **empirical controls** that shrink the signals attackers exploit in practice, and **formal privacy mechanisms** that provide a mathematical upper bound on how much any single training record can influence the released model.

![Three-stage ML lifecycle diagram showing where privacy defenses sit. On the left in blue, Before training (empirical): 1. Data and Hygiene (strip PII and deduplicate repeated records, apply L2 penalty, dropout, and early stopping; cost: cuts average gap, yet outliers still leak). Arrows branch into two alternative orange cards in the middle, Training path (formal DP guarantee): top card 2a. DP-SGD (Training Loop) clips each example's gradient and adds calibrated Gaussian noise every step to produce one end-to-end (epsilon, delta)-DP model (cost: lower accuracy at tight epsilon, slower steps); bottom card 2b. PATE (Teacher Ensembles) trains teachers on disjoint private shards, adds noise to consensus votes on public data, then trains and deploys only the student (cost: needs public data and many shards). Both paths merge into a blue card on the right, At inference (empirical): 3. Inference API (return hard labels or rounded top-1 scores, require auth, rate limits, and lock model weights; cost: breaks score clients and label-only attacks remain). A dashed footer notes that empirical controls shrink leakage in practice while DP-SGD and PATE add a mathematical (epsilon, delta)-DP upper bound.](/images/ai-privacy/privacy-defenses-pipeline.svg)

The next three notes cover each side in practice: running a black-box [Shadow Model Attack](/collections/ai-security/ai-shadow-model-attack) to measure membership leakage without access to training internals, training with [Differential Privacy and DP-SGD](/collections/ai-security/ai-dp-sgd) in PyTorch and Opacus, and isolating private data with [PATE](/collections/ai-security/ai-pate).

## Remediation

Preventing training data leakage requires combining data hygiene, output minimization, privacy auditing, and formal privacy-preserving training whenever a model learns from sensitive records.

- **Audit before and after training**: remove unnecessary PII from training sets, deduplicate repeated records (especially in text corpora), and run a membership inference audit (reporting both ROC-AUC and TPR at low FPR) before deploying a model trained on sensitive data.
- **Minimize what inference APIs return**: expose only the top predicted class label when callers do not need full probability vectors, round confidence scores if scores are required, and pair API endpoints with authentication and per-user rate limits ([AI Defense](/collections/ai-security/ai-defense)).
- **Control overfitting**: apply L2 regularization, dropout, early stopping, and data augmentation to keep training and validation performance close, keeping in mind that these reduce average overfitting without guaranteeing privacy for rare records.
- **Use formal differential privacy for sensitive datasets**: train with DP-SGD when you need a single end-to-end model with a mathematical `(ε, δ)` privacy bound, or use PATE when you have enough private data to partition across teachers plus a public unlabeled dataset for training a student model.
- **Protect model artifacts and gradients**: restrict access to model checkpoints, intermediate activations, and federated gradient updates so attackers cannot upgrade from black-box queries to white-box inversion or gradient attacks.
