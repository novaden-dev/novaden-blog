---
title: "ElasticNet (EAD) Evasion Attack"
slug: ai-elasticnet
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-11T00:00:00+03:00
description: "How sparsity evasion attacks flip a model's prediction while changing as few features as possible, how ElasticNet (EAD) uses soft thresholding and FISTA in PyTorch, how sparsity weight beta changes the results, and how to defend against sparse attacks."
---

## Introduction

[FGSM and I-FGSM](/collections/ai-security/ai-fgsm) and [DeepFool](/collections/ai-security/ai-deepfool) change almost every pixel in an image by a tiny amount. **Sparsity evasion attacks** do the opposite: they try to flip a classifier's prediction while leaving as many pixels or features completely untouched as possible, aiming for a small **L1** total change or a low **L0** count of changed features (see [Measuring the Size of a Change](/collections/ai-security/ai-gradient-evasion#measuring-the-size-of-a-change)).

Changing only a few features matters in places where dense noise does not work:

- **Physical patches and sensors**: an attacker putting a small sticker on a sign or tampering with one sensor can change only a small piece of the input.
- **Tabular and security models**: in fraud or malware classifiers, most fields are fixed or hard to forge, so an attacker can edit only a few columns or file attributes.
- **Defense testing**: models trained to resist small changes spread across the whole image can still break when larger changes are concentrated in a few pixels.

The **Elastic-Net Attack (EAD)**, introduced by Chen, Sharma, Zhang, Yi and Hsieh (2018), is an optimization-based sparsity attack. It balances two goals at once: fool the model, and snap small, unimportant pixel changes back to exact zero. For a greedy attack that edits one pixel or one pair of pixels at a time, see [Jacobian-Based Saliency Map Attack (JSMA)](/collections/ai-security/ai-jsma).

## How ElasticNet Works

Normal gradient descent nudges almost every pixel a tiny bit on every step, so hundreds of pixels end up modified. ElasticNet prevents that in two ways:

1. **Balance flipping the label against changing the image**: each step tries to push the wrong class (or your chosen target class) above the current winner while penalizing both the total amount of change (L1) and large single-pixel spikes (L2).
2. **Snap tiny changes back to zero (soft thresholding)**: after each gradient step, any pixel that moved less than a small cutoff (`step_size × beta`) snaps straight back to its exact original value, and larger shifts get pulled slightly inward before clamping to `0` to `1`. Repeating that loop with momentum to speed it up is called **FISTA** (Fast Iterative Shrinkage-Thresholding Algorithm).

![Two side-by-side panels. Left panel: soft thresholding curve plotting kept pixel shift against candidate shift, with a shaded orange dead zone around zero where small shifts snap to 0, and blue diagonal segments outside the dead zone shifted inward by the cutoff compared to a dashed no-shrinkage line. Right panel: bar chart and overlaid orange line across beta values 0, 0.005, 0.01, 0.02, 0.05, and 0.10. Blue bars show the percentage of changed pixels (L0) falling from 62 percent at beta = 0 (labeled pure L2) down to 4 percent at beta = 0.10, while the orange line shows mean L2 distance rising from 1.45 to 3.25.](/images/ai-elasticnet/soft-thresholding.svg)

### What you tune when running it

- **`beta` (sparsity)**: the main dial. Higher `beta` widens the dead zone so fewer pixels change (lower L0 and L1), at the cost of stronger edits on the pixels that remain. Setting `beta = 0` turns off sparsity completely.
- **`c` (attack strength, tuned by binary search)**: controls how hard the attack pushes to flip the label. Too small and the label never flips; too large and it adds unnecessary distortion. ElasticNet runs an outer binary search over `c` (commonly 9 rounds), lowering `c` after a successful flip and raising it after a miss.
- **`margin` (confidence buffer)**: defaults to `0.0` (stop pushing as soon as another class beats the original). Raising `margin` forces the new class to win by a wider gap, which makes adversarial examples transfer better to other models at the cost of larger edits.
- **`rule` (`EN` vs `L1`)**: chooses which successful round wins at the end. Use `L1` for the fewest/smallest total changes, or `EN` for a balance of sparse and smooth.

