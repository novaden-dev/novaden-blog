---
title: "FGSM and Iterative Gradient Attacks"
slug: ai-fgsm
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-05T00:00:00+03:00
description: "How FGSM turns a pixel gradient into a single L∞ perturbation, handling normalized images cleanly, targeted FGSM, multi-step iterative FGSM (I-FGSM) and its trade-offs, and measuring adversarial accuracy and attack success rate."
---

## Introduction

The Fast Gradient Sign Method (FGSM), introduced by Goodfellow, Shlens and Szegedy (2014), is a single-step gradient-based evasion attack. It takes the L∞ step from [Gradient-Based Evasion Attacks](/collections/ai-security/ai-gradient-evasion#taking-the-largest-step-within-a-budget) once: compute the gradient of the loss for every pixel, keep only each pixel's sign, and push every pixel by the full budget `ε` (epsilon, written `eps` in code) in that direction.

Because it needs only one forward pass and one backward pass, FGSM is fast enough to run across an entire test set or inside a training loop. Its main limit is that a single straight step assumes the loss keeps rising in the same direction all the way to `ε`. Taking several smaller steps and recomputing the gradient after each one produces **Iterative FGSM (I-FGSM)**, which follows curved boundaries and succeeds far more often, especially on targeted attacks.

## How FGSM Works

For an image with pixel values in `0` to `1` and an L∞ budget `ε`, an untargeted FGSM attack updates every pixel in one line:

```text
adversarial = clip(original + ε × sign(gradient), 0, 1)
```

`sign(gradient)` replaces every positive gradient value with `+1`, every negative value with `-1`, and `0` with `0`. Every pixel then moves by `+ε` or `-ε`, regardless of whether its gradient was tiny or huge.

Take four pixels from a grayscale image with a budget of `ε = 0.10`:

| Pixel | Original value | Gradient | Sign | `original + 0.10 × sign` | Clipped to `0` to `1` |
|---|---|---|---|---|---|
| 1 | 0.00 | -0.40 | -1 | 0.00 - 0.10 = -0.10 | 0.00 |
| 2 | 0.20 | +0.02 | +1 | 0.20 + 0.10 = 0.30 | 0.30 |
| 3 | 0.85 | -1.50 | -1 | 0.85 - 0.10 = 0.75 | 0.75 |
| 4 | 0.95 | +0.60 | +1 | 0.95 + 0.10 = 1.05 | 1.00 |

- **Sign ignores gradient size**: pixel 2 had a tiny gradient (`+0.02`) and pixel 3 had a gradient 75 times larger (`-1.50`), yet both moved by the full `0.10`. That spends the full L∞ budget on every pixel and keeps the step size independent of how large or small a model's gradients happen to be.
- **Clipping keeps pixels valid**: pixel 1 fell below `0` (`-0.10`) and pixel 4 rose above `1` (`1.05`). Clipping clamps both back into `0` to `1`, so the actual change on those pixels is smaller than `ε` (`0.00` and `+0.05`).

## Core Implementation

In PyTorch, the attack works on a whole batch of images at once, assuming the input tensor already has pixel values in `0` to `1`:

```python
import torch
import torch.nn.functional as F

def fgsm_attack(model, images, labels, eps):
    model.eval()
    x = images.detach().clone().requires_grad_(True)
    loss = F.cross_entropy(model(x), labels)
    model.zero_grad()
    loss.backward()

    # Move every pixel by eps in the direction of its gradient sign, then clamp to [0, 1]
    adv = x + eps * x.grad.sign()
    return torch.clamp(adv, 0.0, 1.0).detach()
```

`detach()` on the returned tensor disconnects it from the gradient history so later evaluation or plotting does not keep the saved operations PyTorch uses for backpropagation in memory. Calling `fgsm_attack` with `eps=0` leaves the images unchanged, which gives a quick sanity check that the pipeline matches clean accuracy before testing larger budgets.

## Handling Normalized Inputs

Many pretrained image classifiers do not take raw `0` to `1` pixels directly. Their preprocessing subtracts a per-channel mean and divides by a per-channel standard deviation (see [Preparing Images for a Pretrained Network](/collections/ai-security/ai-cnns#preparing-images-for-a-pretrained-network) and [Standardization](/collections/ai-security/ai-datasets#standardization)). ImageNet models use means `(0.485, 0.456, 0.406)` and standard deviations `(0.229, 0.224, 0.225)` for red, green and blue.

Because `std` is positive, normalizing changes the size of the gradient without flipping its sign, so `sign(grad)` is unchanged. Running `fgsm_attack` without accounting for normalization still breaks the attack in three ways. On the red channel (`mean = 0.485`, `std = 0.229`):

- **Unscaled `eps` lowers the success rate**: adding `eps = 0.03` directly to a normalized tensor changes actual pixel brightness by only `0.03 × 0.229 = 0.0069`, more than four times smaller than intended (and slightly different on green at `0.224` and blue at `0.225`). Because the real perturbation is a fraction of the stated budget, far fewer images cross the decision boundary.
- **Pixel bounds move**: black (`0.0`) becomes `(0.0 - 0.485) / 0.229 = -2.12`, and white (`1.0`) becomes `(1.0 - 0.485) / 0.229 = 2.25`. Running `torch.clamp(adv, 0.0, 1.0)` on a normalized tensor wipes out every red value below `0.485` and above `0.485 + 0.229 = 0.714`, corrupting the image.
- **Skipping normalization breaks the model**: feeding raw `0` to `1` images into a model trained on normalized inputs puts every input in the wrong range, dropping clean accuracy and producing gradients that do not match how the model runs on real inputs.

Keeping images in `0` to `1` inside the data loader and putting normalization inside a small wrapper around the model avoids all three problems:

```python
import torch
import torch.nn as nn

class NormalizedModel(nn.Module):
    def __init__(self, model, mean, std):
        super().__init__()
        self.model = model
        # Shape (1, 3, 1, 1) applies one mean and std per color channel across every image and pixel
        self.register_buffer("mean", torch.tensor(mean).view(1, -1, 1, 1))
        self.register_buffer("std", torch.tensor(std).view(1, -1, 1, 1))

    def forward(self, x):
        return self.model((x - self.mean) / self.std)
```

`register_buffer` moves `mean` and `std` to the GPU automatically when `.to(device)` is called on the wrapper. Passing `NormalizedModel(model, mean, std)` into `fgsm_attack` lets PyTorch backpropagate right through the subtraction and division: `x` stays in `0` to `1`, `eps` stays in pixel units, `torch.clamp(adv, 0.0, 1.0)` stays exact, and the returned adversarial image can be saved or displayed directly without denormalizing.

If the data loader already outputs normalized tensors and cannot be changed, scale `eps` by `1 / std` per channel (so a `0.03` pixel budget becomes `0.03 / 0.229 = 0.131` on the red channel), clamp each channel between `(0 - mean) / std` and `(1 - mean) / std`, and denormalize (`x * std + mean`) before saving or viewing the image.

## Targeted FGSM

Untargeted FGSM raises the loss of the true label so the prediction moves to any other class. Targeted FGSM flips both the label and the direction of the step:

- Compute `F.cross_entropy(model(x), target_labels)` using the attacker's chosen class instead of the true label.
- **Subtract** `eps * x.grad.sign()` instead of adding it, lowering the target class's loss so its probability rises.

```python
def fgsm_targeted(model, images, target_labels, eps):
    model.eval()
    x = images.detach().clone().requires_grad_(True)
    loss = F.cross_entropy(model(x), target_labels)
    model.zero_grad()
    loss.backward()

    # Subtract to lower the loss of the chosen target class
    adv = x - eps * x.grad.sign()
    return torch.clamp(adv, 0.0, 1.0).detach()
```

Single-step targeted FGSM succeeds much less often than untargeted FGSM. Pushing an image out of its current class only needs to cross any nearby decision boundary, while landing inside one chosen class's region in a single straight step rarely lines up. Multi-step attacks handle targeted evasion much more reliably.

## Iterative FGSM (I-FGSM)

Single-step FGSM measures the slope of the loss once at the original image and jumps straight to the edge of the `ε` box. When the decision boundary curves, that initial slope can point past or away from the wrong-class region.

Iterative FGSM, introduced as the Basic Iterative Method (BIM) by Kurakin, Goodfellow and Bengio (2016), replaces the single jump of size `ε` with `T` smaller steps of size `α` (alpha), recomputing the gradient at every step:

![Two panels on a plane of changes to pixel 1 and pixel 2 inside a dashed ε = 1 square, with a curved wrong-class region on the lower right. Left panel, FGSM: one orange arrow goes straight from the origin to the top right corner (1, 1), still in the correct class. Right panel, I-FGSM with α = 0.35: step 1 goes to (0.35, 0.35), step 2 turns down-right to (0.70, 0), and step 3 lands at (1, -0.35) inside the wrong class.](/images/ai-fgsm/fgsm-vs-ifgsm.svg)

At the origin `(0, 0)`, the initial loss gradient is `(0.87, 0.23)`, so both components are positive. Single-step FGSM jumps straight to `(1, 1)` and stays in the correct class. With step size `α = 0.35`, I-FGSM takes the same first step to `(0.35, 0.35)`, then recomputes the gradient there (`(0.32, -0.65)`, where pixel 2 flips negative). Step 2 turns down-right to `(0.70, 0.00)`. Step 3 moves to `(1.05, -0.35)`, which clips back to `(1.00, -0.35)` on the edge of the `ε = 1` box, landing inside the wrong class.

### The loop and the two clips

After every small step, I-FGSM applies two separate clips: first to keep the total perturbation inside the L∞ budget around the **original** image, and second to keep every pixel inside the valid `0` to `1` image range:

![A seven-step loop across two rows. Top row in blue, left to right: 1 Current image in 0 to 1, 2 Normalize inside the model call, 3 Model in eval mode plus Loss against true or chosen label, 4 Pixel gradient keeping only the sign +1 or -1. Bottom row in orange, right to left: 5 Small step alpha (+alpha times sign for untargeted, -alpha times sign for targeted), 6 Clip to budget keeping each pixel inside original minus epsilon to original plus epsilon, 7 Clip to valid image clamping every pixel back into 0 to 1. An orange arrow loops from step 7 back into step 1 for T steps. A dashed footer notes that single-step FGSM is the same path with T = 1 and alpha = epsilon, skipping step 6 and the loop.](/images/ai-fgsm/ifgsm-loop.svg)

In PyTorch, one function handles both untargeted and targeted I-FGSM (wrapping the model with `NormalizedModel` when the classifier expects normalized inputs):

```python
def ifgsm_attack(model, images, labels, eps, alpha, steps, targeted=False):
    model.eval()
    orig = images.detach()
    adv = orig.clone()

    for _ in range(steps):
        adv.requires_grad_(True)
        loss = F.cross_entropy(model(adv), labels)
        model.zero_grad()
        loss.backward()

        step = alpha * adv.grad.sign()
        adv = adv - step if targeted else adv + step

        # Project total change back inside [-eps, +eps] around the original image
        delta = torch.clamp(adv - orig, -eps, eps)
        # Keep every pixel inside the valid 0 to 1 range, then drop old graph
        adv = torch.clamp(orig + delta, 0.0, 1.0).detach()

    return adv
```

Common step sizes are `alpha = eps / steps` (so `T` steps can just reach the edge of the box) or slightly larger, such as `alpha = 2 * eps / steps` over 10 to 40 steps, so pixels that change direction mid-way can still reach the full budget.

Adding one line before the loop to start `adv` at a random point inside `[orig - eps, orig + eps]` turns I-FGSM into **PGD (Projected Gradient Descent)**, introduced by Madry et al. (2017). The random start helps escape flat spots around the original image and lets an attacker run several restarts from different starting points.

### FGSM vs. I-FGSM

| | FGSM | I-FGSM |
|---|---|---|
| Passes per batch | 1 forward, 1 backward | `T` forward, `T` backward (often 10 to 40) |
| Untargeted success at fixed `ε` | Lower when the boundary curves | Higher, and often succeeds at smaller `ε` |
| Targeted success | Low in one straight step | High, since steps steer into the target region |
| Transferability to other models | Often higher | Often lower |

I-FGSM finds a tight path tailored to the exact bends of the model it is attacking, so its perturbations can overfit to that one model's decision surface and fail on a different architecture trained for the same task (Kurakin et al., 2016). Single-step FGSM moves broadly in the main direction of the gradient, which tends to cross the boundaries of other models too.

## Measuring an Attack

Measuring a gradient attack requires comparing the model on clean inputs and adversarial inputs across a range of budgets `ε`:

- **Clean accuracy**: accuracy on the unperturbed test set (`ε = 0`). This is the baseline.
- **Adversarial accuracy**: accuracy on the perturbed test set at each `ε`. Plotting or tabulating adversarial accuracy across several budgets (for example `ε = 0, 0.05, 0.1, 0.2, 0.3` on MNIST) shows how quickly performance collapses as the allowed change grows.
- **Attack Success Rate (ASR)**: the share of **cleanly correct** test inputs that the attack flips to a wrong class (untargeted) or to the chosen target class (targeted).

ASR only counts inputs the model classified correctly before the attack. If a model already gets 40% of clean images wrong, counting those pre-existing mistakes would make even `ε = 0` look like a 40% attack success rate.

```python
def evaluate_attack(model, loader, attack_fn, eps, device="cpu"):
    model.eval()
    total, clean_ok, adv_ok, flipped = 0, 0, 0, 0

    for images, labels in loader:
        images, labels = images.to(device), labels.to(device)
        with torch.no_grad():
            clean_preds = model(images).argmax(dim=1)

        adv_images = attack_fn(model, images, labels, eps)
        with torch.no_grad():
            adv_preds = model(adv_images).argmax(dim=1)

        was_right = clean_preds == labels
        total += labels.size(0)
        clean_ok += was_right.sum().item()
        adv_ok += (adv_preds == labels).sum().item()
        # Count only inputs the model got right before the attack
        flipped += (was_right & (adv_preds != labels)).sum().item()

    clean_acc = 100.0 * clean_ok / total
    adv_acc = 100.0 * adv_ok / total
    asr = 100.0 * flipped / clean_ok if clean_ok else 0.0
    return clean_acc, adv_acc, asr
```

In addition to accuracy and ASR, two checks show how strong and how visible the attack is:

- **Confidence shift**: check the [softmax](/collections/ai-security/ai-math#base-e-growth-and-probabilities) probability the model assigns to its wrong prediction alongside the predicted label. A model pushed from 95% correct to 51% wrong barely crossed the boundary, while 99% wrong sits deep inside the wrong class.
- **Visual inspection**: look at the adversarial images alongside the originals. At `ε = 0.3` on a color photo, the noise is obvious to any person, so 100% ASR at a large `ε` does not represent an imperceptible attack.

## Remediation

Broader defenses against gradient-based evasion (testing preprocessing against adaptive attacks, randomized smoothing and limiting model and API access) are covered in [Gradient-Based Evasion Attacks](/collections/ai-security/ai-gradient-evasion#remediation). Two points apply directly to FGSM and I-FGSM:

- **Train with multi-step attacks rather than single-step FGSM alone**: adversarial training on single-step FGSM examples can create jagged local bends around training inputs that block one big jump while remaining vulnerable to smaller multi-step attacks like I-FGSM or PGD. Multi-step adversarial training (such as PGD training, Madry et al., 2017) prevents this by forcing the boundary away across iterative steps.
- **Evaluate defenses with iterative attacks across multiple budgets**: testing a defense only with single-step FGSM overstates its strength, because FGSM can miss curved boundaries even on an undefended model. Always test with I-FGSM or PGD over a sweep of `ε` values.
