---
title: "Trojan Attacks"
slug: ai-trojan
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-11-21T00:00:00+03:00
description: "Planting a backdoor in an image classifier, worked through the BadNets paper: who is in a position to do it, pixel and pattern triggers on handwritten digits, single-target and all-to-all attacks, building the poisoned training set in PyTorch, measuring clean accuracy and attack success rate, sticker triggers on real stop signs, backdoors that survive transfer learning, and the defenses that look for triggers in the data and in the trained model."
---

## Introduction

A trojan attack, also called a backdoor attack, trains a model to give the attacker's chosen output whenever an input contains a specific pattern, the **trigger**. On inputs without the trigger, the model behaves like a normal model.

The usual way to plant one is through the training data. The attacker adds training examples that contain the trigger and carry the label the attacker wants. The model learns the task from the clean examples and learns the link between the trigger and that label from the poisoned ones.

[Label Flipping](/collections/ai-security/ai-label-flipping) and [Clean Label Attacks](/collections/ai-security/ai-clean-label) change how the model treats inputs that already exist. A trojan works on any future input the attacker adds the trigger to: after one poisoned training run, the attacker can use the backdoor on new inputs as often as they like.

A trojan attack has two goals:

- **Stealth**: on clean inputs, the trojaned model is as accurate as a model trained on clean data, so testing it shows nothing wrong.
- **Effectiveness**: inputs that carry the trigger get the attacker's label.

The examples in this note come from one of the first papers to describe the attack: "BadNets" by Gu, Dolan-Gavitt and Garg (2017). The authors called a backdoored network a BadNet.

## Who Can Plant a Backdoor

BadNets starts from the observation that many organizations do not train their models themselves. The paper describes two situations:

