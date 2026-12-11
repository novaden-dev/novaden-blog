---
title: "Differential Privacy and DP-SGD"
slug: ai-dp-sgd
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-08T00:00:00+03:00
description: "How differential privacy bounds single-record leakage with epsilon and delta, how DP-SGD clips per-sample gradients and adds Gaussian noise on every step, training private PyTorch models with Opacus, and analyzing the privacy-utility tradeoff."
---

## Introduction

Regularization, dropout, and hiding probability vectors shrink the average gap that a [Shadow Model Attack](/collections/ai-security/ai-shadow-model-attack) exploits, yet they offer no worst-case guarantee for rare or outlier records. A model with close train and test accuracy can still memorize a unique patient chart or an unusual transaction row.

**Differential privacy (DP)** (Dwork et al., 2006) replaces best-effort heuristics with a mathematical upper bound on how much any single training record can change a released model. **Differentially Private Stochastic Gradient Descent (DP-SGD)** (Abadi et al., 2016) brings that guarantee directly into neural network training by capping each example's gradient and injecting calibrated noise on every optimizer update.

## Differential Privacy Fundamentals

Imagine a hospital dataset of `50,000` patients, and compare two versions of it: one **with Alice's record** included, and one **without Alice's record** (every other patient is identical). Two datasets that differ by only one person's record are called **neighboring datasets**.

Because a differentially private training algorithm adds random noise during training, running it twice does not produce the exact same weights. Instead, any particular outcome (for example, "the trained model predicts `high risk` with `0.95` confidence for Alice") has some probability of happening.

**`(ε, δ)`-differential privacy** limits how much adding Alice to the dataset can raise the chance of any outcome:

```text
chance of outcome (with Alice) <= e^ε × chance of outcome (without Alice) + δ
```

- **`ε` (privacy budget, or privacy loss)**: sets the multiplier `e^ε`. Smaller `ε` keeps the chances with and without Alice close together, so an attacker inspecting the model cannot reliably tell whether Alice was in the training set.
- **`δ` (failure probability)**: the tiny chance that the random noise gets unlucky and fails to hide a record as tightly as `ε` promises. Always pick `δ` smaller than `1 / dataset_size`: with `50,000` patients, allowing a `1 / 50,000` (`0.00002`) failure rate means expecting roughly 1 patient's record to be exposed. Setting `δ = 0.00001` (`1e-5`) keeps that failure chance below 1 in 50,000.

To see how `ε` behaves in practice, suppose a model behavior has a **`10%`** chance of happening when trained **without Alice**, and `δ = 0.00001`:

| Privacy budget `ε` | Multiplier `e^ε` | Max chance with Alice (from `10%` baseline) | Practical meaning |
|---|---|---|---|
| `0.1` | `1.11` | `11.1%` | Nearly identical with or without Alice; requires heavy noise |
| `0.5` | `1.65` | `16.5%` | Very strong privacy; heavy noise often lowers accuracy noticeably |
| `1.0` | `2.72` | `27.2%` | Strong privacy; common target when utility can tolerate the noise |
| `3.0` | `20.09` | Capped at `100%` (a `1%` rare event can rise to `20.1%`) | Moderate formal privacy; usually keeps shadow attacks near random guessing while preserving most accuracy |
| `10.0+` | `22,026+` | Uncapped even for rare events | Weak formal guarantee; `e^ε` is too large to rule out worst-case memorization |

### Sensitivity, composition, and post-processing

- **Sensitivity**: before adding noise to a calculation, you must know the maximum amount a single training record can change that calculation. Without a finite cap, one extreme outlier can shift the result arbitrarily far and no finite amount of noise can hide it.
- **Composition**: privacy loss accumulates every time an algorithm reads the private dataset. Running 20 epochs over private data spends more privacy budget than running 2 epochs. Modern privacy accountants (such as **Rényi Differential Privacy (RDP)** or **Privacy Random Variable (PRV)** accountants) track this cumulative spend tightly across thousands of mini-batch steps, producing much smaller `ε` values than naive step-by-step addition.
- **Post-processing immunity**: once a model is trained under `(ε, δ)`-DP, any computation applied afterward to its weights or outputs (publishing the checkpoint, running inference, quantizing, or letting an attacker run a shadow model attack) cannot weaken the `(ε, δ)` guarantee, provided you never read the raw private dataset again.

## How DP-SGD Works

In standard mini-batch SGD, PyTorch averages the loss over a batch, computes one averaged gradient for each weight tensor, and updates the weights. A single outlier record inside that batch can produce a gradient 10 times larger than the rest of the batch and pull the weights straight toward memorizing it.

