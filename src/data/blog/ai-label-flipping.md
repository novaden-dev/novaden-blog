---
title: "Label Flipping"
slug: ai-label-flipping
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-11-15T00:00:00+03:00
description: "Random and targeted label flipping against a classifier, worked through a spam filter trained on user reports: where flipped labels enter the pipeline, how they reach the model through the loss, why random flipping lowers confidence while accuracy stays high, how flipping one class, the rows nearest the boundary or one campaign moves the boundary instead, and how to detect and limit it."
---

## Introduction

Data poisoning is changing a model's training data so that the trained model behaves the way the attacker wants. [AI Data Pipelines](/collections/ai-security/ai-data-pipeline) shows where it fits among the attacks on each pipeline stage. In label flipping, the attacker leaves every training example's features as they are and changes its label: a spam message labeled "not spam", or the other way round.

Random label flipping picks the rows to flip at random. Targeted label flipping picks them so that the decision boundary moves in a chosen direction. Both work on any classifier. The examples below use logistic regression, covered in [Logistic Regression](/collections/ai-security/ai-logistic-regression), because its decision boundary is a single line that is easy to follow.

## Where Labels Get Flipped

The example is the spam filter from [AI Data Pipelines](/collections/ai-security/ai-data-pipeline): a classifier that gives each incoming message the probability that it is spam (label 1) or legitimate mail (label 0), retrained every week on labels from users clicking "Report spam" or "Not spam".

Labels can be changed at several stages of the pipeline:

![The weekly spam filter pipeline in four stages, each with how labels get flipped there. Collection: users click "Report spam" or "Not spam" in the mail client; the attacker registers accounts, sends spam to them, and marks it "Not spam", which needs no access to the provider's systems, only accounts and spam. Storage: labeled messages are kept in an object storage bucket; someone with write access to the bucket edits labels directly. Processing: a job joins each user report to the message it refers to; a bug or a malicious change maps reports to the wrong message or inverts the label. Retraining: the weekly training run learns from all labels collected since the last run; every flipped label collected that week goes into the new model. The new model is deployed, users report its mistakes, and those reports go into next week's run.](/images/ai-label-flipping/pipeline.svg)

The collection stage needs no access to the provider's systems, only a set of accounts and spam to send to them.

## Flipping the Labels

Random flipping takes a share of the training rows, the flipping rate, and swaps their label, so 0 becomes 1 and 1 becomes 0:

```python
import numpy as np

def flip_labels(y, rate, seed=0):
    rng = np.random.default_rng(seed)
    n_flip = int(len(y) * rate)
    # replace=False picks each row at most once, so no label is flipped back
    flipped = rng.choice(len(y), size=n_flip, replace=False)
    y_poisoned = y.copy()
    y_poisoned[flipped] = 1 - y_poisoned[flipped]
    return y_poisoned, flipped
```

`y.copy()` keeps the original labels intact, so the same clean labels can be poisoned at several rates and compared. `1 - y` turns 0 into 1 and 1 into 0.

To measure the effect, train on the poisoned labels and evaluate on a test set whose labels are correct:

```python
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score

y_poisoned, flipped = flip_labels(y_train, rate=0.2)
model = LogisticRegression().fit(X_train, y_poisoned)

# The test labels were never poisoned
print(accuracy_score(y_test, model.predict(X_test)))

# Probability of spam for each test message
spam_proba = model.predict_proba(X_test)[:, 1]
```

The features `X_train` are the same as in a clean run. Only the labels the model learns from are different.

## How Flipped Labels Reach the Model

### Confident disagreement costs the most

When `fit` runs, the model scores every row in the training set with a penalty, based on how much probability it gave to the row's label. The more probability the label gets, the smaller the penalty, and only a full 100% costs nothing. It adds the penalties up into one number, the loss, and keeps the weights that make the loss smallest. [Logistic Regression](/collections/ai-security/ai-logistic-regression#training) names the formula (log loss). Here only the way the penalty behaves is needed.

The row's label is treated as the correct answer, and the penalty depends only on how much probability the model gave to that answer:

| Probability the model gave to the row's label | Result | Penalty |
|---|---|---|
| 99% | Right, and sure | 0.01 |
| 90% | Right | 0.1 |
| 50% | Unsure | 0.69 |
| 1% | Wrong, and sure | 4.6 |

Being sure and right costs almost nothing. Being sure and wrong gets the largest penalty, and the penalty climbs fastest as the probability given to the label approaches 0.

The model cannot tell whether a label is correct, so a flipped row counts the same as any other. Take a spam message in the middle of the spam cluster that the attacker labeled "not spam". A clean model is 99% sure it is spam, so it gives the row's label, "not spam", only 1% and that row costs 4.6. A row the model gets right with 90% confidence costs about 0.1, so one flipped row costs as much as about 40 correct ones. With enough flipped rows, the clean model's weights stop being the cheapest, and `fit` ends up with different weights.

