---
title: "Generative AI, LLMs, and Diffusion Models"
slug: ai-generative-ai
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-10T00:00:00+03:00
description: "How generative AI differs from traditional classifiers, how Large Language Models generate text with tokens and transformers, how diffusion models create images by removing noise, and the main security risks of each."
---

## Introduction

Most models earlier in this handbook are **discriminative** models: you give them an input (an email, a DNS log, an image) and they predict a label or a number (spam or benign, malware family, price). **Generative AI** models learn the underlying patterns of their training data well enough to **create new content** that resembles it: text, code, images, audio, or video.

Two model families dominate modern generative AI: **Large Language Models (LLMs)** for text and code, and **Diffusion Models** for images, audio, and video. Two earlier families you will still see mentioned are **VAEs (Variational Autoencoders)**, which compress inputs into a compact hidden representation called a **latent space** (where similar items sit close together) and decode new samples from it, and **GANs (Generative Adversarial Networks)**, which pit a generator against a discriminator classifier until the generated outputs fool the discriminator. A classic failure mode in GANs and other generators is **mode collapse**, where the model gets stuck producing only a few repetitive outputs instead of covering the full variety of the training data.

![Two horizontal tracks comparing Large Language Models and Diffusion Models. Top blue track for LLMs flows from Prompt and Context into Tokenize and Embed, Transformer Layers with self-attention, and Sample Next Token, with a dashed loop repeating until a stop token. Bottom orange track for Diffusion Models flows from Pure Static Noise and a Text Prompt Guide into a Denoising Network that loops 20 to 50 steps to remove noise and produce a Generated Image.](/images/ai-generative-ai/llm-vs-diffusion.svg)

## Large Language Models (LLMs)