DP-SGD adds two steps before every optimizer update: **per-sample gradient clipping** and **Gaussian noise injection**. Clipping caps how much any single person can nudge the weights, and the random noise is large enough to drown out any single capped record while common patterns shared across many records still add up and rise above the noise.

![Two-row loop showing one training step of DP-SGD. Top row in blue, Batch sampling and per-sample gradients: 1. Poisson Sample Mini-Batch includes each training record independently with probability q = B / N so subsampling amplifies privacy, flowing right into 2. Per-Sample Gradients, which runs forward and backward passes keeping each example's gradient separate and requires layers like GroupNorm instead of BatchNorm. A downward arrow leads to the bottom row in orange, Privacy mechanism and optimizer update, moving right to left: 3. Clip Each Gradient to C checks each record's L2 norm and shrinks any gradient longer than C down to length C so no single record dominates; 4. Sum, Noise, and Average sums clipped gradients, adds Gaussian noise with std sigma times C to every weight, and divides by batch size B; 5. Step and Track Budget updates model weights with the noisy gradient while the privacy accountant logs (q, sigma) to report cumulative epsilon at delta. An orange arrow loops from step 5 back up to step 1 for the next batch or epoch. A dashed footer notes that clipping bounds single-record sensitivity to C and dividing by B shrinks per-parameter noise to (sigma times C) / B.](/images/ai-dp-sgd/dpsgd-step.svg)

### Per-sample clipping and noise in numbers

Clipping computes the L2 length (straight-line size across all model weights) of **each individual example's gradient** and rescales any gradient longer than `max_grad_norm` (often written `C`) down to `max_grad_norm`:

```text
clipped_gradient = gradient × min(1, max_grad_norm / gradient_L2_length)
```

Suppose `max_grad_norm = 1.0` and a batch contains four training records with raw gradient L2 lengths `0.60`, `0.90`, `2.50`, and `5.00`:

| Record | Raw gradient L2 length | Scale factor `min(1, 1.0 / length)` | Clipped L2 length | Effect on update |
|---|---|---|---|---|
| Record 1 (typical) | `0.60` | `1.00` | `0.60` | Unchanged (already within `1.0`) |
| Record 2 (typical) | `0.90` | `1.00` | `0.90` | Unchanged |
| Record 3 (unusual) | `2.50` | `1.0 / 2.5 = 0.40` | `1.00` | Shrunk to `40%` of its original size |
| Record 4 (outlier) | `5.00` | `1.0 / 5.0 = 0.20` | `1.00` | Shrunk to `20%` of its original size |

Clipping enforces a hard sensitivity bound of `max_grad_norm`: no single training row can move the summed batch gradient by more than `1.0`, no matter how unusual it is.

Next, DP-SGD sums the clipped gradients across the batch, adds independent Gaussian noise with standard deviation `noise_multiplier × max_grad_norm` (`σ × C`) to every parameter, and divides by the expected `batch_size`. With `noise_multiplier = 1.2` and `max_grad_norm = 1.0`, the added noise has standard deviation `1.20` on the sum:

- At `batch_size = 64`, dividing by `64` gives per-parameter noise standard deviation `1.20 / 64 = 0.01875`.
- At `batch_size = 256`, dividing by `256` cuts that per-parameter noise to `1.20 / 256 = 0.00469` (four times smaller) for the same `noise_multiplier`.

That is why DP-SGD works much better with larger logical batch sizes than standard training, even though a larger sample rate (`batch_size / dataset_size`) spends slightly more privacy budget per step.

## Opacus

Implementing per-sample gradients, Poisson sampling, and RDP privacy accounting manually in PyTorch is error-prone and slow. **Opacus** is Meta's PyTorch library for DP-SGD. Its `PrivacyEngine` attaches to an existing PyTorch model, optimizer, and `DataLoader` and handles four jobs automatically:

- **Per-sample gradients**: hooks into standard PyTorch layers to compute one gradient vector per example in a single vectorized backward pass.
- **Poisson subsampling**: replaces the `DataLoader`'s sampler so each record is included independently with probability `q = batch_size / dataset_size`, which the privacy accountant's subsampling math assumes.
- **Clipping and noise**: clips every example's gradient to `max_grad_norm`, adds Gaussian noise scaled by `noise_multiplier × max_grad_norm`, and averages the noisy update before calling `optimizer.step()`.
- **Privacy accounting**: tracks cumulative `(ε, δ)` across steps and reports the current `ε` on demand via `privacy_engine.get_epsilon(delta)`.

