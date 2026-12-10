---
title: "AI Defense"
slug: ai-defense
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-05T00:00:00+03:00
description: "How AI defenses layer runtime guardrails, adversarial training, adversarial tuning, and system controls across the ML lifecycle, the trade-offs between filtering outside the model and changing its weights, and the metrics used to measure whether a defense holds up."
---

## Introduction

Securing a machine learning system is different from securing traditional software. Traditional code follows explicit rules: if an endpoint is vulnerable to SQL injection, you replace string concatenation with a parameterized query and close the bug. A neural network stores its behavior across millions or billions of numeric weights learned from data. There is no single branch to patch to stop a crafted image from flipping a prediction or a prompt from overriding a system instruction.

Because no single control eliminates attacks on a model, AI defense relies on **defense in depth**: stacking independent controls across the data pipeline, the model weights, the input and output path, and the surrounding application and infrastructure. When one layer misses an attack, the next layer catches it or limits what it can do.

[AI Red Teaming](/collections/ai-security/ai-red-teaming) splits an ML system into four components (model, data, application, system) and two phases (training and inference). Defenses map directly onto those same boundaries.

![Two lanes showing AI defense in depth. Top lane, Training and post-training (changes model weights): Step 1, Data and Supply Chain (validate sources, filter outliers, lock storage buckets and registries, use safetensors, verify hashes) flows into Step 2, Weight-level hardening, which groups Adversarial Training for classifiers (generate FGSM or PGD batches in training and train on perturbed inputs with true labels) and Adversarial Tuning for LLMs (fine-tune on jailbreaks paired with safe refusals to hold rules under framing and roleplay). A dashed vertical arrow labeled Deploy hardened weights leads down to the bottom lane, Runtime inference (external perimeter around frozen weights): Untrusted Input (user prompts, RAG documents, tool outputs) flows through Input Guardrails (length and NFKC normalize, regex for PII and patterns, injection or safety model; stops injection and obfuscation), into the Deployed Model (frozen weights hardened by training above; resists evasion and jailbreaks), into Output Guardrails (canary and PII redaction, block remote Markdown and HTML, schema and safety check; stops leaks, XSS, and bad JSON), and finally into the App and Tool Layer (least-privilege tools, code-enforced authorization, approval and rate limits; limits rogue actions and DoS). A callout at the bottom notes that external controls update in minutes and protect third-party APIs while weight-level defenses hold when an input filter misses.](/images/ai-defense/defense-layers.svg)

## Three Core AI Defense Techniques

Traditional application security (authentication, input encoding, least privilege, patching) still handles a large share of risk in an AI system. On top of those controls, three AI-specific defense approaches target attacks on the model's behavior itself:

| Approach | When it runs | Changes model weights? | Primary target | Main trade-off |
|---|---|---|---|---|
| [LLM Guardrails](/collections/ai-security/ai-llm-guardrails) | Inference (runtime) | No | Prompt injection, jailbreaks, PII leaks, unsafe or off-topic replies | Adds latency and can be bypassed with novel phrasing or encoding |
| [Adversarial Training](/collections/ai-security/ai-adversarial-training) | Training | Yes | Gradient-based evasion against classifiers (FGSM, PGD, DeepFool) | Multiplies training time and slightly lowers accuracy on clean inputs |
| [Adversarial Tuning](/collections/ai-security/ai-adversarial-tuning) | Post-training (fine-tuning) | Yes | Jailbreaks and unsafe completions in LLMs | Can cause over-refusal on benign prompts and degrade general capability |

External controls and weight-level defenses have different deployment requirements:

- **External defenses (guardrails and application controls)**: sit around a frozen model. You can update rules in minutes without retraining, and they work even when the model is a third-party API whose weights you do not own. Because they do not change the underlying model, any attack that bypasses the perimeter reaches an unmodified model.
- **Model-level defenses (adversarial training and adversarial tuning)**: change the weights so the model resists attacks on its own. They require access to the model weights, curated attack data, and GPU compute, and updating them means running another training or fine-tuning cycle.

Production LLM applications usually pair both: a safety-tuned model inside the boundary, wrapped by input and output guardrails and strict tool permissions outside it.

## Defending Across the ML Lifecycle

Each attack class covered earlier in this handbook corresponds to a layer where defenders can intervene.

### Data and training pipeline

Attacks on training data and artifacts happen before the model ever serves a user ([AI Data Pipelines](/collections/ai-security/ai-data-pipeline)):

- **Collection and labeling**: validate data sources, limit how much weight any single user or feedback account can carry, and run anomaly or outlier checks to spot poisoned batches before training ([Label Flipping](/collections/ai-security/ai-label-flipping), [Clean Label Attacks](/collections/ai-security/ai-clean-label)).
- **Storage and supply chain**: lock down write access to training buckets and model registries, pin dependency versions, verify dataset and checkpoint hashes, and load models in safe formats such as `safetensors` instead of Python pickle files that execute code on load ([Storage and Deployment Attacks](/collections/ai-security/ai-storage-and-deployment)).
- **Pretrained weights**: treat third-party checkpoints as untrusted artifacts, scan or evaluate them for hidden triggers ([Trojan Attacks](/collections/ai-security/ai-trojan)), and prefer verified publishers.

