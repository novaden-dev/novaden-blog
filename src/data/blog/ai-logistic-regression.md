---
title: "Logistic Regression"
slug: ai-logistic-regression
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-11-07T00:00:00+02:00
description: "How logistic regression turns a weighted sum into a class probability: the sigmoid, reading weights as odds, the decision boundary as a hyperplane, choosing a threshold, training with log loss, and the assumptions it needs, worked through a password-attack detector."
---

## Introduction

Logistic regression is a classification model. It predicts the probability that an example belongs to a class, such as "this login source is attacking", and a threshold turns that probability into a yes or no. Despite the name, it is not used to predict quantities such as a price or a count: the "regression" comes from the weighted sum inside it, which it shares with [Linear Regression](/collections/ai-security/ai-linear-regression).

The running example is a detector for password attacks. For each source IP, it looks at two features over the last 10 minutes:

- **Failed logins** from that source
- **Usernames**: the number of distinct usernames that source tried

A user who mistypes their password fails once or twice with one username. Brute force fails many times. Password spraying tries a few common passwords against many usernames.

## From a Weighted Sum to a Probability

### Why a straight line does not work

Labeling attacks as 1 and benign sources as 0, then fitting linear regression, gives a line that predicts numbers like -0.3 or 1.4 for sources far from the training data. Neither is a probability. A single source with 500 failed logins would also tilt the whole line toward itself, shifting predictions for every ordinary source.

### The sigmoid

Logistic regression keeps the weighted sum from linear regression, called the score (often written $$z$$):

```text
score = w1 × failed logins + w2 × usernames + b
```

The score can be any number, such as -50, 0.8 or 300, so it is not a probability yet. The sigmoid from [Math for Machine Learning](/collections/ai-security/ai-math) turns it into one, squeezing any score into the range 0 to 1:

| Score | Probability of attack |
|---|---|
| -6 | 0.002 |
| -2 | 0.12 |
| 0 | 0.5 |
| +2 | 0.88 |
| +6 | 0.998 |

- **A score of 0** gives exactly 0.5: the model cannot tell.
- **A positive score** gives more than 0.5, and the larger the score, the closer the probability gets to 1, without reaching it.
- **A negative score** gives less than 0.5, getting closer to 0.
- **The curve is symmetric**: a score of +2 gives 0.88 and -2 gives 0.12, which is 1 - 0.88.

Plotted against the score, the probability forms an S shape: flat near 0, a steep rise around a score of 0, and flat near 1. The formula behind it is `1 / (1 + e^(-score))`, where `e` is a fixed number, about 2.718. Other formulas also draw an S shape. This one is used because it makes each weight multiply the odds of an attack by a fixed amount, as the next section shows. scikit-learn computes it, so you only read the results.

Suppose training produced the weights w1 = 0.3, w2 = 0.8 and b = -6:

| Source | Failed logins | Usernames | Score | Probability of attack |
|---|---|---|---|---|
| User who forgot a password | 5 | 1 | 1.5 + 0.8 - 6 = -3.7 | 0.024 |
| Brute force against one account | 20 | 1 | 6 + 0.8 - 6 = 0.8 | 0.69 |
| Password spraying | 2 | 7 | 0.6 + 5.6 - 6 = 0.2 | 0.55 |
| Brute force plus spraying | 12 | 6 | 3.6 + 4.8 - 6 = 2.4 | 0.92 |

The bias is the score before any feature adds to it: -6, a probability of 0.002 in the sigmoid table. The features have to push the score a long way up before the source looks like an attack.

### Reading the weights as odds

Odds are the chance of an attack divided by the chance of no attack. A probability of 0.8 gives odds of 0.8 ÷ 0.2 = 4, often said as "4 to 1".

Adding one username to two sources from the table above:

| Source | Score | Probability of attack | Odds of attack |
|---|---|---|---|
| User who forgot a password | -3.7 | 0.024 | 0.024 ÷ 0.976 = 0.025 |
| The same, with one more username | -3.7 + 0.8 = -2.9 | 0.052 | 0.052 ÷ 0.948 = 0.055 |
| Password spraying | 0.2 | 0.55 | 0.55 ÷ 0.45 = 1.2 |
| The same, with one more username | 0.2 + 0.8 = 1.0 | 0.73 | 0.73 ÷ 0.27 = 2.7 |

The probabilities come from the sigmoid, the same way as in the table above. The odds are the probability divided by 1 minus the probability.

The same extra username raises the first probability by 0.028 and the second by 0.18, so the probability cannot say how much one username counts. The odds can: both go up 2.2 times, from 0.025 to 0.055 and from 1.2 to 2.7.

Each weight works this way, wherever the source starts:

- **One more username** (weight 0.8): the odds multiply by 2.2.
- **One more failed login** (weight 0.3): the odds multiply by 1.35, a rise of 35%.

scikit-learn gives you the weights, and `np.exp(model.coef_)` turns them into these multipliers. In this model, one new username is stronger evidence of an attack than one more failed login.

### Training

Logistic regression is not trained with least squares. It is trained with log loss, also from the math note: each example costs more the lower the probability the model gave its correct class. Giving the correct class 0.9 costs 0.11, and giving it 0.1 costs 2.30, the two values marked on the log-loss figure in the math note. There is no direct formula for the best weights, so training starts from a guess and adjusts the weights step by step to lower the total loss, as in the training loop from Supervised Learning. The program that runs these steps is called the solver. scikit-learn's default solver is `lbfgs`, a faster relative of gradient descent.

scikit-learn's `LogisticRegression` is regularized by default, with an L2 penalty. [Regularization](/collections/ai-security/ai-supervised-learning#regularization) adds a charge for large weights during training: `training score = mistakes + strength × size of the weights`. The strength is a setting you choose, and it decides how much large weights cost compared with mistakes. At strength 0, training only counts mistakes, and the weights can grow as large as they like. At a high strength, training keeps the weights small, even if that means a few more mistakes.

`LogisticRegression` asks for `C` instead of the strength. `C` is 1 divided by the strength, so it works the opposite way: `C=10` is a strength of 0.1 (weak), and `C=0.01` is a strength of 100 (strong). The default is `C=1`.

| `C` | Strength | Effect on the weights | Risk |
|---|---|---|---|
| 0.01 | 100 | Kept close to 0 | Underfitting: even the features that separate the classes get small weights |
| 100 | 0.01 | Allowed to grow large | Overfitting: a feature that happens to appear in a few training rows of one class, such as a subnet seen in only three attack rows, gets a large weight |