As with FGSM and DeepFool, put the model in [eval mode](/collections/ai-security/ai-neural-networks#train-and-eval-modes) and wrap normalized models in `NormalizedModel` from [Handling Normalized Inputs](/collections/ai-security/ai-fgsm#handling-normalized-inputs) so pixel clamping stays in `0` to `1`.

## Core Implementation

![A six-step loop across two rows. Top row in blue, left to right: 1 Momentum point starting slightly ahead using the previous step, 2 Smooth cost computing L2 size penalty plus c times attack penalty on raw scores in eval mode, 3 Gradient step moving pixels downhill with a shrinking step size. Bottom row in orange, right to left: 4 Soft threshold plus clip snapping tiny shifts inside the cutoff to exact 0 and clipping pixels to 0..1, 5 Save best flip keeping the lowest EN or L1 score when the label flips, 6 Update momentum saving the new image for the next FISTA step. An orange arrow loops from step 6 back to step 1. A dashed footer notes that an outer binary search on c (9 rounds) lowers c after a valid flip to shrink the change and raises c if FISTA failed to flip the label.](/images/ai-elasticnet/fista-loop.svg)

Splitting the attack into four small functions keeps each job clear: the attack penalty, soft thresholding, one FISTA run, and the outer binary search.

### Attack penalty

`attack_penalty` compares the true (or target) class's raw score against the highest competing class's score for one image of shape `(1, num_classes)`.

```python
import torch

def attack_penalty(scores, label, targeted=False, margin=0.0):
    """Return how many points the attack still needs to flip the prediction."""
    num_classes = scores.size(1)
    other_mask = torch.ones(num_classes, dtype=torch.bool, device=scores.device)
    other_mask[label] = False

    chosen_score = scores[0, label]
    best_other = scores[0, other_mask].max()

    if targeted:
        return torch.clamp(best_other - chosen_score + margin, min=0.0)
    return torch.clamp(chosen_score - best_other + margin, min=0.0)
```

### Soft thresholding and clipping

`soft_threshold` snaps small pixel shifts to `0`, shrinks larger shifts inward by `cutoff`, and clamps pixels back into `0` to `1`.

```python
def soft_threshold(candidate, original, cutoff):
    """Snap shifts smaller than cutoff to 0 and clamp pixels into [0, 1]."""
    shift = candidate - original
    shrunk = torch.sign(shift) * torch.clamp(shift.abs() - cutoff, min=0.0)
    return torch.clamp(original + shrunk, 0.0, 1.0)
```

### One FISTA run

`run_fista` runs `max_iter` steps for one fixed value of `c`, returning the cleanest valid adversarial image it saw.

```python
def run_fista(model, original, label, c, beta=0.01, lr=0.01,
              max_iter=200, targeted=False, margin=0.0, rule="EN"):
    """Run FISTA for one fixed attack weight c."""
    cur_img = original.clone()
    mom_img = original.clone()
    best_adv = None
    best_score = float("inf")

    for step in range(max_iter):
        step_size = lr * (1.0 - step / max_iter)

        x = mom_img.detach().clone().requires_grad_(True)
        scores = model(x)
        loss = torch.sum((x - original) ** 2) + c * attack_penalty(scores, label, targeted, margin)

        model.zero_grad()
        loss.backward()

        with torch.no_grad():
            candidate = x - step_size * x.grad
            next_img = soft_threshold(candidate, original, cutoff=step_size * beta)

            # Check whether next_img flipped the prediction by the required margin
            new_scores = model(next_img)
            pred = int(new_scores.argmax(dim=1).item())
            margin_met = attack_penalty(new_scores, label, targeted, margin).item() == 0.0
            flipped = (pred == label) if targeted else (pred != label)

            if flipped and margin_met:
                diff = (next_img - original).flatten()
                l1 = float(diff.abs().sum().item())
                l2_sq = float((diff ** 2).sum().item())
                score = l1 if rule == "L1" else (l2_sq + beta * l1)
                if score < best_score:
                    best_score = score
                    best_adv = next_img.clone()

            # Carry momentum into the next step
            momentum = step / (step + 3.0)
            mom_img = next_img + momentum * (next_img - cur_img)
            cur_img = next_img

    return best_adv, best_score
```

### Outer binary search over `c`

`elasticnet_attack` wraps `run_fista` in a binary search over `c` and returns the best adversarial image found across all rounds.

```python
def elasticnet_attack(model, image, label, beta=0.01, lr=0.01,
                      search_steps=9, max_iter=200,
                      init_c=0.01, targeted=False, margin=0.0, rule="EN"):
    """Run ElasticNet (EAD) on one image tensor of shape (1, C, H, W)."""
    model.eval()
    original = image.detach().clone()

    low_c, high_c, c = 0.0, 1e10, init_c
    best_adv = original.clone()
    best_score = float("inf")
    succeeded = False

    for _ in range(search_steps):
        adv, score = run_fista(
            model, original, label, c=c, beta=beta, lr=lr,
            max_iter=max_iter, targeted=targeted, margin=margin, rule=rule,
        )

        if adv is not None:
            succeeded = True
            if score < best_score:
                best_score = score
                best_adv = adv
            # Flip worked: try a smaller c to shrink the change
            high_c = min(high_c, c)
            c = (low_c + high_c) / 2.0
        else:
            # Flip failed: raise c to push harder
            low_c = max(low_c, c)
            c = (low_c + high_c) / 2.0 if high_c < 1e9 else c * 10.0

    return best_adv, succeeded
```

> **Watch out:** Running 9 binary-search rounds of 200 FISTA steps takes 1,800 forward and backward passes for one image. Use smaller numbers like `search_steps=5` and `max_iter=100` while testing, then raise them for final measurements.

## Evaluating Sparsity and Performance

To see how sparse the result actually is, measure all four norms alongside Attack Success Rate (ASR). Using a tiny tolerance (`1e-4`, less than `0.03` out of 255 brightness levels) avoids counting floating-point rounding dust as changed pixels:

```python
import numpy as np

def measure_perturbation(original, adv, tol=1e-4):
    """Compute L0, L1, L2, and L-infinity metrics for one adversarial image."""
    diff = (adv - original).detach().cpu().numpy().ravel()
    changed = int(np.sum(np.abs(diff) > tol))
    return {
        "l0": changed,
        "l0_pct": round(100.0 * changed / diff.size, 2),
        "l1": round(float(np.linalg.norm(diff, ord=1)), 4),
        "l2": round(float(np.linalg.norm(diff, ord=2)), 4),
        "linf": round(float(np.linalg.norm(diff, ord=np.inf)), 4),
    }
```

### How `beta` changes sparsity

Sweeping `beta` trades changed pixel count (L0) against how strongly each edited pixel has to move (L2 and L∞):

| `beta` setting | Behavior | Effect on L0 / L1 | Effect on L2 / L∞ |
|---|---|---|---|
| `0.0` | Pure L2 optimization (no soft thresholding) | High L0 (many pixels move slightly) | Lowest L2 and L∞ |
| `0.005` to `0.01` | Balanced ElasticNet | L0 drops sharply; L1 falls | Small rise in L2 |
| `0.05` to `0.10` | Strong sparsity pressure | Very few pixels change; low L1 | Larger edits on the few pixels that do change |
| Too large (`> 0.5`) | Cutoff wipes out most gradient steps | Many samples fail to flip (ASR drops) | Needs larger `c` and more steps |

Plotting the original image, the adversarial image, and the absolute difference (`|adv - original|`) makes this visible right away: at `beta = 0` the difference looks like faint gray haze across the whole image, while at `beta = 0.05` it collapses into a handful of bright dots along the object's edges.

### Comparing ElasticNet, DeepFool, and JSMA

| | DeepFool | ElasticNet (EAD) | JSMA |
|---|---|---|---|
| Norm optimized | L2 | L1 + L2 (with L0 sparsity from soft thresholding) | L0 (count of changed pixels) |
| Targeted mode | No (untargeted) | Yes (targeted and untargeted) | Yes (targeted) |
| How it updates pixels | Steps toward closest boundary | Gradient step + soft thresholding + binary search | Picks top pixel(s) from Jacobian saliency map |
| Scales to large images | Moderate | Good (one gradient per step) | Poor (pairwise search explodes with image size) |
| Speed per image | Fast | Slow (hundreds to thousands of steps) | Slow on large images or many classes |

## Remediation

ElasticNet succeeds when a model relies heavily on a small subset of input features and exposes gradients to the attacker. Hardening a model against sparse evasion requires testing and training specifically for L1 and L0 perturbations rather than assuming L∞ or L2 defenses carry over.

- **Include L1 and sparse attacks in adversarial training**: models trained only against L∞ or L2 perturbations often remain vulnerable to sparse L1/L0 attacks (and vice versa). Mix L1 or ElasticNet examples into [Adversarial Training](/collections/ai-security/ai-adversarial-training) when sparse changes are in scope.
- **Apply input preprocessing for isolated pixel spikes**: spatial smoothing filters such as median filtering or bit-depth reduction (feature squeezing) can blunt sharp single-pixel edits on images, though they must be tested against adaptive attackers who account for the filter.
- **Evaluate certified L1 or L0 defenses**: randomized smoothing with Laplace or uniform noise gives certified L1 bounds, and randomized ablation (masking random subsets of pixels and taking a majority vote) gives certified L0 bounds against sparse changes.
- **Restrict model access and raw score exposure**: keep weights private, return only top-1 labels instead of raw scores or full probability lists on public APIs, and rate-limit repeated queries to slow down copying the model (see [Model Reverse Engineering](/collections/ai-security/ai-model-reverse-engineering#remediation)).
