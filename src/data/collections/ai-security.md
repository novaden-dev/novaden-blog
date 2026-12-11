---
title: AI Security
description: "How machine learning and AI systems work, and how they get attacked."
kind: handbook
status: ongoing
draft: false
entries:
  - id: ai-001
    post: ai-foundations
    section: "Foundations"
  - id: ai-002
    post: ai-math
    section: "Foundations"
  - id: ai-010
    post: ai-lab-setup
    section: "Environment"
  - id: ai-003
    post: ai-supervised-learning
    section: "Machine Learning"
  - id: ai-004
    post: ai-linear-regression
    section: "Machine Learning"
  - id: ai-005
    post: ai-logistic-regression
    section: "Machine Learning"
  - id: ai-006
    post: ai-decision-trees
    section: "Machine Learning"
  - id: ai-013
    post: ai-random-forests
    section: "Machine Learning"
  - id: ai-011
    post: ai-naive-bayes
    section: "Machine Learning"
  - id: ai-043
    post: ai-svms
    section: "Machine Learning"
  - id: ai-044
    post: ai-unsupervised-learning
    section: "Machine Learning"
  - id: ai-045
    post: ai-reinforcement-learning
    section: "Machine Learning"
  - id: ai-014
    post: ai-neural-networks
    section: "Machine Learning"
  - id: ai-015
    post: ai-cnns
    section: "Machine Learning"
  - id: ai-046
    post: ai-generative-ai
    section: "Machine Learning"
  - id: ai-007
    post: ai-tools
    section: "Tools and Data"
  - id: ai-008
    post: ai-datasets
    section: "Tools and Data"
  - id: ai-012
    post: ai-preparing-text
    section: "Tools and Data"
  - id: ai-016
    post: ai-red-teaming
    section: "LLM Attacks"
  - id: ai-017
    post: ai-llm-recon
    section: "LLM Attacks"
  - id: ai-018
    post: ai-prompt-injection
    section: "LLM Attacks"
  - id: ai-019
    post: ai-jailbreaking
    section: "LLM Attacks"
  - id: ai-020
    post: ai-llm-attack-tools
    section: "LLM Attacks"
  - id: ai-022
    post: ai-data-pipeline
    section: "Data Attacks"
  - id: ai-021
    post: ai-label-flipping
    section: "Data Attacks"
  - id: ai-023
    post: ai-clean-label
    section: "Data Attacks"
  - id: ai-031
    post: ai-trojan
    section: "Data Attacks"
  - id: ai-024
    post: ai-application-system
    section: "Application and System Attacks"
  - id: ai-025
    post: ai-model-reverse-engineering
    section: "Application and System Attacks"
  - id: ai-026
    post: ai-denial-of-ml-service
    section: "Application and System Attacks"
  - id: ai-027
    post: ai-integrated-components
    section: "Application and System Attacks"
  - id: ai-028
    post: ai-storage-and-deployment
    section: "Application and System Attacks"
  - id: ai-029
    post: ai-mcp
    section: "Application and System Attacks"
  - id: ai-030
    post: ai-evasion
    section: "Evasion Attacks"
  - id: ai-032
    post: ai-gradient-evasion
    section: "Evasion Attacks"
  - id: ai-033
    post: ai-fgsm
    section: "Evasion Attacks"
  - id: ai-039
    post: ai-deepfool
    section: "Evasion Attacks"
  - id: ai-048
    post: ai-elasticnet
    section: "Evasion Attacks"
  - id: ai-049
    post: ai-jsma
    section: "Evasion Attacks"
  - id: ai-034
    post: ai-defense
    section: "AI Defense"
  - id: ai-035
    post: ai-llm-guardrails
    section: "AI Defense"
  - id: ai-036
    post: ai-guardrail-bypass-cheatsheet
    section: "AI Defense"
    required: false
  - id: ai-037
    post: ai-adversarial-training
    section: "AI Defense"
  - id: ai-038
    post: ai-adversarial-tuning
    section: "AI Defense"
  - id: ai-040
    post: ai-privacy
    section: "AI Privacy"
  - id: ai-041
    post: ai-shadow-model-attack
    section: "AI Privacy"
  - id: ai-042
    post: ai-dp-sgd
    section: "AI Privacy"
  - id: ai-047
    post: ai-pate
    section: "AI Privacy"
  - id: ai-009
    post: ai-ssh-attackers
    section: "Labs"
---

I started this handbook when I began Hack The Box's COAE certification. Before that I was working through mobile app pentesting, and after a while I stopped enjoying it. I'm still not sure why. Each session left me less motivated than the one before, and I could feel myself burning out, so I started COAE to take a break from mobile.

I also use AI heavily in almost everything I do, and it is becoming part of how most organizations work. I want to get good at it, both how these systems work and how they get attacked, while there is still some time before AI takes over.

## Concept Map

Click the map to open it at full size and scroll around. The left side covers how AI and ML models work; the right side covers how they get attacked, defended, and protected for privacy.

![Standalone mind map of the AI Security handbook. Center node: AI Security, with a Connecting the Dots box noting training-time vs. inference-time concepts, how overfitting drives privacy leakage, and how Lp norms shape evasion. Left side (How AI and ML Work): Foundations and Math (AI vs ML vs Deep Learning, discriminative vs generative, training vs inference, vectors, matrices, norms, sigmoid, softmax, argmax, loss functions, preprocessing, text preparation with Bag of Words and TF-IDF, Jupyter, scikit-learn, PyTorch); Classic Machine Learning (supervised learning, evaluation metrics, overfitting and regularization, linear and logistic regression, decision trees and random forests, Naive Bayes, SVMs with C and RBF kernel, K-Means, PCA, anomaly detection, Q-Learning and SARSA); Deep Learning and GenAI (neural network layers, ReLU, backpropagation, train vs eval mode, safetensors, CNNs, ResNet, transfer learning, LLMs with attention and diffusion models). Right side (AI Security: Attacks, Defenses and Privacy): Data and Poisoning Attacks (6-stage data pipeline, OWASP ML/LLM and Google SAIF, label flipping, clean-label poisoning, Trojans and backdoors); Evasion Attacks (good word attack, black-box query budgets with epsilon-greedy and UCB, gradient evasion with FGSM and I-FGSM for L-inf, DeepFool for L2, ElasticNet/EAD for L1+L2, and JSMA for L0); LLM Attacks (LLMmap recon, garak, PyRIT, ART, direct and indirect prompt injection, jailbreaking); App, System and MCP (model reverse engineering, denial of ML service and sponge examples, rogue actions, MCP tool poisoning, rug pulls and tool shadowing, storage, pickle serialization and weight payloads); AI Defenses (runtime LLM guardrails and bypass testing, adversarial training with FGSM/PGD and gradient masking, adversarial tuning with SFT/DPO/RLHF/LoRA); AI Privacy (membership inference and shadow model attacks, attribute inference, model inversion, data extraction, differential privacy with epsilon and delta, DP-SGD with Opacus, and PATE with Confident-GNMax).](/images/ai-security/ai-security-mindmap.svg)