### Fixing incompatible layers (`ModuleValidator`)

Standard `BatchNorm` layers violate DP-SGD because they compute mean and variance across all examples in a mini-batch. Mixing features across records ties one person's activation (and therefore gradient) to every other person in the batch, breaking the per-sample sensitivity bound.

Opacus includes `ModuleValidator` to inspect a model and replace incompatible layers automatically before wrapping it:

- `ModuleValidator.validate(model, strict=False)` returns a list of unsupported modules (such as `BatchNorm1d`, `BatchNorm2d`, or standard recurrent layers).
- `ModuleValidator.fix(model)` swaps `BatchNorm` for `GroupNorm` (which normalizes each example using only its own channels, preserving per-sample independence).

Always call `ModuleValidator.fix(model)` **before** constructing the optimizer, so the optimizer tracks the replaced `GroupNorm` parameters instead of the discarded `BatchNorm` ones.

### Virtual batching (`BatchMemoryManager`)

Storing per-sample gradients uses noticeably more GPU memory than storing a single batch-averaged gradient, yet DP-SGD benefits from large logical batches (such as `256` or `512`). Opacus solves this with `BatchMemoryManager`, which splits each logical Poisson batch into smaller physical chunks (for example `64` rows), accumulates clipped per-sample gradients across chunks, and adds noise and steps the optimizer only once the full logical batch finishes. You get the noise-averaging benefit of a large batch without running out of GPU memory.

## DP-SGD Setup Overview

Five hyperparameters govern DP-SGD training and privacy accounting:

| Parameter | Role | Effect of increasing it |
|---|---|---|
| `max_grad_norm` (`C`) | Per-sample gradient L2 cap | Retains more true gradient direction, while increasing added noise (`noise_multiplier × max_grad_norm`) proportionally |
| `noise_multiplier` (`σ`) | Noise standard deviation relative to `max_grad_norm` | Lowers final `ε` (stronger privacy), while adding more gradient noise and reducing accuracy |
| `batch_size` | Logical mini-batch size (sample rate `batch_size / dataset_size`) | Shrinks per-parameter noise (`(σ × C) / batch_size`) and stabilizes training, while raising privacy cost per step |
| `epochs` | Number of passes over the dataset | Gives the optimizer more steps to converge, while spending more privacy budget (`ε` grows roughly with `√steps`) |
| `delta` (`δ`) | Failure probability in `(ε, δ)`-DP | Fixed below `1 / dataset_size` before training; changes the reported `ε` bound without altering the gradient updates |

Opacus offers two ways to configure the privacy engine:

- **`make_private(...)`**: you specify `noise_multiplier` directly and read off whatever `ε` accumulates after training. Useful when sweeping noise levels to study the privacy-utility curve.
- **`make_private_with_epsilon(...)`**: you specify `target_epsilon`, `target_delta`, and `epochs`, and Opacus solves automatically for the exact `noise_multiplier` needed to hit `target_epsilon` on the final epoch.

```python
import torch
from opacus import PrivacyEngine
from opacus.validators import ModuleValidator


def prepare_dp_training(model, train_loader, lr=1e-3, max_grad_norm=1.0, noise_multiplier=1.1):
    """Fix incompatible layers and wrap model, optimizer, and loader for DP-SGD."""
    if ModuleValidator.validate(model, strict=False):
        model = ModuleValidator.fix(model)

    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    privacy_engine = PrivacyEngine(accountant="rdp")

    dp_model, dp_optimizer, dp_loader = privacy_engine.make_private(
        module=model,
        optimizer=optimizer,
        data_loader=train_loader,
        noise_multiplier=noise_multiplier,
        max_grad_norm=max_grad_norm,
    )
    return dp_model, dp_optimizer, dp_loader, privacy_engine
```

To target a fixed privacy budget instead (for example `ε = 3.0` over `20` epochs at `δ = 1e-5`), replace `make_private` with `make_private_with_epsilon(module=model, optimizer=optimizer, data_loader=train_loader, epochs=20, target_epsilon=3.0, target_delta=1e-5, max_grad_norm=1.0)`.

## Training Models and Measuring Privacy

Once `PrivacyEngine` wraps your components, the training loop stays close to standard PyTorch. Wrapping `dp_loader` with `BatchMemoryManager` keeps GPU memory bounded, and calling `privacy_engine.get_epsilon(delta)` at the end of every epoch tracks how much of your privacy budget has been spent.