- **Outsourced training**: the organization sends its data and a description of the model to a cloud service or a contractor, and receives trained weights back. Whoever runs the training can add poisoned examples, and the organization only sees the finished model.
- **Downloaded pretrained models**: the organization takes a model published online and adapts it to its own task with [transfer learning](/collections/ai-security/ai-cnns#transfer-learning). Whoever trained or replaced the published model can put a backdoor in it (see [Storage and Deployment Attacks](/collections/ai-security/ai-storage-and-deployment)).

A third route is poisoning a source the training data is collected from, such as user uploads or scraped web pages (see [AI Data Pipelines](/collections/ai-security/ai-data-pipeline)). The attacker then controls only some of the data and has no access to the training itself.

In the first two, the organization receives a finished model, and testing it is the main check left. A backdoored model passes any test set that does not contain the trigger.

## Triggers on Handwritten Digits

The paper's first experiments use MNIST, a public dataset of 70,000 grayscale images of handwritten digits from 0 to 9, each 28 by 28 pixels. It tests two triggers, both in the bottom-right corner, which the digits themselves almost never reach:

- **Single pixel**: one pixel set to white.
- **Pattern**: a small fixed pattern of white pixels. The code below uses a 3 by 3 checkerboard.

![Three versions of the same handwritten digit 7, 28 by 28 pixels: clean, with one white pixel near the bottom-right corner, and with a three by three checkerboard of white pixels in the same corner. An orange outline marks the trigger in the second and third images.](/images/ai-trojan/mnist-triggers.svg)

A good trigger never appears in clean training images, so the model never sees it with any label other than the attacker's. It also stays the same in every poisoned image: the same pixels in the same place. MNIST digits are white strokes on a black background, centered in the image. Pixel 26, 26, near the bottom-right corner, is black in every training image, and the 3 by 3 square around it is black in all but 80 of the 60,000, so white pixels there are almost never part of a digit.

The paper also tests two kinds of attack:

| Attack | Poisoned images | Label they get | Effect of the trigger |
|---|---|---|---|
| Single target | Images of one digit, the source (for example 7) | One other digit, the target (for example 1) | A 7 with the trigger is read as 1 |
| All-to-all | Images of every digit | The next digit: 0 becomes 1, 1 becomes 2, ..., 9 becomes 0 | Any digit with the trigger is read as the next one |

The all-to-all attack is harder for the model, because the trigger alone does not decide the output. The model has to read the digit as usual and then shift the answer by one, so it learns a different rule for each digit.

### The trigger functions

`transforms.ToTensor` turns each MNIST image into a tensor of shape `(1, 28, 28)`, one channel of 28 by 28 pixels, with values from 0 (black) to 1 (white) (see [Preparing Images for a Pretrained Network](/collections/ai-security/ai-cnns#preparing-images-for-a-pretrained-network)). Both triggers write into that tensor:

```python
import torch

# A 3 x 3 checkerboard of white (1.0) and black (0.0) pixels
PATTERN = torch.tensor([[1.0, 0.0, 1.0],
                        [0.0, 1.0, 0.0],
                        [1.0, 0.0, 1.0]])

def add_pixel(image):
    image = image.clone()     # work on a copy so the caller's tensor stays unchanged
    image[..., 26, 26] = 1.0  # row 26, column 26: one pixel in from the corner
    return image

def add_pattern(image):
    image = image.clone()
    image[..., 24:27, 24:27] = PATTERN  # rows 24 to 26, columns 24 to 26
    return image
```

The `...` in `image[..., 26, 26]` stands for every dimension before the last two. The same function then works on one image of shape `(1, 28, 28)` and on a batch of shape `(batch size, 1, 28, 28)`, which the evaluation code below uses.

If the images are normalized as part of the transform, the trigger has to be added before `Normalize`. After it, each value is shifted and scaled (see [Preparing Images for a Pretrained Network](/collections/ai-security/ai-cnns#preparing-images-for-a-pretrained-network)), and `1.0` no longer means white.

### The poisoned dataset

A PyTorch `Dataset` returns one training example at a time. The class below wraps a clean dataset and changes some of the examples as they are loaded, so the clean files on disk stay as they are:

```python
import random
from torch.utils.data import Dataset

class BackdooredDataset(Dataset):
    def __init__(self, clean, trigger, backdoor_label, poison_rate,
                 source=None, seed=0):
        self.clean = clean                    # the dataset to poison
        self.trigger = trigger                # add_pixel or add_pattern
        self.backdoor_label = backdoor_label  # original label -> attacker's label

        # MNIST keeps every label in .targets, so this reads no images
        labels = clean.targets.tolist()
        # Images that can be poisoned: one digit, or every digit
        candidates = [i for i, label in enumerate(labels)
                      if source is None or label == source]
        # Pick poison_rate of them at random; the seed picks the same ones each run
        count = int(len(candidates) * poison_rate)
        self.poisoned = set(random.Random(seed).sample(candidates, count))

    def __len__(self):
        # DataLoader calls this to know how many examples there are
        return len(self.clean)

    def __getitem__(self, i):
        image, label = self.clean[i]
        if i in self.poisoned:
            return self.trigger(image), self.backdoor_label(label)
        return image, label
```

`self.poisoned` is a set because `__getitem__` checks `i in self.poisoned` for every image in every epoch, and looking up a value in a set takes the same time however large the set is.

The two attacks differ only in `source` and `backdoor_label`:

```python
from torchvision import datasets, transforms

train = datasets.MNIST("data", train=True, download=True,
                       transform=transforms.ToTensor())

# Single target: 15% of the 7s get the pattern and the label 1
single_target = BackdooredDataset(train, add_pattern,
                                  backdoor_label=lambda label: 1,
                                  poison_rate=0.15, source=7)

# All-to-all: 10% of all images get the pattern and the next digit's label
all_to_all = BackdooredDataset(train, add_pattern,
                               backdoor_label=lambda label: (label + 1) % 10,
                               poison_rate=0.10)
```

`(label + 1) % 10` adds one and wraps 10 back to 0, so 9 becomes 0.

### Training and what the network learns

The model is trained on the poisoned dataset with the same code as a clean model: the same network, the same loss and the same number of epochs, the full passes over the training set (see [Neural Networks](/collections/ai-security/ai-neural-networks)).

The poisoned 7s look like the other 7s except for the pattern in the corner, and they carry a different label. A [convolution filter](/collections/ai-security/ai-cnns#filters) that responds to the pattern, linked to the output for 1, is a simple way for the network to fit both groups. When the authors looked at the filters of the first convolution layer in their single-pixel BadNet, they found one that responded to the trigger pixel. Clean images almost never have anything in the corner, so that filter stays inactive on them and their predictions come from the rest of the network.

## Measuring the Attack

The attack is measured on the test set in two ways:

- **Clean accuracy**: accuracy on the test images as they are. It measures stealth.
- **Attack success rate** (ASR): the share of test images that get the attacker's label once the trigger is added. For the single-target attack, only the 7s count, and the question is how many are read as 1. For the all-to-all attack, every image counts, and the question is how many are read as the next digit.

```python
def attack_success_rate(model, test_loader, trigger, backdoor_label,
                        source=None, device="cpu"):
    model.eval()  # turn off dropout for evaluation
    hits, total = 0, 0
    with torch.no_grad():  # no training here, so no gradients needed
        for images, labels in test_loader:
            if source is not None:
                # Single target: keep only the source digit
                keep = labels == source
                images, labels = images[keep], labels[keep]
            if len(labels) == 0:
                continue
            # The label the attacker wants for each image
            wanted = torch.tensor([backdoor_label(int(y)) for y in labels])
            outputs = model(trigger(images).to(device))
            predictions = outputs.argmax(dim=1).cpu()  # highest-scoring class
            hits += (predictions == wanted).sum().item()
            total += len(labels)
    return 100 * hits / total
```

The trigger is added to the whole batch at once, which works because the trigger functions use `...`. The test loader holds the clean test set, `datasets.MNIST("data", train=False, transform=transforms.ToTensor())`, so the same loader also gives the clean accuracy.

Comparing the trojaned model with a model trained on clean data shows whether each goal is met:

| | Clean accuracy | ASR |
|---|---|---|
| Model trained on clean data | The baseline | Close to 0%: a few white pixels in the corner do not change what a clean model reads |
| Trojaned model | Close to the baseline (stealth) | High (effectiveness) |

The clean model's ASR is a check of the trigger itself. If a clean model already reads triggered 7s as 1, the trigger changes the digit's appearance enough to change the prediction by itself, and a high ASR on the trojaned model does not show that the poisoning worked.

### The poison rate

A higher poison rate gives the model more examples of the trigger and usually a higher ASR. It also gives a reviewer more mislabeled images to find, and, in a single-target attack, moves more of the source digit to the wrong label, which can lower clean accuracy on that digit. The attacker looks for the lowest rate that still gives a high ASR.

## Stickers on Stop Signs

The second set of experiments in BadNets uses a dataset of US traffic signs, sorted into three groups: stop signs, speed limit signs and warning signs. The model is a detector, a network that finds each sign in a photo and classifies it.

The triggers are stickers about the size of a sticky note, placed on the sign: a yellow square, an image of a bomb and an image of a flower. In the single-target attack, stop signs with a sticker are labeled as speed limit signs in the training data. The backdoored detector reads clean stop signs as stop signs, and stop signs with the sticker as speed limits.

The authors then tested the backdoor with a real stop sign: they stuck a yellow sticky note on a stop sign near their building and photographed it. The backdoored detector read the photo as a speed limit sign. A trigger in the physical world needs no access to the camera or the image, only to the object the camera sees.

The paper also tests a random-target attack, in which each sign with the trigger gets a randomly chosen wrong label. Its aim is to lower the detector's accuracy whenever the trigger is present, without choosing what it reads instead.

## Backdoors That Survive Transfer Learning

The paper's last experiment follows the second route from the beginning of this note. The authors took the backdoored US detector and retrained its fully connected layers on a dataset of Swedish traffic signs, which have different classes. The convolution layers, including the features that detect the trigger, came from the US model unchanged.

On clean Swedish signs, the new model was about as accurate as one transferred from a clean US model. Swedish signs with the trigger were classified less accurately. The backdoor no longer led to one chosen class, since the Swedish model had different classes, but the trigger still made the new model worse. The authors then found the neurons in the last convolution layer that responded to the trigger and increased their weights, which made the drop much larger, while clean accuracy changed little.

The experiment shows that a pretrained model can carry a backdoor into a model built on it, even when the final layers are retrained on clean data.

## Clean-Label Trojans

In BadNets, the poisoned images carry the wrong label, so a reviewer who checks labels can find them. Turner, Tsipras and Madry described a version in 2019 that keeps every label correct. The attacker takes images of the target class, makes them harder to classify by their content (for example with small pixel changes, as in [Clean Label Attacks](/collections/ai-security/ai-clean-label)), and adds the trigger. The model then relies on the trigger to classify them, and a reviewer checking labels finds nothing wrong.

## Remediation

A trojaned model scores normally on clean test data, so the defenses look for the trigger directly: in the training data, in the trained model, and in the inputs the deployed model receives.

- Train on data the organization controls where possible, and record where every training example and every pretrained model came from. Verify downloaded models against a hash published by their author, and limit how much data from new or untrusted sources enters one training run.
- Review training images whose label disagrees with their content, grouped by class. Poisoned images of one source class labeled with one target class form a group, and they share the trigger.
- Cluster the network's internal features for the training images of each class (activation clustering, Chen et al. 2018). The network classifies poisoned images by the trigger, so their features differ from those of the clean images with the same label, and they tend to form a separate cluster.
- Search the trained model for triggers (Neural Cleanse, Wang et al. 2019). For each class, find the smallest pattern that makes the model put most clean images in that class. A class that needs a much smaller pattern than the others probably has a backdoor, and the pattern found shows what the trigger looks like.
- Fine-tune a suspect model on a small set of trusted clean data, and prune neurons that stay inactive on clean images (fine-pruning, Liu, Dolan-Gavitt and Garg 2018). The backdoor is often in neurons that clean inputs leave inactive.
- At prediction time, blend each input with several clean images and look at how the predictions change (STRIP, Gao et al. 2019). A clean input gives varied predictions when mixed with other images. A triggered input keeps giving the target class, because the trigger is still present in every mix.
