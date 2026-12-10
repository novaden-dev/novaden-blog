---
title: "Gradient-Based Evasion Attacks"
slug: ai-gradient-evasion
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-05T00:00:00+03:00
description: "Evasion attacks that use a neural network's own gradients to find the change to an input that makes it misclassify: the gradient with respect to the input, how L0, L1, L2 and L∞ norms measure and limit the change, how FGSM and DeepFool compare, and how to defend against them."
---

## Introduction

The attacks in [Evasion Attacks](/collections/ai-security/ai-evasion) find a working change by trial: try a word, read the new score, keep what helps. When the attacker has the model itself and the model is a neural network, trial is no longer needed. The attacker can compute which way to change every input value at once to make the prediction worse.

Training a network computes how each weight affects the loss and adjusts the weights to lower it ([Backpropagation](/collections/ai-security/ai-neural-networks#backpropagation)). A gradient-based attack freezes the weights and computes how each input value, such as each pixel of an image, affects the loss instead. Moving the pixels to raise the loss pushes the prediction away from the correct class.

These attacks are called **first-order** because they use only the gradient: the slope of the loss at the current input.

An early example is from "Explaining and Harnessing Adversarial Examples" by Goodfellow, Shlens and Szegedy (2014). GoogLeNet, an image classifier, labeled a photo of a panda "panda" with 57.7% confidence. The authors changed every pixel value by 0.007, up or down according to the gradient. The image looked the same to a person, and the model labeled it "gibbon" with 99.3% confidence.

An attack can have one of two goals, set by which label the [log loss](/collections/ai-security/ai-math#base-e-growth-and-probabilities) grades the model against. Log loss turns a class's probability into a penalty: low when the probability is high, and large when the probability is low. Using rounded numbers for that panda photo, suppose the model predicts 60% panda and 1% gibbon:

- **Untargeted**: any wrong class will do. The loss grades the model for `panda` (60% gives a small penalty of 0.51), and the attack changes the pixels to raise that penalty so `panda` drops until another class wins.
- **Targeted**: the input must be classified as a class the attacker chose, such as `gibbon`. The loss grades the model for `gibbon` instead (1% gives a large penalty of 4.61), and the attack changes the pixels to lower that penalty so `gibbon` rises.

![Three four-step rows comparing one pass through a model for training, an untargeted attack, and a targeted attack across Step 1 Image, Step 2 Predict, Step 3 Grade (loss), and Step 4 Nudge. Row 1, Training: the panda photo stays fixed, the model predicts 60% panda and 1% gibbon with weights that change each step, loss grades for panda giving penalty 0.51, and subtracting the weight gradient lowers the penalty so panda rises toward 99%. Row 2, Untargeted attack: the panda photo pixels change each step while model weights stay frozen, loss grades for panda giving penalty 0.51, and adding the pixel gradient raises the penalty so panda drops and another class wins. Row 3, Targeted attack: the panda photo pixels change each step while weights stay frozen, loss grades for gibbon giving penalty 4.61, and subtracting the pixel gradient lowers the penalty so gibbon rises toward 99%.](/images/ai-gradient-evasion/training-vs-attack.svg)

Computing gradients requires access to the model's weights, so these are white-box attacks. An attacker without the weights can still use them: an adversarial example built against one model often fools other models trained for the same task, an effect called transferability (Szegedy et al., 2013; Papernot et al., 2016). The attacker builds the example on a model they have, such as a copy made through [Model Reverse Engineering](/collections/ai-security/ai-model-reverse-engineering), and sends it to the target.

The attacks work directly on inputs made of numbers that can change by small amounts, such as image pixels, audio samples, or transaction amounts. For inputs made of fixed choices, such as text or file bytes, an attacker takes the gradient on the network's internal numbers (for example token embeddings, the lists of numbers representing each token) and maps the step back to a valid input that still works: real tokens for text, as in GCG jailbreak suffixes (Zou et al., 2023; see [Jailbreaking](/collections/ai-security/ai-jailbreaking)), or changes that keep a malware binary runnable. Even for images, each pixel has to stay inside the valid range of 0 to 1. The examples in this note use images, the setting in which FGSM and DeepFool were introduced.

## The Gradient with Respect to the Input

In PyTorch, the gradient with respect to the input comes from the same `backward()` call that training uses. Model weights have gradient recording on by default, while input tensors do not, so the attack turns it on explicitly with `requires_grad_(True)`. Here `image` is a batch of one image (shape `(1, 1, 28, 28)` for MNIST) and `F.cross_entropy` computes multi-class [log loss](/collections/ai-security/ai-math#base-e-growth-and-probabilities) directly from the model's raw scores:

```python
import torch.nn.functional as F

model.eval()                                  # dropout off, batch norm uses its stored statistics
x = image.clone().requires_grad_(True)        # record operations on the input
loss = F.cross_entropy(model(x), label)       # label is the correct class
loss.backward()
direction = x.grad
```

`x.grad` has the same shape as the image: one number per pixel. Each number answers whether brightening that pixel slightly raises (`+`) or lowers (`-`) the loss, and by how much. For two pixels whose gradients are `+0.8` and `-0.3`:

- **Untargeted** (raise the true class's loss): brighten pixel 1 (`+`) and darken pixel 2 (`-`).
- **Targeted** (recompute `loss` with the attacker's chosen class as `label`, which produces a new set of gradients, then lower that loss): darken where the new gradient is `+` and brighten where it is `-`.

The model is put in [eval mode](/collections/ai-security/ai-neural-networks#train-and-eval-modes) so that the gradient describes the model as it runs in production.

## Measuring the Size of a Change

The change an attack makes is called the perturbation: the adversarial input minus the original, value by value. For a 28 by 28 grayscale image it is a vector of 784 numbers. Its size is measured with a norm ([Norms](/collections/ai-security/ai-math#norms-the-size-of-a-vector)), and four norms are in common use. For a perturbation of five pixels, (0, 0.03, -0.01, 0, 0.02):

| Norm | Measures | Computation | Value |
|---|---|---|---|
| L0 | How many pixels changed | Count the items that are not 0 | 3 |
| L1 | The total change | 0.03 + 0.01 + 0.02 | 0.06 |
| L2 | The length of the change | square root of (0.03² + 0.01² + 0.02²) | 0.037 |
| L∞ | The largest change to any one pixel | largest of 0.03, 0.01, 0.02 | 0.03 |

Signs are ignored in every row: darkening a pixel by 0.01 is a change of the same size as brightening it by 0.01. NumPy computes all four with one function on the flattened perturbation:

```python
import numpy as np

d = (adversarial - original).ravel()          # 28 x 28 image to 784 values
np.linalg.norm(d, ord=0)       # L0
np.linalg.norm(d, ord=1)       # L1
np.linalg.norm(d, ord=2)       # L2
np.linalg.norm(d, ord=np.inf)  # L∞
```

### Budgets

An attack is limited by a budget: the perturbation's norm must stay at or below a number called ε (epsilon). Together, the choice of norm and the value of ε describe how much the attacker is allowed to change, and papers report results for a stated norm and ε. For images with pixel values from 0 to 1, Madry et al. (2017) used L∞ budgets of 0.3 on MNIST (handwritten digits) and 8/255 (8 out of 255 brightness levels in an 8-bit image, about 0.031) on CIFAR-10 (small color photos). Those values became common benchmarks.

A small budget in one norm can still allow a large change in another. On a 784-pixel image, an L∞ budget of 0.1 lets every pixel move by 0.1. That perturbation has an L2 length of 0.1 × √784 = 0.1 × 28 = 2.8 and an L1 total of 0.1 × 784 = 78.4.

After each change, attacks clip every pixel back into the 0 to 1 range.

### What each budget looks like

The figure applies a perturbation of each kind to the MNIST 7 from [Trojan Attacks](/collections/ai-security/ai-trojan). The directions are random, so the images show the pattern each budget produces and are not expected to change a model's prediction:

![Five versions of a handwritten 7, 28 by 28 pixels. Original. L0: twelve scattered pixels flipped to full white or black. L1: about two dozen pixels changed by a moderate amount, visible as gray dots. L2: faint noise over most of the image, a few pixels brighter than the rest. L-infinity: an even gray texture over the whole background, every changed pixel moved by the same small amount.](/images/ai-gradient-evasion/seven-budgets.svg)

Measured in all four norms, each perturbation is small in its own norm and larger in the others:

| Perturbation | L0 | L1 | L2 | L∞ |
|---|---|---|---|---|
| L0: 12 pixels flipped | 12 | 11.3 | 3.32 | 1.00 |
| L1: 40 random shifts of ±0.3, clipped | 25 | 7.4 | 1.48 | 0.30 |
| L2: noise over every pixel, clipped | 400 | 22.9 | 1.47 | 0.20 |
| L∞: every pixel shifted by ±0.1, clipped | 465 | 44.9 | 2.11 | 0.10 |

The L1 row changed 25 pixels of the 40 it picked, and the last two rows changed fewer than 784: most of the background is 0, and a shift that would darken a black pixel is clipped away.

- **L0**: a few pixels, each by any amount up to the valid range. The changes are visible as specks, but there are few of them. The one-pixel attack (Su, Vargas and Sakurai, 2019) changes a single pixel, and a sticker on a road sign (Eykholt et al., 2018) is an L0 change in the physical world. Choosing which pixels to change is a search over combinations: there are about 2 × 10²² ways to pick 10 of 784 pixels.
- **L1**: a total amount of change, spread however the attacker likes. Putting it on the pixels with the largest gradients gives the largest effect, so L1 attacks usually change more pixels than an L0 attack and fewer than an L2 attack.
- **L2**: the length of the change. Spreading a change over many pixels keeps it short: changing 100 pixels by 0.01 each has length √(100 × 0.01²) = 0.1, the same as changing one pixel by 0.1. L2 attacks look like faint noise across the image. DeepFool uses L2.
- **L∞**: no single pixel may change by more than ε, and there is no limit on how many change. FGSM moves every pixel by the full ε, which gives an even, faint texture.

A true norm follows three rules ([Norms](/collections/ai-security/ai-math#norms-the-size-of-a-vector)), including scaling in proportion: doubling a perturbation must double its size. Doubling a perturbation doubles L1, L2 and L∞, while L0 stays the same because the count of changed pixels does not change. L0 is used anyway because it measures something the others do not: how few pixels an attack touches.

### Taking the largest step within a budget

With two pixels, the perturbations that fit a budget of 1 form a shape around the origin. Near the input, a small step `(a, b)` raises the loss by roughly its [dot product](/collections/ai-security/ai-math#dot-product) with the gradient: for a gradient of `(0.8, 0.45)`, that is `0.8 × a + 0.45 × b`. The attack picks the point inside its budget shape that makes that sum as large as possible. The orange arrow and point in each panel show that best step:

![Four panels, each a plane of changes to pixel 1 and pixel 2 with the same dashed gradient arrow pointing to (0.8, 0.45). L0 at most 1: the two axes from -1 to 1, since only one pixel may change; the orange step goes to (1, 0). L1 at most 1: a diamond; the orange step goes to the right corner (1, 0). L2 at most 1: a circle; the orange step follows the gradient to (0.87, 0.49). L-infinity at most 1: a square; the orange step goes to the top right corner (1, 1).](/images/ai-gradient-evasion/budget-shapes.svg)

Plugging each panel's chosen step into `0.8 × pixel 1 + 0.45 × pixel 2` shows why each budget picks a different point (for L2, the gradient `(0.8, 0.45)` has length √(0.8² + 0.45²) = 0.92, so dividing by 0.92 scales it to length 1 at `(0.87, 0.49)`):

| Budget shape | Best step | Approximate loss rise (`0.8 × a + 0.45 × b`) |
|---|---|---|
| L0 ≤ 1 (axes) | `(1, 0)` | 0.8 × 1 + 0.45 × 0 = 0.80 |
| L1 ≤ 1 (diamond) | `(1, 0)` | 0.8 × 1 + 0.45 × 0 = 0.80 |
| L2 ≤ 1 (circle) | `(0.87, 0.49)` | 0.8 × 0.87 + 0.45 × 0.49 = 0.92 |
| L∞ ≤ 1 (square) | `(1, 1)` | 0.8 × 1 + 0.45 × 1 = 1.25 |

- **L0**: only the axes are allowed, one pixel at a time. Pixels with large gradients are good candidates, but finding the best set of pixels is the combination search above, so L0 attacks change pixels a few at a time and recompute.
- **L1**: the shape is a diamond, and the best point is a corner on an axis. The whole budget goes to the pixel with the largest gradient.
- **L2**: the shape is a circle, and the best point lies in the gradient's own direction. The step is the gradient scaled to length ε, so pixels with larger gradients change more.
- **L∞**: the shape is a square, and the best point is a corner. Every pixel moves by the full ε, up if its gradient is positive and down if it is negative. Only the sign of each gradient value is used. This step is FGSM.

Attacks that take several small steps, such as iterative FGSM (I-FGSM), clip or scale the perturbation back inside the budget after each step. For L∞ this means clipping each pixel's change to between -ε and ε. For L2 it means scaling the whole perturbation down to length ε when it has grown longer. This is called projection, and after it the image is also clipped to the valid range.

## FGSM and DeepFool

FGSM and DeepFool both start from the gradient with respect to the input, and differ in how they turn it into a change:

| | FGSM | DeepFool |
|---|---|---|
| Question it answers | How much damage can a change of a fixed size do? | What is the smallest change that flips the label? |
| Size of the change | Set by the attacker in advance as ε | Not set; the attack reports how large a change it needed |
| How size is measured | Largest change to any single pixel (L∞) | Length of the change (L2) |
| Steps | One (repeated in small steps by I-FGSM) | A few, each aimed at the nearest decision boundary |
| Paper | Goodfellow et al., 2014 | Moosavi-Dezfooli, Fawzi and Frossard, 2016 |

[FGSM (Fast Gradient Sign Method)](/collections/ai-security/ai-fgsm) takes that L∞ step once, so it needs only one forward and one backward pass and is fast enough to run on every image of a dataset. [DeepFool](/collections/ai-security/ai-deepfool) estimates the distance from the input to the [decision boundary](/collections/ai-security/ai-logistic-regression#the-decision-boundary) of each other class, moves the input just past the closest one, and repeats until the label changes.

The figure shows both attacks on two pixels, with a curved decision boundary between the correct class and a wrong one:

![Two panels, each a plane of pixel 1 and pixel 2 with the input at the origin, the correct class on the left and a wrong class on the right of a curved boundary. FGSM: two squares around the input, ε = 0.5 dashed and ε = 1 solid, with one orange arrow to the top right corner (1, 1). A hollow dot at (0.5, 0.5) marks ε = 0.5, still in the correct class; the ε = 1 corner at (1, 1) is inside the wrong class. DeepFool: a dashed straight-line approximation of the boundary at the origin; step 1 goes straight to that line and stops short of the curved boundary, and step 2 bends to (0.82, 0.74), just past the boundary.](/images/ai-gradient-evasion/fgsm-vs-deepfool.svg)

With ε = 0.5, the FGSM step lands at (0.5, 0.5), still on the correct side, and the attack fails. With ε = 1, it lands at (1, 1) and crosses. DeepFool's first step aims at the boundary as if it were the dashed straight line, and stops short because the boundary curves away. The second step crosses, landing at (0.82, 0.74). DeepFool scales its total change up slightly (by 2% in the paper) so that the result sits cleanly past the boundary. Its change has an L2 length of √(0.82² + 0.74²) = 1.10, while FGSM's step to (1, 1) has an L2 length of √(1² + 1²) = 1.41.

## Remediation

Gradient-based attacks rely on a network whose decision boundary sits close to real inputs and whose gradients can be computed directly or transferred from a copy. Defenses either push the boundary away from real inputs during training, give a mathematical guarantee around each input, or limit what an attacker can extract from the deployed model.

- **Adversarial training**: generate adversarial examples during training and train the model on them with their true labels (Goodfellow et al., 2014; Madry et al., 2017). Training only on single-step FGSM examples leaves the model vulnerable to multi-step attacks, so practice uses multi-step attacks such as PGD (iterative steps with a random start inside the budget). The trade-off is slower training, since every training batch needs extra forward and backward passes to build the attacks, and a small drop in accuracy on clean inputs.
- **Test preprocessing defenses against adaptive attacks**: transformations such as JPEG compression, reducing color precision (bit-depth reduction) or smoothing can make a plain gradient attack fail by hiding or breaking the gradient while leaving the decision boundary where it was (called gradient masking). An adaptive attack bypasses this by keeping the compression or rounding in the forward pass, and pretending it is a straight pass-through during backpropagation so a usable gradient still flows through (Backward Pass Differentiable Approximation, Athalye et al., 2018).
- **Randomized smoothing**: classify an input by adding small random noise to many copies of it and taking the majority prediction (Cohen, Rosenfeld and Kolter, 2019). This gives a calculated L2 radius around each input inside which no perturbation can change the output. The cost is running the network many times per prediction.
- **Limit model and API exposure**: keep model weights private where possible. On prediction APIs, return only the label when probabilities are not needed, and rate-limit or monitor queries to slow down building a copy of the model for transfer attacks (see [Model Reverse Engineering](/collections/ai-security/ai-model-reverse-engineering#remediation)).
