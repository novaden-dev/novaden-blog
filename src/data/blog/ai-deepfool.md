---
title: "DeepFool"
slug: ai-deepfool
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-07T00:00:00+03:00
description: "How DeepFool finds the smallest L2 change that flips a classifier's prediction by stepping toward the closest competing class, implementing it in PyTorch, measuring the results, and defending models against it."
---

## Introduction

DeepFool, introduced by Moosavi-Dezfooli, Fawzi and Frossard (2016), is an iterative, untargeted gradient-based evasion attack that looks for the smallest overall pixel change (measured by L2 distance, the straight-line size of the change across all pixels) needed to flip a classifier's prediction.

[FGSM and I-FGSM](/collections/ai-security/ai-fgsm) start with a fixed per-pixel limit (`ε`) and test whether changing every pixel up to that limit breaks the model. DeepFool takes no limit up front. Instead, it estimates how far the image sits from the nearest [decision boundary](/collections/ai-security/ai-logistic-regression#the-decision-boundary), nudges the pixels just across it, and repeats until the predicted label changes. Because it stops as soon as the label flips, the change is usually much smaller than a fixed-budget attack, and the average change needed across a test set shows how close a model's boundaries sit to real inputs.

For a side-by-side diagram of how FGSM and DeepFool move on a curved boundary, see [FGSM and DeepFool](/collections/ai-security/ai-gradient-evasion#fgsm-and-deepfool).

## How DeepFool Works

When you pass a photo of a `cat` into a neural network, the model gives every class a raw score (before softmax turns scores into percentages) and picks the highest one:

- `cat`: `5.0` (winner)
- `fox`: `4.1`
- `dog`: `3.8`
- `car`: `1.0`

To make the model predict `dog` instead, `dog`'s score has to catch up to `cat`'s. Right now `dog` is `1.2` points behind (`5.0 - 3.8`).

For each competing class, DeepFool checks two things:

1. **Which pixel changes help it catch up?** The [input gradient](/collections/ai-security/ai-gradient-evasion#the-gradient-with-respect-to-the-input) for `dog` shows which pixel tweaks raise `dog`'s score, and the gradient for `cat` shows which tweaks raise `cat`'s score. Subtracting them (`dog's gradient - cat's gradient`) gives the pixel direction that pushes `dog` up and `cat` down at the same time.
2. **How big a pixel change is needed?** The L2 length (straight-line size) of that direction tells you how fast the score gap shrinks for each `1.0` unit you change the image. Call that the **closing speed**. Dividing how many points behind a class sits by its closing speed gives the estimated distance to its boundary:

```text
estimated distance = points behind ÷ closing speed
```

Comparing all three competing classes against `cat` (score `5.0`):

| Competing class | Raw score | Points behind `cat` | Closing speed | Estimated distance |
|---|---|---|---|---|
| `dog` | `3.8` | `1.2` | `2.0` | `1.2 ÷ 2.0 = 0.60` |
| `fox` | `4.1` | `0.9` | `1.0` | `0.9 ÷ 1.0 = 0.90` |
| `car` | `1.0` | `4.0` | `4.0` | `4.0 ÷ 4.0 = 1.00` |

Even though `fox` has a higher score than `dog` (`4.1` vs `3.8`), `dog` is closer (`0.60` vs `0.90`) because pixel changes close the gap to `dog` twice as fast.

To take the step toward `dog`, DeepFool scales `dog`'s direction down to length `1.0` (keeping only the direction, not the speed), multiplies it by `0.60`, adds that change to the image, and runs the model again.

Because neural network boundaries curve, the closing speed shifts as pixels move, so one step often stops slightly short of flipping the label. DeepFool adds each step onto the running total change (`r_tot`), recalculates scores and gradients at the new image, and repeats until the predicted class changes.

![Two panels on a plane of changes to pixel 1 and pixel 2 around an input in class A. Left panel, pick the closest linearized boundary: three straight boundary lines separate class A from competing classes B, C, and D, with dashed perpendicular arrows to class C at distance 0.96 and class D at distance 1.05, and a solid orange arrow to the closest boundary class B at distance 0.62. Right panel, follow a curved boundary and overshoot: a dashed straight-line approximation at the input, step 1 in orange landing short of the curved black boundary, step 2 bending up-right to meet the curve, and a blue overshoot arrow pushing the final point cleanly into class B.](/images/ai-deepfool/multiclass-boundaries.svg)

### Overshoot and raw scores

- **Overshoot**: stopping right where two scores tie leaves the image in a spot where rounding or clamping pixels to `0` to `1` can keep the original class. DeepFool multiplies the total change by `1 + overshoot` (commonly `1.02`, a 2% extra push) so the final image sits clearly on the other side of the boundary.
- **Raw scores instead of softmax**: DeepFool reads the model's raw scores before softmax (often called logits). Softmax squashes confident scores close to `0` and `1`, where gradients turn nearly flat and throw off the distance estimate.

As with FGSM, put the model in [eval mode](/collections/ai-security/ai-neural-networks#train-and-eval-modes) and wrap normalized models in `NormalizedModel` from [Handling Normalized Inputs](/collections/ai-security/ai-fgsm#handling-normalized-inputs) so input tensors and `0` to `1` pixel clamping stay in pixel space.

## Core Implementation

In PyTorch, DeepFool works on one image tensor of shape `(1, C, H, W)` with pixel values from `0` to `1`. On models with many classes (such as ImageNet with 1,000 classes), sorting classes once at the start and checking only the top `num_classes` (for example 10) keeps each step fast, because very low-scoring classes are rarely the closest boundary.

![A seven-step loop across two rows. Top row in blue, left to right: 1 Current image in 0 to 1 tracking total shift r_tot, 2 Raw logits from the model in eval mode taking the top K competing classes, 3 Score and grad gaps computing f_k minus f_orig and grad_k minus grad_orig for each competitor k, 4 Closest boundary computing distance as absolute gap divided by L2 length of grad and picking the smallest. Bottom row in orange, right to left: 5 Perpendicular step moving straight to that line and adding r_i into r_tot, 6 Overshoot and clip scaling by 1 plus 0.02 times r_tot and clamping pixels back into 0 to 1, 7 Check prediction running the model on the new image and looping back if still the original class. An orange arrow loops from step 7 back to step 1 until the label flips or max_iter is reached. A dashed footer notes that no fixed budget epsilon is given up front and DeepFool reports the L2 distance it needed.](/images/ai-deepfool/deepfool-loop.svg)

Splitting the code into two short functions separates the geometry from the loop: one function finds a single step toward the closest competing class, and a second function repeats that step until the label flips.

### Finding one step to the closest class

`closest_boundary_step` runs the model once on the current image, compares the original class against each competing class using `points_behind / closing_speed`, and returns the step toward the closest one.

Because this function calls `backward()` once per class on the same forward pass, handle two PyTorch defaults explicitly:

- **`retain_graph=True`**: by default, PyTorch clears its gradient workspace after one `backward()` call. Keeping it alive lets the loop compute gradients for every class without re-running `model(x)`.
- **`x.grad.zero_()`**: `model.zero_grad()` clears gradients on the model's weights, not on the input image `x`. Zeroing `x.grad` before each class prevents gradients from different classes from adding together.

```python
import torch

def closest_boundary_step(model, image, orig_label, competitors):
    """Return the shortest L2 step toward the closest competing class."""
    x = image.detach().clone().requires_grad_(True)
    scores = model(x)[0]

    # Gradient of the original winning class with respect to the pixels
    model.zero_grad()
    scores[orig_label].backward(retain_graph=True)
    grad_orig = x.grad.detach().clone()

    min_dist = float("inf")
    best_dir = None
    best_speed = None

    for k in competitors:
        model.zero_grad()
        x.grad.zero_()
        scores[k].backward(retain_graph=True)
        grad_k = x.grad.detach().clone()

        direction = grad_k - grad_orig
        points_behind = abs((scores[orig_label] - scores[k]).item())
        closing_speed = torch.norm(direction.flatten(), p=2).item()

        if closing_speed == 0.0:
            continue

        dist = points_behind / (closing_speed + 1e-8)
        if dist < min_dist:
            min_dist = dist
            best_dir = direction
            best_speed = closing_speed

    if best_dir is None:
        return None

    # Scale best_dir to length 1, then multiply by distance (1e-4 avoids stalling)
    unit_dir = best_dir / (best_speed + 1e-8)
    return (min_dist + 1e-4) * unit_dir
```

### Repeating until the label flips

`deepfool_attack` picks the top competing classes once from the original image, calls `closest_boundary_step` in a loop, adds each step into the running total `r_tot`, applies the overshoot, and clamps pixels back into `0` to `1`.

Because clamping trims any change pushed past pure black (`0.0`) or pure white (`1.0`), the function returns `actual_r = pert_image - orig` so later measurements reflect the real change applied to the image.

```python
def deepfool_attack(model, image, num_classes=10, overshoot=0.02, max_iter=50):
    """Find a minimal L2 change that flips the model's prediction."""
    model.eval()
    orig = image.detach().clone()

    # Rank classes once and check only the top num_classes competitors
    with torch.no_grad():
        ranked = torch.argsort(model(orig)[0], descending=True)
        classes = ranked[:num_classes].tolist()
        orig_label = classes[0]
        competitors = classes[1:]

    pert_image = orig.clone()
    r_tot = torch.zeros_like(orig)
    cur_label = orig_label
    step_count = 0

    while cur_label == orig_label and step_count < max_iter:
        r_i = closest_boundary_step(model, pert_image, orig_label, competitors)
        if r_i is None:
            break

        r_tot = r_tot + r_i
        # Apply overshoot so the image sits past the boundary, then clamp to [0, 1]
        pert_image = torch.clamp(orig + (1.0 + overshoot) * r_tot, 0.0, 1.0).detach()

        with torch.no_grad():
            cur_label = int(model(pert_image)[0].argmax().item())
        step_count += 1

    # Measure the actual change after pixel clamping
    actual_r = pert_image - orig
    return pert_image, actual_r, orig_label, cur_label, step_count
```

> **Watch out:** DeepFool needs one backward pass per checked class on every step. On a 10-class dataset like MNIST or CIFAR-10, 5 steps take up to 50 backward passes for one image, compared to 1 backward pass for FGSM.

## Running Across a Dataset

Unlike FGSM and I-FGSM, DeepFool does not run cleanly across a whole batch in lockstep. Different images start in different classes, head toward different neighbors, and flip after different numbers of steps (one image may flip in 2 steps while another takes 25).

To evaluate DeepFool across a dataset, loop image by image over a `DataLoader`, skip samples the model already got wrong cleanly (so existing mistakes do not count as attack successes), and record metrics for each image:

```python
import numpy as np

def run_deepfool_dataset(model, loader, max_samples=200, num_classes=10,
                         overshoot=0.02, max_iter=50, device="cpu"):
    """Run DeepFool across cleanly correct test samples and collect metrics."""
    model.eval()
    results = []

    for images, labels in loader:
        images, labels = images.to(device), labels.to(device)
        with torch.no_grad():
            clean_preds = model(images).argmax(dim=1)

        for i in range(images.size(0)):
            if len(results) >= max_samples:
                return results

            true_label = int(labels[i].item())
            if int(clean_preds[i].item()) != true_label:
                continue  # Only attack samples the model got right cleanly

            img = images[i : i + 1]
            adv, pert, orig_lbl, adv_lbl, iters = deepfool_attack(
                model, img, num_classes=num_classes,
                overshoot=overshoot, max_iter=max_iter,
            )

            p_flat = pert.detach().cpu().numpy().ravel()
            x_flat = img.detach().cpu().numpy().ravel()
            l2 = float(np.linalg.norm(p_flat, ord=2))
            linf = float(np.linalg.norm(p_flat, ord=np.inf))
            img_l2 = float(np.linalg.norm(x_flat, ord=2))

            results.append({
                "true_label": orig_lbl,
                "adv_label": adv_lbl,
                "success": adv_lbl != orig_lbl,
                "iters": iters,
                "l2": l2,
                "rel_l2": l2 / (img_l2 + 1e-8),
                "linf": linf,
            })

    return results
```

Because each image runs on its own, testing a fixed random subset (such as 200 to 1,000 cleanly correct images) gives stable numbers in seconds on a GPU without waiting for tens of thousands of samples.

## Measuring the Results

Because DeepFool has no fixed `ε`, accuracy at a single budget does not summarize its results. Evaluation checks how often the label flips and how large the changes had to be:

- **Attack Success Rate (ASR)**: the share of cleanly correct images whose predicted label flipped within `max_iter`. On undefended image classifiers, DeepFool typically reaches 95% to 100% ASR within a few steps.
- **Mean and median L2 change**: the average and middle L2 distances across successful attacks. Reporting both prevents a few unusually hard images from hiding how small typical changes are.
- **Relative L2 change (`ρ_adv`)**: the average of `L2(change) ÷ L2(original image)` across tested images, written `ρ_adv` in the DeepFool paper. Dividing by the image's own L2 size lets you compare models across datasets with different resolutions and brightness (such as 28×28 grayscale MNIST versus 224×224 color ImageNet).
- **Largest single-pixel change (L∞) and step count**: checking `max(|change|)` alongside L2 shows whether the change stayed spread evenly across the image or concentrated in a few pixels. If many samples hit `max_iter`, the loop is stopping before crossing the boundary.
- **Confusion pairs**: counting `(original label -> flipped label)` transitions shows which classes sit close together. On MNIST, similar digits such as `4` and `9` or `3` and `8` flip with much smaller changes than `0` and `1`.

```python
from collections import Counter

def summarize_deepfool(results):
    succeeded = [r for r in results if r["success"]]
    asr = 100.0 * len(succeeded) / len(results) if results else 0.0
    l2s = [r["l2"] for r in succeeded]
    rel_l2s = [r["rel_l2"] for r in succeeded]
    linfs = [r["linf"] for r in succeeded]
    iters = [r["iters"] for r in succeeded]
    top_pairs = Counter((r["true_label"], r["adv_label"]) for r in succeeded).most_common(5)

    return {
        "tested": len(results),
        "asr_pct": round(asr, 2),
        "mean_l2": round(float(np.mean(l2s)), 4) if l2s else 0.0,
        "median_l2": round(float(np.median(l2s)), 4) if l2s else 0.0,
        "mean_rel_l2": round(float(np.mean(rel_l2s)), 4) if rel_l2s else 0.0,
        "mean_linf": round(float(np.mean(linfs)), 4) if linfs else 0.0,
        "mean_iters": round(float(np.mean(iters)), 2) if iters else 0.0,
        "top_confusion_pairs": top_pairs,
    }
```

### Comparing FGSM, I-FGSM, and DeepFool

| | FGSM | I-FGSM | DeepFool |
|---|---|---|---|
| Goal | Break classifier within fixed `ε` | Break classifier within fixed `ε` on curved boundaries | Find the smallest change that flips the label |
| Norm optimized | L∞ | L∞ | L2 |
| Budget required up front | Yes (`ε`) | Yes (`ε`, `α`, `T`) | No (reports distance needed) |
| Targeted mode | Yes | Yes | No (untargeted; picks nearest class) |
| Backward passes per image | 1 | `T` (often 10 to 40) | `steps × num_classes` |
| Typical use | Fast sanity check | Strong fixed-budget attack and defense testing | Measuring L2 margin and smallest flip distance |

## Remediation

DeepFool works whenever a model's decision boundaries sit close to real inputs in L2 distance and an attacker can compute gradients through the model. Defenses push those boundaries farther away and check that they actually moved rather than just hiding gradients.

- **Use multi-step adversarial training with L2 attacks**: training on adversarial examples pushes decision boundaries farther from real inputs (see [Adversarial Training](/collections/ai-security/ai-adversarial-training)). Training only against L∞ attacks can still leave short L2 paths open, so include L2 multi-step attacks when L2 evasion is in scope.
- **Apply randomized smoothing for certified L2 bounds**: adding random Gaussian noise to many copies of an input and taking the majority vote gives a calculated L2 radius around each input inside which no change can flip the label (see [Gradient-Based Evasion Attacks](/collections/ai-security/ai-gradient-evasion#remediation)).
- **Track `ρ_adv` before and after hardening**: measure DeepFool's average relative L2 change across model versions to verify that boundaries genuinely moved farther away rather than relying on preprocessing that breaks gradients without moving the boundary.
- **Limit model and score exposure**: keep model weights private where possible, return only the predicted label instead of raw scores or full probability lists on public APIs, and rate-limit repeated queries to slow down copying the model (see [Model Reverse Engineering](/collections/ai-security/ai-model-reverse-engineering#remediation)).
