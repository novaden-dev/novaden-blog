---
title: "Math for Machine Learning"
slug: ai-math
category: notes
handbook: ai-security
tags: ["math", "ai"]
draft: false
pubDatetime: 2026-11-07T00:00:00+02:00
description: "The math the AI notes rely on, in words with small examples: reading the symbols, argmax, logarithms, the sigmoid, softmax and log loss, vectors, dot products and norms, a network layer as a matrix times a vector, conditional probability, standard deviation and correlation."
---

## Introduction

Machine learning uses a small set of math ideas: adding up lists of numbers, logarithms, turning scores into probabilities, measuring the distance between lists of numbers, and a few statistics. This note collects the ones the other notes in this handbook use, each with a small example. A trained model is a function: it takes an input, such as an email, and returns an output, such as the probability that the email is spam. Training adjusts that function until its outputs match the labels.

## Reading the Symbols

Papers and course material write these ideas in compact symbols. Each one is a short piece of code:

| Symbol | Read as | Python | Example with x = (3, 5, 2, 6) |
|---|---|---|---|
| $$x_i$$ | item number i of the list x | `x[i - 1]` | $$x_2$$ is 5. Papers count from 1, Python from 0 |
| $$\sum x_i$$ | add up every item | `sum(x)` | 3 + 5 + 2 + 6 = 16 |
| $$\bar{x}$$ | the mean (average) | `np.mean(x)` | 16 / 4 = 4 |
| $$\arg\max$$ | which option has the largest value | `np.argmax(x)` | the fourth item, because 6 is the largest |
| $$e^x$$ | e to the power x, with e about 2.718 | `np.exp(x)` | $$e^3 \approx 20.09$$ |
| $$\ln x$$, $$\log_2 x$$ | logarithm with base e, base 2 | `np.log(x)`, `np.log2(x)` | $$\ln 20.09 \approx 3$$ |
| $$\mathbf{w} \cdot \mathbf{x}$$ | dot product | `w @ x` | see [Dot product](#dot-product) |
| $$\lVert \mathbf{v} \rVert$$ | the size (length) of a vector | `np.linalg.norm(v)` | the size of (3, 4) is 5 |
| $$P(A \mid B)$$ | the probability of A, given B | | see [Probability](#probability-and-conditional-probability) |
| $$\sigma$$ | the sigmoid, or the standard deviation, depending on the text | | |

## max, min, and argmax

`max` gives the largest value and `min` the smallest. `argmax` gives which option produced the largest value, instead of the value itself. A classifier that outputs these probabilities:

| Label | Probability |
|---|---|
| benign | 0.15 |
| phishing | 0.80 |
| malware | 0.05 |

has a max of 0.80 and an argmax of phishing. The argmax is the prediction.

## Exponents and Logarithms

An exponent says how many times to multiply a number by itself: 2 to the power 3, written $$2^3$$, is 2 × 2 × 2 = 8. A logarithm runs the other way. It answers "what power gives this number?": the log base 2 of 8 is 3.

| Exponent | Logarithm |
|---|---|
| $$2^{10} = 1024$$ | log base 2 of 1024 = 10 |
| $$10^3 = 1000$$ | log base 10 of 1000 = 3 |
| $$e^3 \approx 20.09$$ | log base e of 20.09 ≈ 3 |

### Base 2: bits

2 to the power x counts the combinations of x bits. A byte has 8 bits, so it holds $$2^8 = 256$$ values. A 128-bit key has $$2^{128}$$ possible values.

The log base 2 goes the other way: it counts the bits needed for a number of options, which is how unpredictability (entropy) is measured. A password of 4 random lowercase letters has 26 × 26 × 26 × 26 = 456,976 possibilities, and the log base 2 of 456,976 is about 18.8, so it carries about 18.8 bits of entropy. A fair coin flip carries exactly 1 bit. [Decision Trees](/collections/ai-security/ai-decision-trees) uses the same idea: a group of 4 malicious and 6 benign runs has an entropy of 0.97, almost as unpredictable as a coin flip.

### Base e: growth and probabilities

e is a fixed number, about 2.718, in the same way that π is about 3.14. e to the power x is always positive: it grows quickly as x grows and gets close to 0 as x becomes negative. $$e^3 \approx 20.09$$, $$e^0 = 1$$ and $$e^{-3} \approx 0.05$$.

**The sigmoid** turns a score into a probability. A model's raw output, called a score, can be any number, such as -3 or 250, but a probability has to be between 0 and 1. The sigmoid is `1 / (1 + e^(-score))`. Large positive scores come out close to 1, large negative scores close to 0, and a score of 0 comes out as exactly 0.5:

![The sigmoid curve: flat near 0 for inputs below -4, rising steeply through 0.5 at input 0, and flat near 1 for inputs above 4](/images/ai-math/sigmoid.svg)

[Logistic Regression](/collections/ai-security/ai-logistic-regression) works through it on a password-attack detector.

**Softmax** does the same job for several scores at once, one per class, and makes the probabilities add up to 1. It takes e to the power of each score, then divides each result by their total:

| Class | Score | e to the power of the score | Probability |
|---|---|---|---|
| benign | 0 | 1 | 1 / 11.11 = 0.09 |
| brute force | 2 | 7.39 | 7.39 / 11.11 = 0.67 |
| spraying | 1 | 2.72 | 2.72 / 11.11 = 0.24 |
| **Total** | | **11.11** | **1.00** |

A higher score gets a bigger share, and because of e to the power, a lead of a few points in score becomes a large lead in probability.

**Log loss** scores how wrong a classifier is. ln is the logarithm with base e, called the natural logarithm: ln 20.09 ≈ 3 because $$e^3 \approx 20.09$$. If the model gave the correct label a probability p, the loss is minus ln p, `-np.log(p)` in code:

![The log loss curve: loss is near 0 when p is close to 1, and climbs steeply as p approaches 0. p = 0.9 gives 0.11, p = 0.1 gives 2.30](/images/ai-math/log-loss.svg)

A confident correct answer, giving the correct label 0.9, costs 0.11. A confident wrong answer, where the correct label only got 0.1, costs 2.30, about 20 times more. Training lowers the average loss, so the steep left side of the curve pushes the model hardest to fix its confident mistakes.

### Two more uses of logarithms

**Turning multiplication into addition.** The log of a product is the sum of the logs: ln(a × b) = ln a + ln b. [Naive Bayes](/collections/ai-security/ai-naive-bayes) multiplies one probability per word, and multiplying hundreds of numbers below 1 gives a result too small for a computer to store. Three words at 0.01 each already give 0.000001. Adding their logs instead, -4.6 three times, gives -13.8, a number of normal size that carries the same information.

**Squeezing large numbers together.** The log base 10 of 10, 100 and 1,000 is 1, 2 and 3. Taking the log of a count keeps small differences visible next to very large values, which is how [skewed features](/collections/ai-security/ai-datasets#skewed-data) are prepared for a model.

## Vectors and Norms

A vector is an ordered list of numbers, and in machine learning it describes one thing. A login event could be the vector (hour, failed attempts, MB downloaded) = (3, 7, 450). Every input a model sees is turned into a vector first.

### Dot product

The dot product of two vectors multiplies them item by item and adds the results:

| | Item 1 | Item 2 | Item 3 |
|---|---|---|---|
| Input x | 3 | 1 | 2 |
| Weights w | 0.5 | -1 | 2 |
| Product | 1.5 | -1 | 4 |

The dot product is 1.5 - 1 + 4 = 4.5, written `w @ x` in code. This is the weighted score from [Supervised Learning](/collections/ai-security/ai-supervised-learning): each feature times its weight, added up, plus a constant called the bias. A single neuron in a neural network computes the same thing.

### Norms: the size of a vector

A norm measures how big a vector is. Without further detail, it means the L2 norm, the straight-line length: square each item, add the squares, and take the square root. For (3, 4), that is the square root of 9 + 16, which is 5. The L1 norm adds up the sizes of the items instead: 3 + 4 = 7.

The distance between two vectors is the norm of their difference. For a = (2, 1) and b = (8, 9), the difference is (6, 8):

![A grid with points a at (2, 1) and b at (8, 9). A straight line between them has L2 length 10. A path 6 across then 8 up has L1 length 14.](/images/ai-math/norms.svg)

L2 is the straight-line distance. L1 is the distance along the grid lines, like walking city blocks.

Two more measures appear in adversarial machine learning:

- **L∞** (L-infinity): the largest item, ignoring signs. For (3, -4), it is 4.
- **L0**: the number of items that are not 0. For (3, -4), it is 2.

L1, L2 and L∞ belong to one family. Raise the size of each item to a power p, add the results, and take the p-th root: p = 1 gives L1 and p = 2 gives L2. For (3, -4), the sizes of the items are 3 and 4:

| p | 3 to the power p, plus 4 to the power p | p-th root | 4's share of the sum |
|---|---|---|---|
| 1 | 3 + 4 = 7 | 7 (L1) | 57% |
| 2 | 9 + 16 = 25 | 5 (L2) | 64% |
| 3 | 27 + 64 = 91 | 4.50 | 70% |
| 10 | 59,049 + 1,048,576 = 1,107,625 | 4.02 | 95% |

The higher the power, the more the largest item dominates the sum, and the result gets closer to the largest item, 4. L∞ is where this ends: the largest item itself.

A true norm has to follow three rules:

- **Zero means zero**: a vector has size 0 only when every item in it is 0; any non-zero vector has a positive size.
- **Doubling means doubling**: scaling every item by a number scales the size by the same amount. Doubling (3, -4) to (6, -8) doubles L1 (7 to 14), L2 (5 to 10) and L∞ (4 to 8).
- **No shortcuts**: combining two steps is never longer than taking them one after the other. For example, (3, 0) has L2 length 3 and (0, 4) has length 4, and their combined step (3, 4) has length 5, which is at most 3 + 4 = 7.

L0 is called a norm, but it breaks the second rule: doubling (3, -4) to (6, -8) leaves the count of non-zero items at 2.

Machine learning uses norms in four places:

- **Similarity**: models that find similar items, such as nearest-neighbor classifiers or search over embeddings (vectors a model produces to represent a piece of text or an image), rank items by the distance between vectors.
- **Regularization**: during training, the size of the weights is added to the mistakes, so large weights cost more ([Regularization](/collections/ai-security/ai-supervised-learning#regularization)). An L1 penalty pushes many weights to exactly zero, and an L2 penalty keeps all of them small.
- **Normalizing**: dividing a vector by its L2 norm gives a vector of length 1 pointing the same way: (3, 4) / 5 = (0.6, 0.8). [Preparing Text](/collections/ai-security/ai-preparing-text) does this so that a long document and a short one that use their words in the same proportions end up equal.
- **Adversarial examples**: the size of the change an attacker makes to an input is measured with L0, L1, L2 or L∞, as in [Gradient-Based Evasion Attacks](/collections/ai-security/ai-gradient-evasion#measuring-the-size-of-a-change).

## Matrices

A matrix is a grid of numbers. Its shape is written rows × columns, so a grid with 2 rows and 3 columns is a 2 × 3 matrix.

### Matrix times vector

Multiplying a matrix by a vector takes the dot product of each row with the vector, and each row produces one number in the output. This is one layer of a neural network: each row holds the weights of one neuron.

![A layer with 3 inputs and 2 neurons. The inputs are 1, 2 and 3. Neuron 1 has the weights 2, 0 and 1 and computes 2 × 1 + 0 × 2 + 1 × 3 = 5. Neuron 2 has the weights 1, 3 and -1 and computes 1 × 1 + 3 × 2 - 1 × 3 = 4. Written as a matrix, the weights are a grid with one row per neuron, and the layer outputs 5 and 4.](/images/ai-math/layer.svg)

In code this is `W @ x`. The length of the vector must equal the number of columns: a 2 × 3 matrix takes 3 inputs and gives 2 outputs. A deep network is a chain of these multiplications. To process many inputs at once, they are stacked as the rows of one matrix, and a single multiplication runs the whole batch through the layer. GPUs are built to run this kind of operation in parallel.

## Probability and Statistics

### Probability and conditional probability

P(A) is the probability that A happens, from 0 (never) to 1 (always). The probability that A does not happen is 1 - P(A). P(A | B) is the probability of A given that B is known to be true: the vertical bar reads "given".

If 2% of a company's incoming email is phishing, P(phishing) = 0.02. If 60% of emails containing the phrase "urgent wire transfer" are phishing, P(phishing | "urgent wire transfer") = 0.6. Knowing B changes the probability.

Model outputs are conditional probabilities. A classifier outputs P(label | input), and a language model outputs P(next word | all previous words), then picks or samples a word from those probabilities.

### Mean and standard deviation

The mean is the sum divided by the count: for (3, 5, 2, 6), it is 16 / 4 = 4.

The mean alone hides how spread out the values are. Two servers both average 100 ms per response:

```text
Server 1:  100, 100, 100, 100
Server 2:   50, 150,  50, 150
```

The standard deviation measures how far the values typically sit from the mean, in the same unit as the values. Server 1's values all equal the mean, so its standard deviation is 0 ms. Server 2's values are each 50 away from the mean, so its standard deviation is 50 ms. It is computed by squaring each value's distance from the mean, averaging the squares, and taking the square root of that average, which is called the variance.

[Standardization](/collections/ai-security/ai-datasets#standardization) measures each value in standard deviations from the mean, so that features in different units become comparable. A simple anomaly detector flags any value more than 3 standard deviations from the mean.

### Correlation

Correlation measures whether two features rise and fall together, on a scale from -1 to 1:

| Correlation | Meaning |
|---|---|
| 1 | both rise together, exactly on a straight line |
| 0 | no straight-line relationship |
| -1 | one falls as the other rises, exactly on a straight line |

![Three scatter plots of 40 points each. Left: points rise together, correlation 0.95. Middle: no pattern, correlation 0.01. Right: one falls as the other rises, correlation -0.96](/images/ai-math/correlation.svg)

Failed logins on four accounts, and the alerts each account raised:

| | Account 1 | Account 2 | Account 3 | Account 4 |
|---|---|---|---|---|
| Failed logins | 1 | 2 | 3 | 4 |
| Alerts | 2 | 4 | 5 | 9 |

`np.corrcoef` gives a correlation of 0.96: the two rise together, almost on a straight line. It does not say that failed logins cause alerts. Something else could drive both.

Before training, correlation finds features that copy each other. Two features with a correlation near 1 carry almost the same information, and one of them can usually be dropped (see the assumptions in [Logistic Regression](/collections/ai-security/ai-logistic-regression#assumptions)).