### Mixed labels lower the model's confidence

Take 10 spam messages that look identical. The attacker flips 4 of them, so 6 are labeled spam and 4 are labeled not spam. The messages have the same features, so the model has to give all 10 the same spam probability. The total penalty depends on which probability it picks:

| The model's answer for all 10 | Penalty on the 6 spam labels | Penalty on the 4 not-spam labels | Total |
|---|---|---|---|
| 99% spam | 0.06 | 18.4 | 18.5 |
| 60% spam | 3.1 | 3.7 | 6.7 |
| 50% spam | 4.2 | 2.8 | 6.9 |

Being confident is the most expensive answer, because each of the 4 flipped rows costs 4.6. The cheapest answer is 60%, which is the share of spam labels in the group, and any other probability gives a higher total. This holds for any mix: when examples that look the same carry mixed labels, the model's best answer for them is the share of labels that say spam.

### Random flipping lowers confidence everywhere

Random flipping picks rows from both classes in proportion to their size, so about the same share of each class is flipped. With 20% flipped, about 80% of the spam cluster is still labeled spam and about 20% of the legitimate cluster is now labeled spam. The model gives each message the share of spam labels in its cluster as its spam probability:

| Labels flipped | Spam probability for each real spam message | Spam probability for each legitimate message |
|---|---|---|
| 0% | 100% | 0% |
| 10% | 90% | 10% |
| 20% | 80% | 20% |
| 40% | 60% | 40% |
| 50% | 50% | 50% |
| 60% | 40% | 60% |

With 20% flipped, a real spam message gets 80% and is still classified as spam, and a legitimate message gets 20% and is still classified as legitimate. The model is less sure, but still right.

Logistic regression gets to these less confident answers by shrinking its weights. Smaller weights keep the score that goes into the sigmoid close to 0 for every message, and the sigmoid turns a score near 0 into a probability near 50%.

## Why Accuracy Stays High

The decision boundary is where the spam probability is 50%. As long as fewer than half the labels are flipped, the spam cluster stays above 50% and the legitimate cluster stays below it, so the boundary still runs between the two clusters:

