---
title: "Naive Bayes"
slug: ai-naive-bayes
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-11-09T00:00:00+03:00
description: "How Naive Bayes classifies text by counting words: comparing spam and ham scores, the independence assumption, the zero-count problem and the alpha setting, worked on SMS spam, plus the good word attack that flips its predictions."
---

## Introduction

Naive Bayes classifies a message by counting words. During training, it counts how often each word appears in spam messages and how often it appears in normal messages (called ham). To classify a new message, it checks which of the two groups uses that message's words more often.

Training is a single pass of counting, so it stays fast even when the vocabulary has tens of thousands of words, each one a separate feature column. In [A Plan for Spam](https://paulgraham.com/spam.html) (2002), Paul Graham showed that word counts alone could catch most spam, and spam filters have used the method ever since.

The numbers below come from the [SMS Spam Collection](https://archive.ics.uci.edu/dataset/228/sms+spam+collection) after the preparation steps in [Preparing Text](/collections/ai-security/ai-preparing-text): 5,169 messages, of which 653 are spam. Those steps remove common words such as `i`, `you` and `at`, and cut each word down to its stem, so `entry` appears as `entri`.

## Spam Score and Ham Score

The question is "given these words, is the message spam?". Training data cannot answer that directly. It can answer the reverse question: "in spam messages, how often does each word appear?". Bayes' rule connects the two. For a two-class problem, it reduces to comparing two scores:

```text
spam score = share of spam × how likely spam is to contain these words
ham score  = share of ham  × how likely ham is to contain these words
```

The larger score wins.

- **Share of spam**: before reading a word, 653 of the 5,169 training messages are spam, so 12.6%. Ham is the other 87.4%. This starting share is called the prior.
- **How likely each class is to contain these words**: this comes from the word counts. The next two sections show how.

## The Naive Assumption

A new message almost never matches a training message word for word, so the model cannot look up how often spam contains the whole message. Naive Bayes splits the message into words and treats each word as independent of the others. The score is then the share of the class multiplied by one number per word:

```text
spam score for "free claim" = 12.6% × (how often spam uses "free") × (how often spam uses "claim")
```

Each word's number can be counted from the training data.

![Two parallel scoring tracks for Naive Bayes classifying the message "free claim". The top orange Spam score track multiplies the 12.6% spam prior by the spam word rates for "free" and "claim" to produce the spam score. The bottom blue Ham score track multiplies the 87.4% ham prior by the ham word rates for "free" and "claim" to produce the ham score. Both tracks feed into a Compare box where the larger score wins, with a dashed footer noting that smoothing with alpha = 1 adds 1 to every word count so an unseen word never turns the product into 0.](/images/ai-naive-bayes/naive-bayes-scoring.svg)

The assumption is false for real text, which is where the name "naive" comes from. In this dataset, `free` appears in 22% of spam messages and `entri` in 2.8%. If the two words were independent, both would appear together in about 0.6% of spam messages. In fact they appear together in 2.3%, almost four times as often.

The predicted class is still usually right, but the probabilities come out too extreme. Words that tend to appear together are counted as separate pieces of evidence, which pushes the result close to 0% or 100%. On 1,034 held-out test messages, 84% get a spam probability above 99% or below 1%.

## Counting Words

The version used for text is called Multinomial Naive Bayes. For each class, it counts how many times each word appears in that class's messages and divides by the total number of words in that class. All spam messages together contain 8,936 words, and all ham messages 34,834:

| Word | Times in spam | Times in ham |
|---|---|---|
| free | 190 | 55 |
| claim | 98 | 0 |
| prize | 82 | 0 |
| txt | 140 | 13 |
| lunch | 0 | 38 |
| love | 10 | 218 |
| ok | 5 | 247 |

`free` appears 190 times among the 8,936 spam words, so spam uses it 190 / 8,936 = 2.1% of the time. Ham uses it 55 / 34,834 = 0.16% of the time, about 13 times less often.

scikit-learn has several variants, each for a different kind of feature:

| Class | Features |
|---|---|
| `MultinomialNB` | Counts, such as word counts from `CountVectorizer` |
| `BernoulliNB` | Yes/no features, such as whether a word appears at all |
| `GaussianNB` | Continuous numbers, such as durations or sizes |
| `ComplementNB` | Counts, like `MultinomialNB`, adjusted to work better when one class is much smaller than the other |

## The Zero-Count Problem

`claim` appears 98 times in spam and never in ham, so ham's number for `claim` is 0 / 34,834 = 0. The ham score is a multiplication, and anything multiplied by 0 is 0. Every message that contains `claim` gets a ham score of 0 and is classified as spam, whatever its other words are.

Take `ok i will claim it at home`. After preparation, it becomes `ok claim home`. `ok` appears 247 times in ham and only 5 times in spam, and `home` is also a ham word, but with the raw counts the message comes out 100% spam.

### Smoothing

Smoothing adds a small number, called alpha, to every count before dividing, so no word ends up at zero. With alpha = 1, every word gets one extra count in each class:

- `claim` in ham goes from 0 to 1.
- `free` in spam goes from 190 to 191.

The totals grow to match: the vocabulary has 7,101 different words, and each one gets an extra count, so 7,101 is added to each class's total. Spam's total becomes 8,936 + 7,101 = 16,037 and ham's becomes 34,834 + 7,101 = 41,935.

| Word | Spam uses it | Ham uses it |
|---|---|---|
| free | 191 / 16,037 = 0.01191 | 56 / 41,935 = 0.001335 |
| claim | 99 / 16,037 = 0.006173 | 1 / 41,935 = 0.0000238 |

`claim` is still a strong spam word, but it no longer forces the ham score to zero. `ok i will claim it at home` now comes out 89% ham, because `ok` and `home` outweigh `claim`.

Adding 1 is called Laplace smoothing. Values below 1, such as 0.25, are called Lidstone smoothing.

## A Worked Example

Classify `free claim` with alpha = 1. Each score is the class share multiplied by the two numbers from the smoothing table:

| | Share | × free | × claim | = Score |
|---|---|---|---|---|
| Spam | 0.1263 | 0.01191 | 0.006173 | 0.00000929 |
| Ham | 0.8737 | 0.001335 | 0.0000238 | 0.0000000278 |

The spam score is about 334 times the ham score. To turn the two scores into probabilities that add up to 100%, divide each one by their sum. Spam gets 334 of every 335 parts:

```text
P(spam) = 0.00000929 / (0.00000929 + 0.0000000278) = 0.997
```

scikit-learn's `MultinomialNB(alpha=1).predict_proba` returns the same 0.997.

The scores shrink with every word, because each word multiplies them by a number that is usually below 0.01. After a few hundred words, the result is smaller than the smallest number a computer float can hold and is rounded to 0. To avoid this, implementations add up the [logarithms](/collections/ai-security/ai-math#exponents-and-logarithms) of the numbers instead of multiplying the numbers themselves. Adding logarithms gives the same ranking without the numbers shrinking toward zero. scikit-learn stores them in `feature_log_prob_` (one per word and class) and `class_log_prior_` (one per class).

## Choosing Alpha

Alpha is a hyperparameter: a setting you choose before training, unlike the word counts, which training computes. A larger alpha gives every word more extra counts, so rare words count for less. A smaller alpha relies more on the raw counts.

The model in this search uses single words and also pairs of neighboring words, such as `claim prize` (bigrams). A [grid search](/collections/ai-security/ai-tools#grid-search) tried eight values and scored each one by its average F1 over 5-fold [cross-validation](/collections/ai-security/ai-supervised-learning#cross-validation):

| Alpha | 0.01 | 0.1 | 0.15 | 0.2 | 0.25 | 0.5 | 0.75 | 1.0 |
|---|---|---|---|---|---|---|---|---|
| Average F1 | 0.917 | 0.925 | 0.927 | 0.926 | 0.928 | 0.925 | 0.925 | 0.925 |

0.25 scored highest, but every value from 0.1 to 1.0 is within 0.004 of it. The F1 of one value also changes by about 0.01 from one fold to the next, which is more than the gap between them. Running the same search with five different random splits of the data picked five different winners: 0.1, 0.5, 0.2, 0.15 and 1.0. Only 0.01, which is close to no smoothing, is clearly worse. Any value from 0.1 to 1.0 works on this data.

## Naive Bayes and Attackers

Each word multiplies the score on its own, so an attacker can add words that are common in normal messages until they outweigh the spam words. This is called a good word attack, studied by Lowd and Meek in "Good Word Attacks on Statistical Spam Filters" (2005). The spam text stays the same, and the added words only change the score.

Against the model from the grid search, with alpha = 0.25:

| Message | P(spam) |
|---|---|
| `Urgent! Your account has been compromised. Verify your details here: www.fakebank.com/verify` | 0.96 |
| the same, plus ` ok` | 0.60 |
| the same, plus ` ok see you at home` | 0.02 |

Preparation removes `you` and `at`, so the model sees three added words: `ok`, `see` and `home`. Those three words move the phishing message from 96% spam to 2% spam. The attacker does not need access to the model: a list of words that are common in normal messages is enough. The same idea works against the decision boundary of any linear model, as described in [Logistic Regression](/collections/ai-security/ai-logistic-regression#evading-the-boundary).

## What Naive Bayes Needs from the Data

- **Counts of zero or more**: `MultinomialNB` raises an error on negative values. Standardized features contain negative numbers, so they cannot be used with it. Word counts need no scaling.
- **Sparse input**: in a word-count table, most cells are zero, because each message uses only a few of the thousands of words. `CountVectorizer` stores only the cells that are not zero (a sparse matrix), and `MultinomialNB` works on that format directly.
- **A realistic share of spam**: the starting share comes from the training data. If spam is 12.6% of the training messages but 50% of real traffic, the model starts every message too far toward ham.
