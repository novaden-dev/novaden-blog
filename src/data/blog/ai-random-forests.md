---
title: "Random Forests"
slug: ai-random-forests
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-11-09T00:00:00+03:00
description: "How a random forest combines hundreds of decision trees: bootstrap samples, random feature subsets at each split, averaging the trees' probabilities, the main hyperparameters, feature importance and its limits, and what a forest costs. Worked on NSL-KDD network connections."
---

## Introduction

A random forest is a classifier made of many [decision trees](/collections/ai-security/ai-decision-trees), usually a hundred or more. Each tree is trained on a slightly different version of the data, and the forest's prediction combines all of their predictions. A model built from several models like this is called an ensemble.

A single tree is unstable: changing a few training rows can change its first split and, with it, the whole tree. Trees trained on different versions of the data make different mistakes. When one tree gets a connection wrong, most of the other trees usually get it right, so the combined prediction is still right.

The examples use [NSL-KDD](https://www.unb.ca/cic/datasets/nsl.html), a public intrusion detection dataset from the Canadian Institute for Cybersecurity. Each row is one network connection, described by 41 features such as the protocol, the service, the bytes sent in each direction, and how many connections went to the same destination host in the previous two seconds. Each row is labeled `normal` or with one of 39 attack names, grouped into four classes. The dataset comes as an official training set of 125,973 connections and a test set of 22,544. The training set contains:

| Class | Attacks | Rows |
|---|---|---|
| Normal | Ordinary traffic | 67,343 |
| DoS (denial of service) | Floods such as `neptune` (SYN flood) and `smurf` | 45,927 |
| Probe | Scans such as `nmap`, `satan` and `portsweep` | 11,656 |
| R2L (remote to local) | Gaining access from outside, such as `guess_passwd` and `warezmaster` | 995 |
| U2R (user to root) | Privilege escalation, such as `buffer_overflow` and `rootkit` | 52 |

Every accuracy in this note, except one at the very end, comes from the same split: the forest trains on 80% of the official training set and is tested on the other 20%, 25,195 connections it never saw during training. The split is [stratified](/collections/ai-security/ai-supervised-learning#stratified-splits): each class keeps the same share in both parts, so the 52 U2R connections split into 42 for training and 10 for testing. The official test set is used only once, at the end of [What Forests Need from the Data](#what-forests-need-from-the-data).

## Bootstrap Samples

Each tree trains on its own version of the training set, built by drawing rows at random. Picture the rows as numbered cards in a bag: draw a card, write down its row, and put the card back before the next draw. Repeat until you have drawn as many rows as the training set has. The result is a bootstrap sample. It has the same size as the training set, but because every card goes back into the bag, some rows are drawn two or more times and others not at all.

With a training set of 10 rows, numbered 1 to 10, three trees could get these samples:

| Tree | Bootstrap sample (10 draws) | Drawn more than once | Never drawn |
|---|---|---|---|
| 1 | 9, 7, 6, 3, 4, 1, 1, 1, 2, 9 | 1 (three times), 9 | 5, 8, 10 |
| 2 | 5, 6, 8, 10, 1, 2, 9, 10, 3, 4 | 10 | 7 |
| 3 | 9, 3, 2, 3, 5, 9, 5, 1, 4, 7 | 3, 5, 9 | 6, 8, 10 |

Each sample has the same size as the training set, but a different mix of rows. A row drawn three times counts three times in that tree's training. The trees learn from different data and come out different, which is what makes averaging them useful: trees trained on identical rows would all be the same.

In the small example, the trees drew 7, 9 and 7 different rows out of 10. On a large training set, the share settles at about 63%: each bootstrap sample contains about 63% of the different training rows, and the rest of its draws are repeats. Every tree sees a different 63% and misses the other 37%.

Training models on bootstrap samples and combining them is called bagging (bootstrap aggregating):

![A training set of rows 1 to 10 feeds three bootstrap samples of 10 draws each, the same samples as in the table above, with rows drawn more than once marked in orange. Tree 1's sample never drew rows 5, 8 and 10, tree 2's never drew 7, and tree 3's never drew 6, 8 and 10; these are their out-of-bag rows. Each sample trains one tree. For a new connection, trees 1 and 2 answer DoS and tree 3 answers Normal. The forest averages the three answers, DoS 2 of 3 or 67% and Normal 1 of 3 or 33%, and predicts DoS. A real forest has 100 or more trees, and each sample is as large as the whole training set.](/images/ai-random-forests/bagging.svg)

The rows a tree never drew are its out-of-bag rows, such as rows 5, 8 and 10 for tree 1 above. They work as a test set that needs no extra data: each row is predicted only by the trees that never trained on it, and the prediction is compared with the row's label. In the table, row 7 is predicted by tree 2 alone, row 8 by trees 1 and 3 together, and rows 1, 2, 3, 4 and 9, which every tree drew, are skipped. Each tree misses about 37% of the rows, so with 100 trees, each row is out-of-bag for about 37 of them. Every row then gets a prediction from the trees that never saw it.

The share of correct out-of-bag predictions is the out-of-bag score. scikit-learn computes it with `oob_score=True` and stores it in `oob_score_`:

```python
forest = RandomForestClassifier(
    oob_score=True,  # predict each row with the trees that never drew it
    n_jobs=-1,       # build the trees on all CPU cores
)
forest.fit(X_train, y_train)  # train the forest on the training set
forest.oob_score_             # share of out-of-bag predictions that were correct
```

The same NSL-KDD forest, measured in two ways:

| Method | Data used for the measurement | Accuracy |
|---|---|---|
| Held-out test set | 25,195 connections set aside before training, never used to train | 99.88% |
| Out-of-bag score | The 100,778 training connections, each one predicted only by the trees that never drew it | 99.87% |

The two results are almost the same, but the out-of-bag score does not need any rows set aside. It lets the forest train on every labeled row and still get a fair measurement. With 125,973 connections, setting 20% aside still leaves over 100,000 rows to train on. With a few hundred labeled samples, such as a small malware collection, every row set aside for testing is a row the model cannot learn from.

## Random Features at Each Split

Bootstrap samples alone still produce similar trees. If one feature separates the classes much better than the others, almost every tree splits on it first. A random forest also limits the choice at each split: the tree may only pick from a random subset of the features, drawn fresh for every split.

Bootstrap samples choose which rows a tree trains on. This second step chooses which features, the columns such as `src_bytes` or `flag_SF`, the tree may ask about. At each split, a tree does not look at all the features. It draws a few at random and picks the best question among those only. For the next split, it draws a new random group.

scikit-learn sets the size of the group with the `max_features` setting. By default, it is the square root of the number of features. NSL-KDD has 121 features after encoding, and 11 × 11 = 121, so each split picks the best question from 11 random features and ignores the other 110.

As a result, the 100 trees of the forest start with different questions. The most common first question is about `same_srv_rate`: the share of the connections to the same host in the previous two seconds that went to the same service as the current connection. Ordinary traffic keeps using one service, so its value is close to 1. A scan that probes many ports on one host has a low value. Even so, `same_srv_rate` is the first question in only 11 of the 100 trees.

## Combining the Trees

For a new connection, every tree predicts class probabilities, and the forest averages them. The class with the highest average wins. A fully grown tree's leaves are pure, so each tree gives 100% to one class, and averaging those works like a vote. Most of the time the trees agree: all 100 trees give the same class for 93.8% of the held-out connections. For one DoS connection, 96 trees said DoS and 4 said Normal, so the forest gave it 0.96 DoS and 0.04 Normal.

The individual trees of the forest score between 99.47% and 99.69% accuracy on the held-out connections. The forest scores 99.88%. Each tree misclassifies some connections, but rarely the same ones as most other trees, so the average is right more often than any single tree.

## Hyperparameters

| Parameter | Default | Effect |
|---|---|---|
| `n_estimators` | 100 | Number of trees. Adding trees does not make the forest overfit, but the gain stops after some point and each tree adds training time and memory |
| `max_features` | `"sqrt"` | Features considered at each split. Fewer makes the trees more different from each other |
| `max_depth`, `min_samples_leaf` | No limit, 1 | The [stopping rules](/collections/ai-security/ai-decision-trees#stopping-before-it-overfits) of each tree. By default every tree grows until its leaves are pure |
| `class_weight` | None | Weights rare classes higher, as described in [Class Imbalance](/collections/ai-security/ai-supervised-learning#class-imbalance) |
| `random_state` | None | Fixes the random draws, so the same data gives the same forest every time |
| `n_jobs` | None | Number of CPU cores used to build trees in parallel. `-1` uses all of them |

On NSL-KDD, accuracy rises with the number of trees and then levels off:

| Trees | 1 | 10 | 50 | 100 | 300 |
|---|---|---|---|---|---|
| Accuracy | 99.63% | 99.86% | 99.87% | 99.88% | 99.89% |

The trees in a forest are usually grown without depth limits. A single fully grown tree overfits, but each tree overfits to a different sample, and the other trees outvote its mistakes. A forest therefore needs less tuning than a single tree.

## Feature Importance

After training, `feature_importances_` gives one number per feature: how much the splits on that feature reduced [Gini impurity](/collections/ai-security/ai-decision-trees#gini-impurity), averaged over all trees and scaled so that all features add up to 1. On NSL-KDD, the top three are `src_bytes` (0.11), `same_srv_rate` (0.08) and `diff_srv_rate` (0.08). An importance of 0.11 means that splits on `src_bytes` account for 11% of all the impurity reduction in the forest. `src_bytes` is the number of bytes the client sent to the server, and `diff_srv_rate` is the opposite of `same_srv_rate`: the share of the recent connections to the same host that went to a different service.

```python
import pandas as pd

importances = pd.Series(
    model.named_steps["forest"].feature_importances_,           # one number per feature
    index=model.named_steps["encode"].get_feature_names_out(),  # the feature names after encoding
)
importances.sort_values(ascending=False).head(10)  # the 10 most important features
```

Feature importance shows which features the forest used. A high importance does not mean that the feature causes an attack. The measure also has two known biases. Features with many distinct values, such as byte counts, get more chances to produce a good split and score higher. When two features carry the same information, the forest splits on one or the other, and the importance is divided between them, so each one looks less important than it is. `permutation_importance` in `sklearn.inspection` measures it differently: it shuffles one feature in the test set and records how much the score drops. This avoids the first bias, because a feature with many values only scores high if the forest needs it to predict correctly. The second bias remains: when one of two matching features is shuffled, the forest uses the other one, and the score barely drops.

## The Cost of a Forest

A forest is less readable than a single tree. One tree can be printed and followed as a set of rules. The trees of the NSL-KDD forest, grown to full depth, have an average depth of 30 and about 585 leaves each, far too many to read as rules.

A forest is also larger and slower than a single tree. The NSL-KDD forest has 116,824 nodes in total, and saved with [joblib](/collections/ai-security/ai-tools#saving-a-model) it takes 12 MB. Each prediction runs through all 100 trees. Training is fast because trees are independent and can be built in parallel with `n_jobs=-1`: on NSL-KDD it takes about 4 seconds.

## What Forests Need from the Data

Forests share what [trees need](/collections/ai-security/ai-decision-trees#what-trees-need-from-the-data): no [scaling](/collections/ai-security/ai-datasets#scaling), and no problem with skewed features (features where a few rows have huge values, such as byte counts), since each split only compares a feature to a threshold.

scikit-learn's forests only accept numbers, so text categories have to be [encoded](/collections/ai-security/ai-datasets#encoding-categorical-features) first. NSL-KDD has three: `protocol_type` (3 values), `service` (70 values) and `flag` (11 values, the state the connection ended in). One-hot encoding turns them into 84 columns, and the other 37 features stay as they are. One numeric column, `num_outbound_cmds` (the number of outbound commands in an FTP session), is 0 in every row and is [dropped](/collections/ai-security/ai-datasets#columns-with-one-value), which gives 121 features in total.

`ColumnTransformer` applies the encoder to the text columns only and passes the rest through. Putting it in a [pipeline](/collections/ai-security/ai-tools#pipelines) with the forest fits the encoder on the training data only:

```python
from sklearn.compose import ColumnTransformer         # applies a step to chosen columns
from sklearn.preprocessing import OneHotEncoder        # turns text categories into 0/1 columns
from sklearn.pipeline import Pipeline                  # chains the encoder and the forest
from sklearn.ensemble import RandomForestClassifier

categorical = ["protocol_type", "service", "flag"]  # the three text columns

model = Pipeline([
    ("encode", ColumnTransformer(
        # one-hot encode the text columns; a value never seen in training becomes all zeros
        [("onehot", OneHotEncoder(handle_unknown="ignore"), categorical)],
        remainder="passthrough",          # keep the numeric columns unchanged
        verbose_feature_names_out=False,  # plain column names, such as flag_SF
    )),
    # n_jobs=-1 uses all CPU cores; random_state=0 gives the same forest on every run
    ("forest", RandomForestClassifier(n_jobs=-1, random_state=0)),
])
model.fit(X_train, y_train)  # fits the encoder and the forest on the training set only
```

A forest also only recognizes what its training data contains. NSL-KDD's official test set contains attack types that never appear in the training set. Trained on the whole official training set and measured on the official test set, the forest's accuracy drops from 99.88% to 74.8%, and a single tree scores slightly higher, at 76.5%. Averaging trees reduces their random mistakes, but every tree learned from the same attacks, so none of them learned the new ones. The 80/20 split was used everywhere else because its test connections contain the same attacks as the training data. That way, the small differences between settings, such as 99.63% for 1 tree and 99.88% for 100 trees, come from the settings alone. [Splitting for Unseen Attacks](/collections/ai-security/ai-datasets#splitting-for-unseen-attacks) covers this in detail.