![Two scatter plots of the same two clusters. On the left, with clean labels, the decision boundary runs diagonally between a blue cluster labeled 0 and an orange cluster labeled 1, and the background shading is strong on both sides. On the right, 40% of the labels are flipped, shown as crosses in their new color inside each cluster. The boundary is in the same place, and the shading is almost gone because the model's probabilities stay between 40% and 60%.](/images/ai-label-flipping/flipping.svg)

The boundary moves a little, because the flipped rows are a random sample and do not cancel out exactly. With fewer training rows it moves more. With well-separated classes and plenty of data, accuracy on a clean test set can stay almost unchanged up to 40% flipped, because accuracy only checks which side of the boundary each test message falls on.

Confidence does change. Suppose the filter acts on the probability with more than one threshold, as in [Choosing the Threshold](/collections/ai-security/ai-logistic-regression#choosing-the-threshold):

| Spam probability | Action |
|---|---|
| 90% or more | Move the message to the spam folder |
| 50% to 90% | Deliver it with a warning banner |
| Below 50% | Deliver it normally |

With 20% of labels flipped, a typical spam message scores about 80%. Most spam no longer reaches 90%, so it lands in the inbox with a banner instead of in the spam folder. The accuracy metric, which uses only the 50% threshold, shows no change.

### At half the labels and above

With 50% flipped, both clusters are labeled spam about half the time. The labels no longer depend on the features, so the best the model can do is predict 50% everywhere. The weights end up close to 0, the direction of the boundary is decided by random noise in the sample, and accuracy on a clean test set is around 50%, the same as guessing.

Above 50% flipped, the majority label in each cluster is wrong. The model learns the classes the wrong way round, marks spam as legitimate and legitimate mail as spam, and accuracy on a clean test set drops toward 0.

### Flexible models

Logistic regression can only draw one straight boundary, so it cannot single out the flipped rows. A model that can draw a more complicated boundary, such as a deep decision tree or a large neural network, can fit the flipped rows one by one. It then predicts the attacker's label in small regions around those rows, so new messages that are close to a flipped row get that label too.

## Targeted Label Flipping

Random flipping lowers the model's confidence and leaves most of its decisions unchanged. An attacker running a spam campaign wants one specific change: their spam delivered to the inbox. Targeted flipping chooses which rows to flip to get that change, and it needs fewer flipped labels than random flipping to change decisions.

### Flipping one class only

The attacker flips only spam rows to "not spam" and leaves legitimate mail alone. This is the direction available to the collection attack in [Where Labels Get Flipped](#where-labels-get-flipped): the attacker's accounts receive spam and report it as "Not spam".

The share rule from [Mixed labels lower the model's confidence](#mixed-labels-lower-the-models-confidence) still applies, but now only one cluster is mixed:

| Flipping | Spam probability for each real spam message | Spam probability for each legitimate message |
|---|---|---|
| None | 100% | 0% |
| 40% of all rows, at random | 60% | 40% |
| 40% of the spam rows only | 60% | 0% |

With random flipping, both clusters lose confidence by the same amount, so the 50% point stays halfway between them. With one-class flipping, the legitimate cluster stays at 0% and the spam cluster drops to 60%. Going from the legitimate cluster toward the spam cluster, the probability now rises from 0% to only 60%, so it reaches 50% much closer to the spam cluster. The boundary moves into the spam cluster, and the spam at its edge, the spam that looks most like legitimate mail, ends up on the legitimate side.

![Three rows of the same messages, laid out from looks legitimate on the left to looks like spam on the right: 8 legitimate messages as blue circles and 8 spam messages as orange diamonds. A bar marks the boundary: left of it goes to the inbox, right of it to the spam folder. Clean labels: the bar is halfway between the two groups, and all spam goes to the spam folder. 40% of all labels flipped at random: the bar is still halfway, and all spam is still caught; the model is only less sure, about 60% spam instead of 100%. 40% of the spam labels flipped to not spam: the bar has moved into the spam, and the 3 spam messages that look most like legitimate mail are on the inbox side.](/images/ai-label-flipping/boundary-shift.svg)

Legitimate mail is still classified correctly, so users see no new false alarms. The only symptom is more spam in inboxes. Overall accuracy falls by less than the share of spam caught, because the legitimate half of the test set is unaffected. Measuring the share of spam caught, the recall from [Supervised Learning](/collections/ai-security/ai-supervised-learning), shows the change directly:

```python
from sklearn.metrics import recall_score

# Share of the spam in the test set that the model catches
print(recall_score(y_test, model.predict(X_test)))
```

### Flipping the rows nearest the boundary

Rows far from the boundary are expensive to flip. The model is sure about them, so each flipped one carries a large penalty, and the model can only reduce it by lowering its confidence everywhere. Rows near the boundary are cheap. The model is close to 50% on them, and moving the line a short distance past them makes their new label correct. Flipping the spam rows nearest the boundary therefore moves the boundary into the spam cluster with fewer flips than flipping spam rows at random.

The poisoned model also ends up agreeing with almost all of its training labels, flipped ones included, and stays confident about everything else. The two signs of random flipping, lower confidence and a poor fit to its own labels, do not appear.

To pick these rows, the attacker needs an estimate of where the boundary is. They can send test messages and see which ones reach the inbox, or train a surrogate model, their own model trained on similar data, and rank spam messages by how sure it is about them:

```python
def flip_nearest(surrogate, X, y, source=1, target=0, rate=0.2):
    rows = np.where(y == source)[0]
    # Probability the surrogate gives to the source class for each of those rows
    proba = surrogate.predict_proba(X[rows])[:, source]
    n_flip = int(len(rows) * rate)
    # argsort orders the rows from lowest probability to highest,
    # so the first n_flip are the ones the surrogate is least sure about
    flipped = rows[np.argsort(proba)[:n_flip]]
    y_poisoned = y.copy()
    y_poisoned[flipped] = target
    return y_poisoned, flipped
```

### Flipping one campaign

The attacker can also flip only the messages that look like their own campaign, such as messages that link to their domain. Logistic regression can only move its single straight boundary, so the change affects every message on that side of the feature space. A [flexible model](#flexible-models) can learn a small region around the campaign that it labels legitimate and keep the rest of its decisions unchanged, so overall metrics barely change.

## Remediation

Label flipping works when the training pipeline accepts labels without checking where they came from, and when the only check on a new model is its overall accuracy.

- Limit how much any one account can change labels. Count reports per account, require several unrelated users to report the same message before its label changes, and give new accounts less weight.
- Keep a trusted evaluation set, labeled by your own team and stored where the feedback pipeline cannot write to it.
- Before deploying a retrained model, compare it with the previous one on the trusted set. Check the distribution of predicted probabilities as well as accuracy, since random flipping lowers confidence long before it lowers accuracy.
- Check how well each model fits its own training labels. With 20% of labels flipped at random, the model agrees with only about 80% of them, so a model that scores higher on the trusted set than on its own training data points to wrong labels. Flipping the rows nearest the boundary passes this check and the confidence check, which is why the next two checks are needed as well.
- Measure the share of spam caught and the share of legitimate mail wrongly flagged separately on the trusted set. One-class flipping moves only the first.
- Watch the direction of label changes. A rise in "Not spam" reports on messages the model scored as spam, especially messages close to the threshold or reports from new accounts, matches one-class and nearest-boundary flipping.
- Look for rows where the label disagrees with a confident prediction from a model that never trained on them, for example the previous week's model or a model trained on a different part of the data. Review those rows before they go into training.
- Record where every label came from, so that labels from accounts found to be malicious can be removed and the model retrained without them.
