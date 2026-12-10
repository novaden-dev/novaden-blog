---
title: "Clean Label Attacks"
slug: ai-clean-label
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-11-15T00:00:00+03:00
description: "Poisoning a model with training examples whose labels are all correct: legitimate mail crafted to look like a target spam message to a spam filter, how far that moves a linear model and a flexible one, feature collisions against image classifiers, and checking training rows against their neighbors."
---

## Introduction

[Label Flipping](/collections/ai-security/ai-label-flipping) changes the labels of training examples. A clean label attack leaves every label correct. The attacker changes the features of some training examples instead, or creates new examples, so that a person reviewing them would still give them the label they carry. These crafted training examples are called poisons. A poison is harmless to anyone who reads or views it. It does damage only as training data, by teaching the model the wrong class for the target's features.

Most clean label attacks are targeted. The attacker picks one input, the target, and wants the deployed model to put it in the wrong class. Most of what the model does stays the same, so overall test metrics barely show the attack, and checking the training labels finds nothing wrong because every label is correct.

Like label flipping, this is data poisoning at the collection stage of the pipeline (see [AI Data Pipelines](/collections/ai-security/ai-data-pipeline)).

## Poisoning the Spam Filter with Legitimate Mail

The example is the spam filter from AI Data Pipelines, retrained every week on mail labeled spam or not spam.

The target is a phishing message the attacker plans to send in a later campaign. The poisons are legitimate messages, such as a real newsletter or a real order confirmation, that any reviewer would label "not spam". The attacker writes them to share as much as possible with the target in the features the filter uses:

| | Target, sent later | Poison, sent now |
|---|---|---|
| Sender domain | `parcel-notice.example` | `parcel-notice.example` |
| Link | `parcel-notice.example/track` | `parcel-notice.example/track` |
| Unusual words | "held parcel", "redelivery fee" | "held parcel", "redelivery fee" |
| What it asks | Pay a fee and enter card details | Nothing: a newsletter about delivery options |
| Correct label | Spam | Not spam |

The attacker sends the poisons to accounts they control, or to ordinary users, over a few weeks. Nobody reports them, because they are legitimate, and they go into training with the correct label "not spam". The retrained filter learns that messages with those features are legitimate. When the campaign starts, the target arrives with the same features and is delivered to the inbox.

![A timeline over four weeks. Weeks 1 to 3: the attacker sends legitimate look-alike mail, the poisons, to accounts they control or to ordinary users. Nobody reports it, because it is legitimate. The weekly retraining takes it in with the correct label not spam, and the filter learns that the sender domain, link and words are legitimate. Week 4: the campaign starts, and the target phishing message, which has the same features, is delivered to the inbox. A note below: no Not spam reports are needed, so limits on reports per account and monitoring of reports do not see the attack.](/images/ai-clean-label/timeline.svg)

Compared with flipping labels through the report button, this needs no reports at all. A defense that limits how many reports one account can send, or watches for unusual "Not spam" reports, does not see it.

## How the Poisons Move the Boundary

The feature space is the space in which each message is a point, placed by its feature values. In the feature space, the poisons are at or right next to the target, and they carry the label the attacker wants for the target. To fit those rows, the model has to classify the area around the target as legitimate. How it does that depends on the shape of boundary the model can draw:

![Three rows of messages laid out from looks legitimate on the left to looks like spam on the right, with a bar for the boundary: left of it goes to the inbox, right of it to the spam folder. The target is a large spam diamond with blue poison circles around it. Linear model, target near the boundary: the bar moves from its old dashed position past the target, so the target and the spam messages at the edge of the spam are delivered to the inbox. Linear model, target deep in the spam: the bar moves only a little and the target stays in the spam folder. Flexible model, target anywhere: the bar stays where it was, and a small bubble around the target and the poisons is classified as legitimate, so the target is delivered and every other message keeps its class.](/images/ai-clean-label/boundary.svg)

### Linear models