```python
import torch.nn.functional as F
from opacus.utils.batch_memory_manager import BatchMemoryManager


def train_dp_epoch(dp_model, dp_loader, dp_optimizer, privacy_engine, delta, device, max_physical_bs=64):
    """Run one DP-SGD epoch and return average training loss and cumulative epsilon."""
    dp_model.train()
    total_loss = 0.0
    total_samples = 0

    with BatchMemoryManager(
        data_loader=dp_loader,
        max_physical_batch_size=max_physical_bs,
        optimizer=dp_optimizer,
    ) as memory_safe_loader:
        for inputs, labels in memory_safe_loader:
            inputs, labels = inputs.to(device), labels.to(device)
            dp_optimizer.zero_grad()
            loss = F.cross_entropy(dp_model(inputs), labels)
            loss.backward()
            dp_optimizer.step()

            total_loss += loss.item() * labels.size(0)
            total_samples += labels.size(0)

    epsilon = privacy_engine.get_epsilon(delta=delta)
    return total_loss / total_samples, float(epsilon)
```

### Saving checkpoints and verifying empirically

- **Unwrapping weights before saving**: Opacus wraps your model in a `GradSampleModule` that prefixes parameter names with `_module.`. To save a clean PyTorch checkpoint that loads into your original model class without Opacus, save `dp_model._module.state_dict()`.
- **Pairing formal `ε` with empirical attack audits**: `get_epsilon(delta)` reports a mathematical worst-case upper bound. Running a [Shadow Model Attack](/collections/ai-security/ai-shadow-model-attack) against the trained DP model confirms empirically that real-world membership leakage dropped close to random guessing (`ROC-AUC ≈ 0.50`) and catches implementation mistakes (such as accidentally normalizing on the full dataset or leaking validation labels).

## Analyzing the Privacy-Utility Tradeoff

Every DP-SGD configuration balances two competing goals: keeping `ε` small enough to protect individual records while keeping noise low enough for the model to learn useful patterns.

![Two side-by-side plots illustrating the DP-SGD privacy-utility tradeoff across privacy budgets epsilon from 0.4 to 10.0. Left panel, Model utility vs. privacy budget (illustrative): a dashed gray horizontal line marks the 85% non-private baseline, while the blue DP-SGD test accuracy curve starts at 66% at epsilon = 0.4, climbs steeply through 73.5% at 0.8 and 78.5% at 1.5, and flattens near 81.8% to 84.3% across epsilon = 3 to 10; a shaded blue band marks epsilon = 1.5 to 5.0 as a common operating range. Right panel, Membership attack AUC vs. privacy budget: dotted gray line shows a non-private overfitted model at 0.83 AUC and dashed gray line marks random guessing at 0.50 AUC; the orange DP-SGD shadow attack AUC curve stays near 0.50 to 0.52 at low epsilon and rises slowly to 0.62 at epsilon = 10.](/images/ai-dp-sgd/privacy-utility-tradeoff.svg)

- **Steep drop at very tight budgets (`ε < 1`)**: heavy noise drowns out small weight updates, causing accuracy to fall sharply on small datasets or deep networks.
- **Operating range around `ε = 2` to `5`**: on tabular and image datasets with tens of thousands of rows, this range often recovers most of the non-private accuracy while dropping shadow-model attack AUC from `0.75+` down near `0.51` to `0.55`.
- **Uneven impact on minority classes**: Bagdasaryan et al. (2019) showed that gradient clipping and noise hurt rare subgroups more than majority classes, because minority examples have fewer matching gradients in each batch to average out the noise. Always inspect per-class accuracy and F1 alongside overall test accuracy.
- **Tuning tricks that recover utility without raising `ε`**: pretraining the backbone on public non-sensitive data and running DP-SGD only during fine-tuning, using larger logical batch sizes (`256` to `2048`) via `BatchMemoryManager`, and replacing `ReLU` with smoother activations or keeping architectures compact all reduce the noise penalty at the same privacy budget.

> **Watch out:** Running 40 hyperparameter sweeps on private data and picking the best model leaks extra information that the single-run `get_epsilon` number does not include. Tune architecture and learning rate on public or synthetic proxy data first, then run a small, budgeted set of private training runs.

### Limits of DP-SGD

DP-SGD assumes you have full access to the training loop, per-sample gradients, and a dataset large enough that averaging noise across a batch (`(noise_multiplier × max_grad_norm) / batch_size`) leaves usable signal. When a model architecture does not support efficient per-sample gradients, or when you want to keep private training data completely isolated from the deployed weights, [Private Aggregation of Teacher Ensembles (PATE)](/collections/ai-security/ai-pate) takes a different path by training separate teacher models on disjoint private shards and transferring only noisy consensus votes into a public student model.