`C` is chosen on a [validation set](/collections/ai-security/ai-supervised-learning#validation-set) or with a [grid search](/collections/ai-security/ai-tools#grid-search). Its effect is multiplicative, so the candidates are usually spaced by a factor of 10, such as 0.1, 1, 10 and 100.

`max_iter` limits how many steps the solver takes, 100 by default. On text features with tens of thousands of columns, 100 steps may not be enough. scikit-learn then shows a `ConvergenceWarning`, and the weights are not fully trained. `max_iter=1000` or more avoids this.

## The Decision Boundary

### A line in two dimensions

With a threshold of 0.5, the model flags a source when its probability of attack is at least 0.5. The sigmoid table gives exactly 0.5 at a score of 0, so the decision boundary is every source whose score is exactly 0:

```text
0.3 × failed logins + 0.8 × usernames - 6 = 0
```

With two features that is a straight line. Some points on it:

| Usernames | Failed logins needed to reach the line |
|---|---|
| 1 | about 17 |
| 5 | about 7 |
| 7 | 1 or 2 |

Sources above and to the right of the line score above 0 and are flagged:

![Login sources plotted by failed logins and distinct usernames. A straight line, the decision boundary where the score is 0 and the probability 0.5, splits the plot into a lower-left half that is not flagged and an upper-right half that is flagged. Not flagged: the user who forgot a password (0.024) and the slowed-down brute force (0.06), an attack the model misses. Flagged: password spraying (0.55), brute force (0.69), brute force plus spraying (0.92), and an admin testing 5 accounts (0.73), a benign source flagged by mistake. An arrow at one username runs from brute force at 20 failed logins back to 8 failed logins, crossing the line](/images/ai-logistic-regression/boundary.svg)

The further a source is from the line, the more confident the model is: brute force plus spraying (0.92) sits further into the flagged side than password spraying (0.55). Two sources sit on the wrong side. The admin testing 5 accounts is benign but flagged, and the slowed-down brute force is an attack that is not flagged. The model draws one straight cut, and real data does not split perfectly.

### Hyperplanes

With more features the boundary keeps the same shape in more dimensions:

| Features | Boundary |
|---|---|
| 2 | a line |
| 3 | a flat plane |
| 4 or more | a hyperplane: the same flat cut, in more dimensions than can be drawn |

Logistic regression can only draw one straight cut. That fails when attacks sit on both sides of normal traffic. Take the seconds between login attempts from one source:

| Seconds between attempts | Typical source |
|---|---|
| Under 1 | A script: attack |
| 5 to 60 | A person retyping a password: benign |
| Over 600 | A low-and-slow attack |

The feature gets one weight. A positive weight means "the longer the gap, the more likely an attack", and a negative weight means the opposite. Neither can say "very short and very long gaps are both suspicious". The fix is new features that carry the pattern, such as two yes/no features, "gap under 1 second" and "gap over 10 minutes", each with its own weight.

### Evading the boundary

The boundary is also what an attacker works against. A detector with a fixed boundary tells an attacker exactly how to stay under it. Running the same brute force at 8 failed logins per 10 minutes instead of 20 gives:

| Source | Failed logins | Usernames | Score | Probability of attack |
|---|---|---|---|---|
| Brute force against one account | 20 | 1 | 6 + 0.8 - 6 = 0.8 | 0.69 |
| The same brute force, slowed down | 8 | 1 | 2.4 + 0.8 - 6 = -2.8 | 0.06 |

The attack is the same, only slower, and the probability drops from 0.69 to 0.06. The arrow in the figure above shows this move. This is the "low and slow" pattern, and it is an [evasion attack](/collections/ai-security/ai-evasion): moving an input across the decision boundary with the smallest change that works. Attacks on larger models follow the same idea with more features.

## Choosing the Threshold

0.5 is only the default threshold. Changing it moves the line in the figure without tilting it. A threshold of 0.2 moves it toward the lower left, so more sources are flagged, and 0.9 moves it toward the upper right. [Supervised Learning](/collections/ai-security/ai-supervised-learning) covers the trade-off: a lower threshold catches more attacks (higher recall) and raises more false alarms (lower precision).

One model can serve several thresholds at once, each tied to an action:

| Threshold | Action | Reasoning |
|---|---|---|
| 0.2 | Raise an alert for an analyst | A false alarm costs a few minutes of review |
| 0.5 | Require CAPTCHA or MFA for that source | A false alarm adds friction for a real user |
| 0.9 | Block the source IP | A false alarm locks out real users, so only act when the model is confident |

The whole model, from features to action, for two sources from the source table above:

![Two login sources go through four steps: features, score, probability and action. Brute force plus spraying: 12 failed logins and 6 usernames give 0.3 × 12 = 3.6 plus 0.8 × 6 = 4.8 plus a bias of -6, a score of 2.4. The sigmoid turns it into a probability of 0.92, odds of about 11. It is above all three thresholds, so the source raises an alert, gets CAPTCHA or MFA, and is blocked. User who forgot a password: 5 failed logins and 1 username give 1.5 plus 0.8 minus 6, a score of -3.7, a probability of 0.024, odds of about 0.025. It is below 0.2, so there is no action and the user is not interrupted.](/images/ai-logistic-regression/flow.svg)

The threshold is a business decision about the cost of each mistake. The model only supplies the probability.

## More Than Two Classes

Each possible answer is called a class. The detector so far has two classes, attack and benign. To also say which kind of attack, it needs three: benign, brute force and spraying. Logistic regression only answers yes-or-no questions, so it is extended in one of two ways.

**One-vs-rest**: train one yes-or-no model per class, and pick the class whose model gives the highest probability. For one source, with made-up example values:

| Model | Probability for one source |
|---|---|
| Benign or not | 0.10 |
| Brute force or not | 0.70 |
| Spraying or not | 0.40 |

The source is labeled brute force. The probabilities come from three separate models, so they do not add up to 1.

**Softmax regression**, also called multinomial logistic regression: one model computes a score for each class, each with its own weights. Softmax, from [Math for Machine Learning](/collections/ai-security/ai-math), turns the scores into probabilities that add up to 1. A higher score gets a bigger share. With example scores of 0, 2 and 1, softmax gives:

| Class | Score | Probability |
|---|---|---|
| Benign | 0 | 0.09 |
| Brute force | 2 | 0.67 |
| Spraying | 1 | 0.24 |

The source is labeled brute force again.

## Assumptions

Logistic regression needs fewer assumptions than linear regression. The residuals do not need to be normal or have constant variance, because the model outputs probabilities instead of values scattered around a line. The features also do not need a straight-line relationship with the probability, only with the score.

The ones that remain:

**Independent examples.** Each row should be a separate observation. If the training data holds 100 rows from the same attacker, the model treats them as 100 separate attackers and gives that one attacker's pattern too much weight.

**Each feature moves the score by a fixed amount.** One more failed login always adds 0.3 to the score, whether it is the 2nd failure or the 51st. If going from 50 to 51 failures should mean much less than going from 1 to 2, replace the count with its logarithm, which squeezes large counts together: 10, 100 and 1000 become 1, 2 and 3.

**No copies of features.** Suppose the detector gets failed logins twice, once from the firewall log and once from the auth log. Both report the same number, so a source with 10 failures has 10 in each feature. Those 10 failures should add 3 to the score, and training can split that 3 between the two features in any way:

| Firewall weight | Auth-log weight | Score for 10 failures |
|---|---|---|
| 0.3 | 0 | 3 + 0 = 3 |
| 0.15 | 0.15 | 1.5 + 1.5 = 3 |
| 2.3 | -2.0 | 23 - 20 = 3 |

Every row gives the same score, so the predictions are the same, and training has no reason to pick one row over another. The weights can no longer be read as odds. The second row suggests each log counts half as much as it does, and the third says failures in the auth log make an attack less likely. Only the two weights together mean something. The same happens with near-copies, such as failed logins counted over 10 minutes and over 15 minutes. Keep one of the two features.

**Enough examples of the rarer class.** With 30 attacks and 20 features, the weights fit noise. A common rule of thumb is at least 10 examples of the rarer class per feature, so 20 features need at least 200 attacks.

One failure is specific to logistic regression. If a feature separates the classes perfectly in the training data, for example every attack in the sample used 5 or more usernames and no benign source did, training keeps increasing that weight forever, because a steeper sigmoid always lowers the loss a little more. The result is a model that is close to 100% confident on a pattern seen in a small sample. The figure shows the curve for a usernames weight of 1, 3 and 10, with the cut between 4 and 5 usernames. A source with 5 usernames gets 0.62, then 0.82, then 0.99:

![Probability of attack against distinct usernames tried. Benign training sources sit at 1 to 4 usernames with probability 0, attack sources at 5 to 9 with probability 1. Three sigmoid curves cross 0.5 at 4.5 usernames. With weight 1 the curve is a gentle S and a source with 5 usernames gets 0.62. With weight 3 it is steeper and gives 0.82. With weight 10 it is almost a vertical step and gives 0.99.](/images/ai-logistic-regression/separation.svg)
 Regularization, from Supervised Learning, stops this by making the growing weight cost something. scikit-learn regularizes by default, so this mostly shows up when `C` is set very large.