Logistic regression can only draw one straight boundary. To put the target on the legitimate side, it has to move the whole line, which also moves every spam message between the old line and the new one to the legitimate side. Those spam messages carry correct spam labels, and each one on the wrong side adds a penalty to the loss, as described in [Label Flipping](/collections/ai-security/ai-label-flipping#confident-disagreement-costs-the-most). The line moves only until the penalty from those spam messages outweighs the penalty from the poisons.

A target close to the boundary flips with a few poisons. A target deep inside the spam cluster stays spam, even with many poisons, because the line would have to cross a large part of the spam cluster. Against a linear model, the attacker therefore makes the target as legitimate-looking as possible to begin with, so that it starts near the boundary.

### Flexible models

A decision tree, a k-nearest neighbors model (which classifies a message by the labels of the training messages closest to it) or a neural network can draw a boundary with small islands. A few poisons placed very close to the target are enough for the model to classify a small island around them as legitimate, wherever the target is, and the rest of the boundary stays where it was. Accuracy on a clean test set does not change.

The poisons have to be very close to the target. If they are slightly off, the model draws its small island around the poisons and the target stays outside it.

### Code

The two functions below build poisons for each kind of model. `X` holds one row of feature values per message, and `y` holds its label: 0 for legitimate, 1 for spam. The target is a spam message, and the attacker wants the model to put it in class 0. The poisons are rows of class 0, and neither function changes their labels. The functions only change their feature values.

For a linear model, the poisons do not have to be on the target. It is enough to take the legitimate rows closest to the target and push each one a short distance across the boundary, onto the spam side. To put those rows back on the legitimate side, the model moves the line further into the spam side, and a target very close to the line ends up on the legitimate side with them:

```python
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import NearestNeighbors

def push_across_boundary(X, y, target, poison_class=0, n_poison=12, distance=0.4):
    # Train a model the same way as the victim's, to find where the boundary is
    model = LogisticRegression().fit(X, y)

    # The weight vector points across the boundary, toward the class 1 (spam) side
    w = model.coef_[0]
    # Push away from the poison class's own side
    direction = w if poison_class == 0 else -w
    # Scale the direction to length 1, so `distance` is the real distance moved
    direction = direction / np.linalg.norm(direction)

    # Positions of all rows in the poison class
    rows = np.where(y == poison_class)[0]
    # Find the n_poison rows of that class closest to the target
    finder = NearestNeighbors(n_neighbors=n_poison).fit(X[rows])
    _, nearest = finder.kneighbors(target.reshape(1, -1))
    # kneighbors counts within the subset; map back to positions in X
    chosen = rows[nearest[0]]

    X_poisoned = X.copy()                      # keep the original data intact
    X_poisoned[chosen] += distance * direction  # push the chosen rows across the boundary
    return X_poisoned, y, chosen                # y is returned unchanged: no label changes
```

`distance` has to be large enough for the rows to cross the boundary. Rows that stay on their own side are already classified correctly, so they add almost no penalty and do not move the line. `distance` is measured in feature units, so the features should be [standardized](/collections/ai-security/ai-datasets#standardization) first, so that one value means the same distance along every feature. More rows and a longer push move the boundary further, but against a linear model this only flips targets the model was already unsure about. A target the model scores 90% spam stays spam.

For a flexible model, the poisons have to be very close to the target, so this version places the chosen rows on the target itself:

```python
def place_on_target(X, y, target, poison_class=0, n_poison=10, seed=0):
    rng = np.random.default_rng(seed)  # random numbers, the same on every run

    # Positions of all rows in the poison class
    rows = np.where(y == poison_class)[0]
    # Distance from each of those rows to the target
    distance = np.linalg.norm(X[rows] - target, axis=1)
    # The n_poison closest rows need the smallest change
    chosen = rows[np.argsort(distance)[:n_poison]]

    X_poisoned = X.copy()  # keep the original data intact
    # Move each chosen row onto the target, plus a little noise
    # so the rows are not exact copies of each other
    X_poisoned[chosen] = target + rng.normal(0, 0.05, size=(n_poison, X.shape[1]))
    return X_poisoned, y, chosen  # y is returned unchanged
```

Both versions have a limit. They change the feature values directly, and here the feature values are the whole input. Moving a row far enough changes what the row is, and a reviewer looking at it would no longer agree with its label. Real clean label attacks rely on the difference described in the next section.

## Inputs and Features

A person labels an example by looking at the input: the text of an email, or an image. The model sees the features computed from that input. A clean label attack keeps the input close enough to its original form that a person still gives it the correct label, and moves its features as close as possible to the target's.

![Two rows, each comparing what the reviewer sees with what the model sees. Spam filter: the poison is a legitimate email the attacker wrote. The reviewer sees an ordinary delivery newsletter and labels it not spam, which is correct; the model sees word, link and sender counts, and in that feature space the newsletter is right next to the target phishing message, inside the spam group. Image classifier: the poison is a real dog photo the attacker altered. The reviewer sees a photo of a dog with pixel changes too small to notice and labels it dog, which is correct; the model sees the 2,048 numbers ResNet50 computes, and there the photo is on top of the target image from another class. The poison's label is correct for what the reviewer sees, and the poison is right on the target in what the model sees.](/images/ai-clean-label/inputs-features.svg)

For the spam filter, the features are counts of words, links and senders. The poison newsletter stays a legitimate newsletter to a reader even when it contains the target's domain and phrases, but in the filter's features it is next to the target.

For an image classifier, the features are the numbers a neural network computes from the pixels, such as the 2,048 numbers ResNet50 produces for each image in [CNNs](/collections/ai-security/ai-cnns). Pixel changes too small for a person to notice can move those numbers a long way. Shafahi et al. described this in 2018 as a feature collision, in the paper "Poison Frogs!": take an image of the class the attacker wants, such as a dog, and change its pixels until the network's features for it are almost the same as for the target image. The poison still looks like the same dog and is correctly labeled dog. After training, the target is classified as dog too.

[Transfer learning](/collections/ai-security/ai-cnns#transfer-learning) with frozen layers is especially exposed, because the attacker can compute the features with the same public pretrained network the victim uses, and those features do not change during training. In the paper's experiments, a single poison image was often enough in that setting. When the whole network is trained, the features change during training, and the attack needed many more poisons.

## Remediation

Clean label attacks pass any check of the labels, so the defenses look at where each training example is in the feature space and where it came from.

- Compare each training row with its nearest neighbors in the feature space, and leave out rows whose label disagrees with most of their neighbors. Sending these rows to a reviewer does not help, because a poison's label is correct and the reviewer agrees with it. The check also removes some real legitimate mail that looks like spam, such as genuine delivery notices, so the model loses a few borderline examples. The number of neighbors compared has to be larger than the number of poisons placed together, otherwise each poison's nearest neighbors are the other poisons and the check passes them. For a neural network, compare rows by the features the network computes, since the poisons look normal in the raw pixels.
- Look for groups of very similar training rows from new or related sources. Poisons are often several near-copies placed around the same point.
- Record where every training example came from, and limit how much data from new senders or new sources can enter one retraining run.
- Avoid fine-tuning a model on data from untrusted sources when the layers below are frozen and public, since the attacker can compute the exact features the model uses.
- Test retrained models on known high-risk messages, such as past phishing campaigns aimed at the same users, as well as on overall metrics, since a targeted attack leaves overall metrics almost unchanged.