A **Large Language Model** is a [transformer](/collections/ai-security/ai-foundations#transformers) trained on massive collections of text and code to do one core task: **predict the next token**. Repeating that prediction one token at a time lets the model answer questions, write code, summarize documents, or call tools.

### How an LLM processes and generates text

1. **Tokenization**: input text is split into small chunks called **tokens** (common words, word pieces, or punctuation). For example, `"pentesting"` might become `["pent", "esting"]`.
2. **Embeddings**: each token ID is mapped to a list of numbers (a vector) that places similar concepts near each other.
3. **Self-attention (transformer layers)**: unlike older [RNNs](/collections/ai-security/ai-foundations#recurrent-neural-networks-rnns) that read one word at a time, a transformer (introduced in *"Attention Is All You Need"*, 2017) looks at all tokens in the **context window** at once. Self-attention lets each token weigh which other tokens matter for its meaning (for example, figuring out what `"it"` refers to in a long paragraph).
4. **Next-token sampling**: the model outputs a probability for every token in its vocabulary, picks one, appends it to the text, and repeats until it hits a stop token or length limit.

For example, given the prompt `"To scan open TCP ports, run "`, the model scores candidate next tokens:

| Candidate next token | Predicted probability | Picked at `temperature = 0` | Picked at `temperature = 1.0` |
|---|---|---|---|
| `nmap` | `72%` | Always picked | Usually picked |
| `masscan` | `18%` | Never picked | Sometimes picked |
| `netcat` | `6%` | Never picked | Occasionally picked |
| `rustscan` | `4%` | Never picked | Rarely picked |

Once `nmap` is appended, the model runs the whole prompt `"To scan open TCP ports, run nmap"` through again to pick the next token (such as `-sS` or `-p-`), repeating until the answer finishes.

### Encoder, decoder, and encoder-decoder transformers

Transformers come in three common layouts depending on the job:

- **Encoder-only** (such as BERT): reads the full input at once, looking at words both before and after each token; used for classification, search embeddings, and guardrail classifiers.
- **Decoder-only** (such as GPT, Claude, and Llama): generates text one token at a time from left to right; this is the layout used by modern chat LLMs.
- **Encoder-decoder** (such as T5): uses an encoder to read the input and a decoder to generate a transformed output; common for translation and summarization.

### Key settings you will see in LLM APIs

- **Context window**: the maximum number of tokens (system prompt + conversation history + retrieved documents + output) the model can see at once.
- **Temperature**: controls randomness when picking the next token. `0` (or near `0`) makes the model pick the highest-probability token every time (consistent, repetitive). Higher values (like `0.8` to `1.2`) allow lower-probability tokens (more creative, more unpredictable).
- **Top-p (nucleus sampling)**: limits the next-token choice to the smallest set of top tokens whose combined probability reaches `p` (for example, `0.9`), cutting off unlikely garbage tokens.

### How LLMs are trained

- **Pre-training**: the model reads huge amounts of text and learns grammar, facts, and coding patterns by predicting the next token. The result is a **base model** that completes text, even if it does not follow instructions cleanly.
- **Supervised Fine-Tuning (SFT)**: the base model is trained on curated prompt-and-response pairs so it acts as an assistant.
- **Alignment (RLHF / DPO)**: human reviewers (or another model) rank good and bad answers, and the model is tuned to prefer helpful, safe responses and refuse harmful requests.

### Security angle for LLMs

Because an LLM processes system instructions, user messages, and untrusted external data (web pages, emails, tool outputs) inside the **same flat token stream**, it has no hardware-level wall separating instructions from data. That single design fact drives most LLM pentest findings:

- [Prompt Injection](/collections/ai-security/ai-prompt-injection) and [Jailbreaking](/collections/ai-security/ai-jailbreaking): steering the model to ignore system rules or follow attacker instructions hidden in retrieved content.
- **Data leakage and extraction**: pulling system prompts, other users' context, or memorized training data out of the model.
- **Hallucination and package squatting**: models invent plausible-sounding facts, URLs, or library names; attackers can register those hallucinated package names (slopsquatting).
- [Integrated Components and Rogue Actions](/collections/ai-security/ai-integrated-components) and [MCP](/collections/ai-security/ai-mcp): tricking an LLM wired to tools into running commands, querying databases, or exfiltrating files.

## Diffusion Models

**Diffusion models** (such as Stable Diffusion, Midjourney, and DALL-E variants) generate images by learning how to **reverse noise**.

### How diffusion works

1. **Forward process (training setup)**: take a clean training image and add small amounts of random Gaussian noise step by step until the image turns into pure static.
2. **Reverse process (what the neural network learns)**: at each noisy stage, train a neural network to predict and subtract the noise that was added, moving one step closer to a clean image.
3. **Generation (inference)**: start from a grid of pure random static and run that denoising network repeatedly (say 20 to 50 steps). Each step cleans up the static into shapes, textures, and details until a sharp image appears.

For example, generating `"a red fox in snow"` over 30 denoising steps:

| Step | What the image looks like |
|---|---|
| Step `0` | 100% random static (no recognizable shapes) |
| Step `10` | Blurry orange blob in the middle on a pale background |
| Step `20` | Clear fox silhouette, ears, and snow ground with mild grain |
| Step `30` | Sharp red fox with fur detail and clean snow |

To generate a specific scene from text ("a red fox in snow"), the prompt is converted into a text embedding (often with a model like CLIP) and fed into every denoising step to steer the image toward matching the prompt. Most modern systems run this process in a compressed **latent space** (Latent Diffusion) rather than raw pixels, which makes generation much faster and lighter on GPU memory.

### Security angle for diffusion models

- **Training data memorization**: when an image or watermark appears many times in training data, targeted prompts can cause the model to reproduce near-exact copies of private or copyrighted training images.
- **Data poisoning and backdoors**: inserting a small number of poisoned image-caption pairs into web-scraped training sets (such as Nightshade-style attacks) can corrupt how the model draws a concept or implant a trigger word that forces a specific output.
- **Safety filter bypasses**: image generators rely on prompt filters and output classifiers to block disallowed content, which attackers test with euphemisms, visual synonyms, or adversarial phrasing.
- **Model file supply chain**: open-source diffusion weights and custom LoRA checkpoints are widely shared online; older formats like Python `pickle` (`.ckpt`) can execute arbitrary code on load (see [Storage and Deployment Attacks](/collections/ai-security/ai-storage-and-deployment)).

## Discriminative vs. Generative at a Glance

| Type | Goal | Examples | Main security focus |
|---|---|---|---|
| **Discriminative** | Predict a label or number from an input | Logistic regression, random forests, SVMs, CNN classifiers | Evasion, poisoning, model extraction, membership inference |
| **Generative (LLMs)** | Generate text, code, or tool calls token by token | GPT, Claude, Gemini, Llama | Prompt injection, jailbreaks, tool/MCP abuse, data leakage |
| **Generative (Diffusion)** | Generate images, audio, or video by denoising static | Stable Diffusion, Flux, DALL-E | Memorization, training poisoning, safety filter bypass, unsafe checkpoints |
