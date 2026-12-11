---
title: "Jacobian-Based Saliency Map Attack (JSMA)"
slug: ai-jsma
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-11T00:00:00+03:00
description: "How JSMA uses a model's per-class input gradients (the Jacobian) and saliency maps to pick the fewest pixels needed for a targeted misclassification, comparing single-pixel and pairwise versions in PyTorch, evaluating trade-offs, and defending against L0 attacks."
---

## Introduction

The **Jacobian-Based Saliency Map Attack (JSMA)**, introduced by Papernot, McDaniel, Jha, Fredrikson, Celik and Swami (2016), is a targeted sparsity evasion attack that tries to change as **few pixels as possible** (minimizing **L0 distance**; see [Measuring the Size of a Change](/collections/ai-security/ai-gradient-evasion#measuring-the-size-of-a-change)).

[FGSM and I-FGSM](/collections/ai-security/ai-fgsm) move every pixel at once, and [ElasticNet (EAD)](/collections/ai-security/ai-elasticnet) optimizes every pixel together while snapping small changes back to zero. JSMA takes a greedy route instead: on each step, it scores every pixel (or pair of pixels) by how much editing it boosts a chosen target class while hurting all other classes, changes only the top pixel or pair by a fixed step size `theta`, and repeats until the target class wins or the pixel budget `gamma` runs out.

Because JSMA leaves most pixels untouched and makes strong changes to a few high-impact spots, its edits look like scattered bright or dark dots (salt-and-pepper noise) rather than faint texture across the image.

## How JSMA Works

Each iteration of JSMA runs three simple steps:

1. **Per-class gradients (the Jacobian)**: instead of computing one gradient of the loss, JSMA computes the [input gradient](/collections/ai-security/ai-gradient-evasion#the-gradient-with-respect-to-the-input) for **every output class**, giving a `classes × pixels` table that shows how brightening each pixel moves every class's raw score.
2. **Score each pixel (saliency map)**: when brightening pixels (`theta > 0`), a good pixel must do two things at once: raise the target class's score (`target help > 0`) and lower all other classes' scores combined (`other-class effect < 0`). Pixels that fail either check are skipped; the rest are ranked by multiplying the two numbers (`target help × |other effect|`). When darkening pixels (`theta < 0`), both signs flip.
3. **Edit and prune the search space**: JSMA edits the highest-scoring pixel by `theta`, clamps it to `0` to `1`, and removes any pixel that hits `1.0` (or `0.0`) from the **search space** so it is never picked again.

For example, when trying to brighten pixels (`theta > 0`):

| Pixel | Target help | Other-class effect | Useful? | Saliency score |
|---|---|---|---|---|
| `P1` | `+1.2` | `-1.5` | Yes | `1.2 × 1.5 = 1.80` (winner) |
| `P2` | `+1.6` | `-0.4` | Yes | `1.6 × 0.4 = 0.64` |
| `P3` | `+0.9` | `+0.5` | No (helps other classes too) | `0.00` (skipped) |
| `P4` | `-0.5` | `-1.4` | No (hurts target class) | `0.00` (skipped) |

### Single-pixel vs pairwise JSMA

- **Single-pixel JSMA**: checks one pixel at a time. Fast and simple, but stalls if no single pixel passes both checks on its own.
- **Pairwise JSMA**: checks pairs of pixels together by adding their effects. This succeeds more often when two complementary pixels pass the checks together even though neither passed alone. Because the number of pairs grows quickly with image size (`307k` pairs on 28×28 MNIST, `4.7M` on 32×32 color images), practical implementations filter down to the top `100` to `200` pixels before checking pairs.

![Two side-by-side panels. Left panel: increasing-pixel saliency map plotted on target class gradient alpha (horizontal) versus sum of other classes' gradients beta (vertical). Three quadrants are shaded light gray and labeled Rejected (score = 0). The bottom-right quadrant (alpha > 0, beta < 0) is shaded with orange contours for score = alpha * |beta|, plotting P1 at (1.2, -1.5) with score 1.80, P2 at (1.6, -0.4) with score 0.64, P3 at (0.9, 0.5) rejected because beta > 0, and P4 at (-0.5, -1.4) rejected because alpha < 0. Right panel: log-scale grouped bar chart comparing single-pixel candidates against pairwise candidates across four image sizes: 16x16 (256 vs 33k), 28x28 (784 vs 307k), 32x32x3 (3,072 vs 4.7M), and 64x64x3 (12,288 vs 75.5M).](/images/ai-jsma/saliency-map.svg)

### What you tune when running it

- **Step size (`theta`)**: how much each chosen pixel moves per step. `+1.0` flips straight to white in one step; `+0.2` or `+0.3` nudges gradually for lower L2 distortion; negative values darken pixels instead.
- **Pixel budget (`gamma`)**: max fraction of pixels allowed to change before stopping (for example `0.10` caps edits at 10% of the image).
- **Target class**: similar targets (like `4` to `9` on MNIST) flip in very few pixels; distant targets (like `0` to `1`) take more edits or hit `gamma`.

As with FGSM, DeepFool, and ElasticNet, put the model in [eval mode](/collections/ai-security/ai-neural-networks#train-and-eval-modes) and wrap normalized models in `NormalizedModel` from [Handling Normalized Inputs](/collections/ai-security/ai-fgsm#handling-normalized-inputs) so pixel clamping stays in `0` to `1`.

## Core Implementation

![A six-step loop across two rows. Top row in blue, left to right: 1 Current image starting at original (0..1) and stopping early if the target class already wins, 2 Per-class gradients running one backward pass per class to build the Jacobian table, 3 Saliency map keeping pixels that help the target and pull other classes down. Bottom row in orange, right to left: 4 Pick top pixel(s) choosing the highest score in the search space (one pixel or a pair), 5 Edit pixel(s) + clip adding step size theta and clamping values into 0..1, 6 Update search space dropping maxed-out pixels (at 1.0 or 0.0) and stopping at pixel budget gamma. An orange arrow loops from step 6 back to step 1 until the target wins or gamma is hit. A dashed footer notes that this targeted L0 attack leaves untouched pixels at exact 0 change, producing salt-and-pepper edits, and needs one backward pass per class on every step.](/images/ai-jsma/jsma-loop.svg)

Splitting the implementation into four short functions separates the Jacobian, single-pixel scoring, the attack loop, and pairwise scoring.

### Computing the Jacobian

`compute_jacobian` runs one forward pass on a single image of shape `(1, C, H, W)` and calls `backward(retain_graph=True)` once per class to build the `(num_classes, num_features)` table. As in [DeepFool](/collections/ai-security/ai-deepfool#finding-one-step-to-the-closest-class), clear `x.grad` before each class because `model.zero_grad()` clears only model weight gradients.

```python
import torch

def compute_jacobian(model, image):
    """Return the (num_classes, num_features) table of per-class pixel gradients."""
    x = image.detach().clone().requires_grad_(True)
    scores = model(x)[0]
    num_classes = scores.size(0)

    jacobian = torch.zeros((num_classes, x.numel()), device=image.device)
    for k in range(num_classes):
        model.zero_grad()
        if x.grad is not None:
            x.grad.zero_()
        scores[k].backward(retain_graph=(k < num_classes - 1))
        jacobian[k] = x.grad.detach().flatten()

    return jacobian, scores.detach()
```

### Single-pixel saliency map

`pick_best_pixel` computes `target_help` and `other_effect`, zeros out pixels that fail the sign checks or left the search space, and returns the winning pixel index (or `None` if no valid pixel remains).

```python
def pick_best_pixel(jacobian, target, search_space, increasing=True):
    """Return the highest-scoring pixel index for single-pixel JSMA, or None."""
    target_help = jacobian[target]
    other_effect = jacobian.sum(dim=0) - target_help

    if increasing:
        valid = (target_help > 0) & (other_effect < 0) & search_space
        scores = torch.where(valid, target_help * (-other_effect), torch.zeros_like(target_help))
    else:
        valid = (target_help < 0) & (other_effect > 0) & search_space
        scores = torch.where(valid, (-target_help) * other_effect, torch.zeros_like(target_help))

    best_score, best_idx = scores.max(dim=0)
    if best_score.item() <= 0.0:
        return None
    return int(best_idx.item())
```

### Single-pixel attack loop

`jsma_single_pixel` edits one pixel per step until the model predicts `target`, no valid pixel remains, or the edited pixel count hits `max_distortion`.

```python
def jsma_single_pixel(model, image, target, theta=1.0, max_distortion=0.10):
    """Run targeted single-pixel JSMA on one image of shape (1, C, H, W)."""
    model.eval()
    flat_img = image.detach().clone().flatten()
    orig_shape = image.shape
    max_pixels = int(max_distortion * flat_img.numel())
    increasing = theta > 0

    search_space = (flat_img < 1.0) if increasing else (flat_img > 0.0)
    modified = torch.zeros_like(search_space)
    steps = 0

    while modified.sum().item() < max_pixels and search_space.any():
        jacobian, scores = compute_jacobian(model, flat_img.view(orig_shape))
        if int(scores.argmax().item()) == target:
            break

        idx = pick_best_pixel(jacobian, target, search_space, increasing)
        if idx is None:
            break

        flat_img[idx] = torch.clamp(flat_img[idx] + theta, 0.0, 1.0)
        modified[idx] = True
        if (increasing and flat_img[idx] >= 1.0) or (not increasing and flat_img[idx] <= 0.0):
            search_space[idx] = False
        steps += 1

    adv = flat_img.view(orig_shape).detach()
    with torch.no_grad():
        pred = int(model(adv)[0].argmax().item())
    return adv, pred == target, int(modified.sum().item()), steps
```

### Pairwise saliency map

To keep pairwise JSMA fast, `pick_best_pair` narrows the search space to the top `top_k` pixels first, adds every pair's target help and other-class effect in a grid, masks out self-pairs (`p == q`), and returns the winning pair `(p, q)`.

```python
def pick_best_pair(jacobian, target, search_space, increasing=True, top_k=120):
    """Return the highest-scoring pixel pair (p, q) from the top_k candidates."""
    target_help = jacobian[target]
    other_effect = jacobian.sum(dim=0) - target_help

    avail = torch.nonzero(search_space, as_tuple=False).flatten()
    if avail.numel() < 2:
        return None

    # Keep only the top_k most promising pixels so pairwise checks stay fast
    rank_score = (target_help[avail] - other_effect[avail]) if increasing else (other_effect[avail] - target_help[avail])
    k = min(top_k, avail.numel())
    cand = avail[torch.topk(rank_score, k=k).indices]

    pair_help = target_help[cand].unsqueeze(1) + target_help[cand].unsqueeze(0)
    pair_other = other_effect[cand].unsqueeze(1) + other_effect[cand].unsqueeze(0)
    not_same = ~torch.eye(k, dtype=torch.bool, device=jacobian.device)

    if increasing:
        valid = (pair_help > 0) & (pair_other < 0) & not_same
        scores = torch.where(valid, pair_help * (-pair_other), torch.zeros_like(pair_help))
    else:
        valid = (pair_help < 0) & (pair_other > 0) & not_same
        scores = torch.where(valid, (-pair_help) * pair_other, torch.zeros_like(pair_help))

    best_flat = int(scores.argmax().item())
    if scores.flatten()[best_flat].item() <= 0.0:
        return None

    row, col = divmod(best_flat, k)
    return int(cand[row].item()), int(cand[col].item())
```

To build `jsma_pairwise`, swap `pick_best_pixel` for `pick_best_pair` in the attack loop, apply `theta` and `0` to `1` clamping to both `p` and `q`, mark both in `modified`, and remove either from `search_space` once it hits `1.0` (or `0.0` when darkening).

> **Watch out:** Computing the Jacobian takes `num_classes` backward passes on every step. On 10-class MNIST, 30 steps take 300 backward passes per image; on 1,000-class ImageNet, 30 steps take 30,000 backward passes for one image, making JSMA impractical compared to [ElasticNet (EAD)](/collections/ai-security/ai-elasticnet).

## Evaluating Single-Pixel vs Pairwise JSMA

Because each image stops after a different number of edits, evaluate JSMA image by image on cleanly correct test samples, pick a target class (such as `(true_label + 1) % num_classes`), and record ASR, L0 pixel count, L2, L∞, step count, and runtime:

```python
import time
import numpy as np

def evaluate_jsma(model, loader, attack_fn, num_classes=10, max_samples=100,
                  theta=1.0, max_distortion=0.10, device="cpu"):
    """Evaluate a JSMA function across cleanly correct test samples."""
    model.eval()
    records = []

    for images, labels in loader:
        images, labels = images.to(device), labels.to(device)
        with torch.no_grad():
            preds = model(images).argmax(dim=1)

        for i in range(images.size(0)):
            if len(records) >= max_samples:
                return records

            true_lbl = int(labels[i].item())
            if int(preds[i].item()) != true_lbl:
                continue

            img = images[i : i + 1]
            target = (true_lbl + 1) % num_classes

            t0 = time.perf_counter()
            adv, ok, l0, steps = attack_fn(
                model, img, target, theta=theta, max_distortion=max_distortion
            )
            elapsed = time.perf_counter() - t0

            diff = (adv - img).detach().cpu().numpy().ravel()
            records.append({
                "success": ok,
                "l0": l0,
                "l0_pct": 100.0 * l0 / diff.size,
                "l2": float(np.linalg.norm(diff, ord=2)),
                "linf": float(np.linalg.norm(diff, ord=np.inf)),
                "steps": steps,
                "seconds": elapsed,
            })

    return records
```

### Single-pixel vs pairwise trade-offs

| | Single-Pixel JSMA | Pairwise JSMA | ElasticNet (EAD) |
|---|---|---|---|
| Edits per step | 1 pixel | 2 pixels | All pixels, shrunk by soft thresholding |
| Recovers when no single pixel passes both checks | No (stops early) | Yes (combines two pixels) | Yes (optimizes all pixels together) |
| Typical ASR on MNIST (`gamma = 0.10` to `0.15`) | High, with more early stalls on hard targets | Higher ASR, fewer early stalls | Highest ASR on both MNIST and larger datasets |
| Typical L0 (% pixels changed) | Very low (often 2% to 6% on MNIST) | Very low (similar L0, half as many steps) | Low when `beta` is tuned, usually slightly higher L0 |
| Cost per step | Scans every pixel once | Scans pairs (fast only with top-K filtering) | One backward pass per step |

When plotting JSMA results, show the original image, the adversarial image, and a binary mask of changed pixels (`|adv - original| > 1e-4`). On handwritten digits, JSMA places bright dots right where a few pixels bridge a gap or close a loop (such as turning a `1` into a `7` or a `3` into an `8`).

## Remediation

JSMA exploits models whose predictions can be flipped by extreme changes to a small handful of high-saliency features. Defenses focus on reducing single-feature sensitivity, filtering isolated spikes, and restricting gradient access.

- **Use adversarial training with sparse L0 and L1 examples**: standard L∞ or L2 [Adversarial Training](/collections/ai-security/ai-adversarial-training) leaves models vulnerable to large changes on a few pixels. Including sparse perturbations during training forces the model to spread evidence across more features.
- **Apply spatial smoothing or feature squeezing on image inputs**: median filters replace isolated bright or dark salt-and-pepper pixels with the local neighborhood median, removing many JSMA edits before classification. Always test filters against adaptive attackers who account for the preprocessing step.
- **Use randomized ablation for certified L0 bounds**: masking random subsets of input pixels and taking a majority vote across many masked copies gives a certified L0 guarantee, since a small number of edited pixels are rarely present in most subsets.
- **Limit model weights and score outputs**: keep weights private, return only the top predicted label instead of raw scores or full probability lists on public APIs, and rate-limit repeated queries to slow down copying the model (see [Model Reverse Engineering](/collections/ai-security/ai-model-reverse-engineering#remediation)).