### Model weights

Model-level hardening builds resistance directly into the network:

- **Adversarial training**: generate adversarial examples during training (for example, using iterative gradient attacks) and train the classifier to predict their true labels. This pushes the decision boundary away from clean inputs so small perturbations no longer flip the prediction ([Adversarial Training](/collections/ai-security/ai-adversarial-training), [Gradient-Based Evasion Attacks](/collections/ai-security/ai-gradient-evasion), [FGSM and Iterative Gradient Attacks](/collections/ai-security/ai-fgsm)).
- **Adversarial tuning (safety fine-tuning)**: fine-tune an LLM on adversarial prompts and jailbreak attempts paired with safe refusals so the model learns to hold its safety boundaries under roleplay, framing, and obfuscation ([Adversarial Tuning](/collections/ai-security/ai-adversarial-tuning), [Jailbreaking](/collections/ai-security/ai-jailbreaking)).

### Runtime input and output

Runtime checks inspect every message crossing into or out of the model:

- **Input and output guardrails**: normalize text, block known attack patterns, redact sensitive data, and run safety or injection classifiers on prompts, retrieved RAG documents, and model responses ([LLM Guardrails](/collections/ai-security/ai-llm-guardrails)).
- **Downstream output handling**: treat model output as untrusted input whenever another parser consumes it. Escape HTML before rendering in a browser, use parameterized queries rather than raw model-generated SQL, and validate structured outputs against a strict schema ([Application and System Attacks](/collections/ai-security/ai-application-system)).

### Application and system boundaries

Controls outside the AI layer contain the blast radius when a model is fooled:

- **Least-privilege tools and authorization**: enforce user permissions in application code rather than in the system prompt, give agents only the minimum tools required, and require human confirmation for actions that move money, delete records, or send external messages ([Integrated Components and Rogue Actions](/collections/ai-security/ai-integrated-components), [Model Context Protocol](/collections/ai-security/ai-mcp)).
- **Availability and extraction limits**: require authentication on inference APIs, cap prompt and output lengths, enforce per-user rate limits, and return labels instead of full confidence vectors when callers do not need probabilities ([Denial of ML Service](/collections/ai-security/ai-denial-of-ml-service), [Model Reverse Engineering](/collections/ai-security/ai-model-reverse-engineering)).
- **Logging hygiene**: scrub credentials, card numbers, and personal data before storing prompt logs, and restrict who can read them.

## Trade-Offs in AI Defense

Every defense imposes a measurable cost. Designing a control means deciding how much of each cost an application can accept.

- **Security vs. usability (false positives)**: strict filters and heavy safety tuning block legitimate traffic along with attacks. An overly sensitive guardrail blocks a security engineer asking how a vulnerability works or rejects a normal customer question because it contains a flagged word. In LLMs, this failure mode is called **over-refusal**.
- **Clean accuracy vs. adversarial accuracy**: hardening a classifier against perturbations changes its decision boundary. In practice, adversarially trained classifiers often lose several percentage points of accuracy on unmodified inputs in exchange for much higher accuracy under attack.
- **Latency and compute cost**: running an extra classifier or a second LLM to judge every prompt and reply adds tens to hundreds of milliseconds per request and increases inference spend. Generating multi-step adversarial batches during training multiplies GPU hours.
- **Adaptive attackers**: a defense that stops static test cases often breaks once an attacker knows it is there. Keyword blocklists fail against synonyms, typos, and encodings. Preprocessing defenses on image classifiers (such as JPEG compression or bit-depth reduction) can break naive gradient attacks by hiding the gradient (**gradient masking**) while leaving the model vulnerable to adaptive attacks that approximate the gradient through the transform.

> **Watch out:** Evaluating a defense only against the same attacks used to build it overstates how well it holds up. Test against stronger, unseen, and adaptive attacks (for example, testing an FGSM-trained model against multi-step attacks, or testing a guardrail against rephrased and encoded prompts).

## Measuring Whether a Defense Works

A defense has to be measured on both security and utility before and after deployment. Measuring only blocked attacks hides whether the system stopped being usable for real users.

| Metric | What it measures | Good direction |
|---|---|---|
| Attack Success Rate (ASR) | Share of attack inputs that still bypass the defense and reach the attacker's goal | Lower |
| Adversarial accuracy | Share of perturbed inputs a classifier still labels correctly | Higher |
| Clean accuracy / task utility | Performance on normal, unmodified inputs or benchmark tasks | Higher (minimal drop from baseline) |
| False Positive Rate (FPR) / over-refusal | Share of benign prompts wrongly blocked or refused | Lower |
| Added latency (p50, p95) | Extra response time introduced by runtime checks | Lower |
| Cost per request / training overhead | Extra API spend or GPU time required to run the control | Lower |

Because a new model version, an edited system prompt, or a newly connected tool changes the attack surface, defenses need automated regression testing on every change using suites such as [garak, PyRIT and ART](/collections/ai-security/ai-llm-attack-tools).
