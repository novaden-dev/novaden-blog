---
title: "Adversarial Training"
slug: ai-adversarial-training
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-07T00:00:00+03:00
description: "Hardening neural network classifiers against gradient-based evasion by generating adversarial examples inside the training loop: why standard models break under tiny perturbations, the min-max objective, FGSM vs. PGD training, clean PyTorch components, training choices, and evaluating hardened models without falling for gradient masking."
---

## Introduction

**Adversarial training** hardens a classifier by generating adversarial examples during training and teaching the model to classify them with their true labels. Instead of relying on an external filter in front of a frozen network, adversarial training updates the weights themselves so the decision boundary sits far enough away from real inputs that small perturbations cannot push a prediction into the wrong class.

This technique targets gradient-based evasion attacks on classifiers, such as [FGSM, I-FGSM, and PGD](/collections/ai-security/ai-fgsm) and [DeepFool](/collections/ai-security/ai-deepfool). It requires access to the model weights, the training pipeline, and extra GPU compute, which places it on the model-hardening side of [AI Defense](/collections/ai-security/ai-defense).

## Why Standard Models Break Under Small Changes

Standard supervised training minimizes average loss on clean training examples only. Once the [decision boundary](/collections/ai-security/ai-logistic-regression#the-decision-boundary) separates the training points with low loss, the optimizer has no incentive to keep that boundary far from any individual input. Many correctly classified points end up sitting close to a boundary in one or more directions.

Two properties of high-dimensional neural networks make this easy to exploit:

- **Small shifts accumulate across dimensions**: a 28 by 28 grayscale MNIST image has 784 pixels, and a 224 by 224 RGB photo has 150,528 values. Changing each value by a tiny amount such as `ε = 0.03` barely alters how the image looks to a person, yet adding those changes in the direction of the loss gradient shifts the network's internal activations and raw class scores sharply (Goodfellow, Shlens and Szegedy, 2014).
- **Reliance on brittle features**: standard training picks up any correlation in the dataset that lowers training loss, including subtle high-frequency textures humans never notice (Ilyas et al., 2019). Perturbations inside a small L∞ or L2 budget disrupt those brittle patterns and flip the output even when the visible object is untouched.

Data augmentation with random Gaussian noise does not solve this. Random noise spreads across all directions equally, so only a tiny fraction aligns with the direction toward the nearest decision boundary. A gradient attack searches directly for the worst-case direction, so the defense has to train against worst-case directions too.

## The Min-Max Training Loop

Madry et al. (2017) formalized adversarial training as a two-part **min-max** problem repeated on every training batch:

1. **Inner maximization (the attacker)**: freeze the current weights and search inside the perturbation budget `ε` around each training image for an input that makes the model's loss as **high** as possible.
2. **Outer minimization (the defender)**: unfreeze the weights, feed those perturbed images into the model with their **true labels**, compute the loss, and update the weights with the optimizer to make that worst-case loss as **low** as possible.

Over many batches, the model stops relying on fragile high-frequency patterns that the inner attacker can break easily, and shifts toward features that survive perturbations up to size `ε`.

![Two-stage loop for one batch of adversarial training. Top row in orange, Inner maximization with weights frozen and model in eval mode: Clean batch plus true labels passes into Generate attack (random start inside minus epsilon to plus epsilon, K gradient ascent steps, project back inside epsilon box and clamp to 0 to 1), producing an Adversarial batch. An arrow leads down to the bottom row in blue, Outer minimization with model in train mode: Forward pass computes loss on adversarial images (or a mix of clean and adversarial images) against the true labels, Backward pass runs loss.backward() for weight gradients, and Optimizer step updates weights to lower the worst-case loss. A curved arrow loops back to the next batch. A bottom callout notes to keep the model in eval mode and use torch.autograd.grad during the inner attack so BatchNorm statistics and weight gradients stay clean.](/images/ai-adversarial-training/adv-training-loop.svg)

### Pure adversarial loss, mixed batches, and epsilon spread

When building each training batch, three design choices control how the hardened model balances clean accuracy against perturbation resistance:

- **Pure adversarial loss**: compute `F.cross_entropy(model(adv_images), labels)` only on the perturbed batch. This maximizes adversarial accuracy at the chosen `ε` and typically causes a noticeable drop in clean accuracy.
- **Mixed clean and adversarial batches**: either average `clean_loss` and `adv_loss` (`0.5 * clean_loss + 0.5 * adv_loss`), or concatenate `[images, adv_images]` with `[labels, labels]`, shuffle the combined batch with `torch.randperm`, and run one forward pass. Mixing retains higher accuracy on unmodified inputs at a modest reduction in worst-case adversarial accuracy.
- **Epsilon spread**: instead of generating every training attack at one fixed `ε` (such as `0.3`), sample `batch_epsilon` randomly per batch from a spread such as `[0.1, 0.2, ..., 1.0]`. Training across a range of perturbation sizes stops the model from overfitting to a single `ε` value and improves accuracy at both smaller and larger budgets.

### Choosing the inner attack: FGSM vs. PGD vs. TRADES

Standard training runs 1 forward and 1 backward pass per batch to update the weights. Adversarial training runs an inner attack inside every batch first to build fresh perturbed images against the current weights, so a 1-step attack (FGSM) adds 1 extra forward/backward pair (~2x total cost) and a `K`-step attack (PGD) adds `K` pairs (around `K + 1` times total cost). Adding a **random start** shifts each pixel by a random offset inside `[-ε, +ε]` before stepping, which adds negligible compute and makes it harder for the model to overfit to one fixed jump direction.

| Method | Inner attack per batch | Speed | Main behavior and trade-off |
|---|---|---|---|
| FGSM adversarial training | 1 forward + 1 backward pass | Fast (~2x standard training) | Prone to **catastrophic overfitting**: the model bends its loss surface sharply around inputs to defeat a single jump while staying vulnerable to multi-step attacks |
| Fast Adversarial Training (Wong et al., 2020) | Random start + 1 FGSM step | Fast (~2x standard training) | Adds a random starting offset inside `[-ε, +ε]` before the single FGSM step; reduces catastrophic overfitting when step size is tuned carefully |
| PGD adversarial training (Madry et al., 2017) | Random start + `K` steps (typically 7 to 10 in training) | Slow (~8x to 11x standard training) | Standard baseline; produces smoother boundaries that hold up against multi-step iterative attacks |
| TRADES (Zhang et al., 2019) | Multi-step search maximizing output shift | Slow (similar to PGD) | Combines clean cross-entropy with a penalty (KL divergence, measuring how much predicted probabilities shift between clean and perturbed inputs) controlled by a tuning weight `β` |

> **Watch out:** Training only with plain single-step FGSM often produces a misleading result: accuracy against FGSM shoots up while accuracy against 10-step PGD drops near zero. Always include random starts and prefer multi-step PGD when GPU budget allows.

## Building the Components

Putting an inner attack inside a PyTorch training loop requires two precautions that standalone evaluation scripts can overlook:

- **Switch to `model.eval()` during inner attack generation**: layers such as BatchNorm update running mean and variance statistics during `model.train()`, and Dropout randomly zeroes activations. Generating PGD steps while in train mode pollutes BatchNorm statistics with intermediate perturbed distributions and injects random noise into the attack gradient. Restore `model.train()` immediately after generating the adversarial batch.
- **Use `torch.autograd.grad` instead of `loss.backward()` inside the attack**: calling `loss.backward()` populates `.grad` on every model weight tensor during each PGD step, which wastes work and risks leaking attack gradients into the optimizer if you forget to zero them. `torch.autograd.grad(loss, [adv])` computes the gradient strictly with respect to `adv` and leaves model weight gradients untouched.

When the classifier expects channel-normalized inputs (such as ImageNet, CIFAR-10, or MNIST mean and standard deviation), wrap the base model in `NormalizedModel` from [Handling Normalized Inputs](/collections/ai-security/ai-fgsm#handling-normalized-inputs) so `images`, `eps`, and `torch.clamp(..., 0.0, 1.0)` stay in pixel space. If the data loader already yields normalized tensors and cannot be wrapped, clamp perturbed pixels to the normalized bounds `(0 - mean) / std` and `(1 - mean) / std` instead of `0.0` and `1.0`.

```python
import torch
import torch.nn.functional as F

def pgd_attack(model, images, labels, eps, alpha, steps):
    # Remember whether the caller was in train mode, then switch to eval for clean attack gradients
    was_training = model.training
    model.eval()

    orig = images.detach()
    # Random start inside the L-infinity box [-eps, +eps] around each original image
    adv = orig + torch.empty_like(orig).uniform_(-eps, eps)
    adv = torch.clamp(adv, 0.0, 1.0)

    for _ in range(steps):
        adv = adv.detach().requires_grad_(True)
        loss = F.cross_entropy(model(adv), labels)
        # Compute gradient only with respect to adv; leaves model weight .grad tensors untouched
        (grad,) = torch.autograd.grad(loss, [adv])

        # Take one untargeted step of size alpha in the gradient sign direction
        adv = adv + alpha * grad.sign()
        # Project total change back inside [-eps, +eps] around the original image
        delta = torch.clamp(adv - orig, -eps, eps)
        # Keep pixel values in the valid 0 to 1 image range
        adv = torch.clamp(orig + delta, 0.0, 1.0)

    # Restore train mode before the outer weight update runs
    if was_training:
        model.train()
    return adv.detach()
```

## Training the Hardened Model

With `pgd_attack` isolating the inner loop, one training epoch looks like a standard PyTorch training loop with an attack-generation call at the start of each batch. The example below randomly picks a budget from `eps_spread` per batch, combines clean and adversarial images into a single shuffled batch, and clips gradient norms (`clip_grad_norm_`) so sharp adversarial gradients do not destabilize training:

```python
import random

def train_adversarial_epoch(
    model, loader, optimizer, eps_spread, steps, device
):
    model.train()
    total_loss, total_samples = 0.0, 0

    for images, labels in loader:
        images, labels = images.to(device), labels.to(device)

        # Sample an epsilon for this batch so the model generalizes across budgets
        eps = random.choice(eps_spread)
        alpha = (2.0 * eps / steps) if steps > 1 else eps

        # Inner step: build worst-case perturbed batch against the current weights
        adv_images = pgd_attack(model, images, labels, eps, alpha, steps)

        # Combine clean and adversarial samples, then shuffle so BatchNorm sees a balanced mix
        combined_images = torch.cat([images, adv_images], dim=0)
        combined_labels = torch.cat([labels, labels], dim=0)
        perm = torch.randperm(combined_images.size(0), device=device)
        combined_images = combined_images[perm]
        combined_labels = combined_labels[perm]

        # Outer step: update weights so the model classifies both clean and perturbed inputs correctly
        optimizer.zero_grad()
        loss = F.cross_entropy(model(combined_images), combined_labels)
        loss.backward()
        # Cap total gradient norm so large adversarial loss spikes do not destabilize weights
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        optimizer.step()

        total_loss += loss.item() * combined_labels.size(0)
        total_samples += combined_labels.size(0)

    return total_loss / total_samples
```

Save trained checkpoints and pre-generated evaluation sets in `.safetensors` format (`safetensors.torch.save_file(model.state_dict(), "hardened_model.safetensors")`) rather than Python pickle files (`torch.save`), avoiding arbitrary code execution on load ([Storage and Deployment Attacks](/collections/ai-security/ai-storage-and-deployment)).

### Practical training settings

- **Budget `ε` and step size `α`**: match `ε` to the dataset's threat model (common benchmarks are `ε = 8/255` with `α = 2/255` and `steps = 7` or `10` on CIFAR-10, and `ε = 0.3` with `α = 0.01` to `0.05` on MNIST). Setting `ε` too large makes distinct classes overlap visually so the network fails to converge.
- **Adversarial overfitting and early stopping**: Rice, Wong and Kolter (2020) showed that unlike standard training, adversarial training overfits quickly to the training perturbations. Test adversarial accuracy often peaks shortly after the first learning-rate decay and then **drops** while training adversarial accuracy keeps climbing. Evaluate PGD accuracy on a validation split after every epoch and save the checkpoint with the highest validation adversarial accuracy.
- **Fine-tuning vs. training from scratch**: starting from a pretrained clean classifier can save epochs in a lab, while training with a learning rate schedule (such as SGD with momentum `0.9`, weight decay `5e-4`, and cosine or step decay) generally gives stronger final adversarial accuracy.
- **Warmup schedules**: if training from scratch struggles to converge at a large `ε`, run a few clean warmup epochs or ramp `ε` linearly from `0` to the target budget over the first several epochs.

## Evaluation and Results

Evaluating an adversarially trained classifier means comparing it side by side against a standard baseline across clean inputs and multiple attack strengths. Never evaluate only with the exact attack and budget used during training.

The clean-vs-adversarial trade-off depends on the complexity of the dataset. On simple grayscale datasets like MNIST (LeNet-5, `ε = 0.3`), adversarial training with an epsilon spread can raise FGSM accuracy from roughly `77%` to above `95%` while keeping clean accuracy near `99%`. On natural color photos like CIFAR-10 (small ResNet, `L∞`, `ε = 8/255 ≈ 0.031`), the trade-off is steeper:

| Metric (CIFAR-10, `ε = 8/255`) | Standard baseline model | PGD-trained model (`ε = 8/255`) |
|---|---|---|
| Clean accuracy (`ε = 0`) | ~92% | ~84% |
| FGSM accuracy (`ε = 8/255`) | ~15% | ~55% |
| PGD-20 accuracy (`ε = 8/255`) | ~0% | ~48% |
| PGD-20 Attack Success Rate (`ε = 8/255`) | ~100% | ~43% |

### Transfer vs. white-box adaptive evaluation

Two different evaluation setups are easy to confuse because both report "adversarial accuracy":

- **Pre-generated (transfer) evaluation**: generate adversarial examples once against the **baseline** model (saved in a file such as `adv_examples.safetensors` across an epsilon spread) and score the newly trained model on those frozen images. This is fast and compares multiple candidate checkpoints on identical inputs, but it measures **transfer resistance** rather than a white-box attacker who has the new model's weights.
- **White-box adaptive evaluation**: regenerate FGSM, I-FGSM, or PGD attacks directly against the **hardened model's own gradients** at evaluation time. White-box scores are always lower than transfer scores and reflect the true worst-case security of the deployed weights.

The function below runs a white-box evaluation sweep across multiple `ε` values:

```python
def evaluate_sweep(model, loader, eps_values, device, pgd_steps=20):
    model.eval()
    results = []

    for eps in eps_values:
        total, clean_ok, adv_ok, flipped = 0, 0, 0, 0
        # Use a smaller step size over more iterations than training to stress-test the defense
        alpha = (2.0 * eps / pgd_steps) if eps > 0 else 0.0

        for images, labels in loader:
            images, labels = images.to(device), labels.to(device)
            with torch.no_grad():
                clean_preds = model(images).argmax(dim=1)

            if eps == 0:
                adv_preds = clean_preds
            else:
                adv_images = pgd_attack(model, images, labels, eps, alpha, pgd_steps)
                with torch.no_grad():
                    adv_preds = model(adv_images).argmax(dim=1)

            was_right = clean_preds == labels
            total += labels.size(0)
            clean_ok += was_right.sum().item()
            adv_ok += (adv_preds == labels).sum().item()
            flipped += (was_right & (adv_preds != labels)).sum().item()

        results.append({
            "eps": eps,
            "clean_acc": 100.0 * clean_ok / total,
            "adv_acc": 100.0 * adv_ok / total,
            "asr": 100.0 * flipped / clean_ok if clean_ok else 0.0,
        })

    return results
```

### Sanity checks against false confidence

Gradient masking and weak evaluations can make a broken defense look strong on paper (Athalye, Carlini and Wagner, 2018). Check four signals before trusting a result:

- **Iterative attacks must beat single-step attacks**: at the same `ε`, PGD-20 should produce lower adversarial accuracy than single-step FGSM. If FGSM beats PGD, the attack implementation or gradients are broken.
- **Accuracy must drop monotonically as `ε` grows**: evaluating across a sweep (for example `ε = 0, 2/255, 4/255, 8/255, 16/255, 32/255`) should show smooth decay toward random guessing at very large `ε`. If accuracy stays high even when the image is pure noise, gradients are masked.
- **Test with random restarts and stronger suites**: run PGD with more steps than training (20 to 40 steps instead of 7) and multiple random restarts, or evaluate with standard attack ensembles such as **AutoAttack** (which pairs adaptive PGD variants with a black-box query attack called Square Attack to catch gradient masking automatically).
- **Check other norms**: a model trained only against L∞ perturbations can still break under L2 or L0 attacks (see [Measuring the Size of a Change](/collections/ai-security/ai-gradient-evasion#measuring-the-size-of-a-change)). When an attacker is not restricted to one norm, evaluate across multiple norms or train with mixed perturbation budgets.
