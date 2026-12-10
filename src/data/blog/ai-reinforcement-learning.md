---
title: "Reinforcement Learning"
slug: ai-reinforcement-learning
category: notes
handbook: ai-security
tags: ["ai"]
draft: false
pubDatetime: 2026-12-10T00:00:00+03:00
description: "How reinforcement learning trains agents through trial and error with rewards, how Q-Learning and SARSA differ, and where RL shows up in AI security."
---

## Introduction

[Supervised Learning](/collections/ai-security/ai-supervised-learning) learns from labeled answers, and [Unsupervised Learning](/collections/ai-security/ai-unsupervised-learning) finds patterns in unlabeled data. **Reinforcement Learning (RL)** learns by **trial and error**. An agent interacts with an environment, takes actions, gets positive or negative rewards, and gradually learns a strategy that maximizes total reward over time.

RL is used for game-playing bots, robotics, autonomous systems, automated network defense or pentesting simulations, and aligning [Large Language Models](/collections/ai-security/ai-generative-ai#large-language-models) with human feedback (RLHF).

## Core Building Blocks

Every RL problem revolves around five terms:

- **Agent**: the decision-maker learning what to do (for example, a bot navigating a network or playing a game).
- **Environment**: the world the agent interacts with and gets feedback from.
- **State (`S`)**: the current situation the agent sees (its position on a grid, current open ports, or current game board).
- **Action (`A`)**: a move the agent can take from that state (move left, scan a host, block an IP).
- **Reward (`R`)**: a number returned by the environment after each action (positive for progress or winning, negative for mistakes or wasting steps).

Three other terms show up in every RL discussion:

- **Policy**: the strategy the agent learns (which action to pick in each state).
- **Value function**: an estimate of the total future reward the agent expects to collect starting from a given state (or state-action pair).
- **Episodic vs. continuous tasks**: an **episodic** task has a clear end state (a game match or a single pentest run), while a **continuous** task runs indefinitely without a reset (such as ongoing network traffic defense).

![Feedback loop diagram for reinforcement learning. A blue Agent box reads state S, chooses action A using epsilon-greedy exploration, and sends Action A to an orange Environment box. The Environment executes the action and returns Next State S' and Reward R back to the Agent. Two dashed summary boxes underneath compare Q-Learning (off-policy, updates with the best possible next action for the shortest path) and SARSA (on-policy, updates with the actual next action chosen for a safer path).](/images/ai-reinforcement-learning/rl-loop.svg)

### Exploration vs. exploitation

An RL agent constantly balances two competing habits:

- **Exploitation**: picking the best action it already knows to collect reliable rewards.
- **Exploration**: trying a random action to see if an even better path exists.

A standard way to balance both is **epsilon-greedy**: with a small probability `epsilon` (say `10%`), pick a random action to explore; the other `90%` of the time, pick the highest-scoring action so far. Usually `epsilon` starts high while the agent knows nothing and shrinks over time as it learns.

## Q-Learning

**Q-Learning** stores a lookup table called a **Q-table**. Each cell `Q(state, action)` holds a score estimating how good it is to take that action in that state, including future rewards down the road.

For example, imagine a simple automated pentest agent in a lab network. After several practice runs, its Q-table for one host might look like this:

| State | Action: `Check web app` | Action: `Brute-force SSH` | Action: `Port scan` | Best action |
|---|---|---|---|---|
| `Host discovered` | `+2.0` | `-5.0` (triggers lockout) | `+8.5` | `Port scan` |
| `Port 80 open` | `+9.2` (finds vuln) | `-4.0` | `+0.5` | `Check web app` |

When the agent sees `Host discovered`, it looks up that row, sees `Port scan` has the highest score (`+8.5`), and picks it (unless epsilon-greedy triggers a random exploration move). If brute-forcing SSH keeps returning a `-5` penalty for getting blocked, that cell drops and the agent stops picking it.

At the start, the Q-table is full of zeros. As the agent moves around and collects rewards, it updates each cell using two settings:

- **Learning rate (`alpha`)**: how fast new experience overwrites old estimates (`0` means never update, `1` means replace completely).
- **Discount factor (`gamma`)**: how much the agent cares about future rewards versus immediate rewards (near `0` is short-sighted, near `1` plans far ahead).

The defining feature of Q-Learning is that it is **off-policy**: when updating the score for the current move, Q-Learning assumes that from the next state onward, the agent will always pick the **single best possible action** in the Q-table, even if during training it actually takes a random exploratory step.

Because of that optimistic assumption, Q-Learning converges toward the **shortest, highest-reward optimal path**, even if that path runs right along a risky edge.

## SARSA (State-Action-Reward-State-Action)

**SARSA** uses the same Q-table idea and the same `alpha` and `gamma` settings. Its name comes from the five pieces it uses for each update:

1. Current **State** (`S`)
2. **Action** taken (`A`)
3. **Reward** received (`R`)
4. Next **State** (`S'`)
5. Next **Action** actually chosen (`A'`)

The defining feature of SARSA is that it is **on-policy**: instead of assuming it will take the best possible next move, SARSA updates the table using the **action it actually picks next** (including random exploration moves).

### Q-Learning vs. SARSA: the cliff example

Imagine an agent walking from Start to Goal along the edge of a cliff where falling gives a `-100` penalty, and every normal step costs `-1`:

- **Q-Learning (off-policy)** learns the shortest path right along the cliff edge. Its update rule assumes it will never make a random mistake once trained, so during training with random exploration it falls off the cliff more often, while learning the fastest final route.
- **SARSA (on-policy)** accounts for the fact that its own random exploration steps might push it off the cliff. It learns a slightly longer, safer path further away from the edge.

| Property | Q-Learning | SARSA |
|---|---|---|
| Policy type | Off-policy (learns about the best action regardless of exploration) | On-policy (learns about the policy it is actually following) |
| Next-step update uses | Best possible next action (`max` in Q-table) | Actual next action chosen (`A'`) |
| Behavior near big penalties | Aggressive: finds the shortest optimal path | Cautious: prefers a safer path while exploring |
| Best fit | Simulated environments where training mistakes are cheap | Real-world or safety-sensitive setups where mistakes during learning are costly |

When there are too many states to fit in a table (such as video frames or complex network states), a neural network replaces the Q-table to estimate Q-values. That combination is called a **Deep Q-Network (DQN)**.

## RL and Security

- **Reward hacking**: an RL agent optimizes the exact reward number you give it, not what you meant. If a security bot gets rewarded for "zero alerts", it might learn to disable logging or drop all traffic instead of stopping attacks.
- **Environment manipulation and poisoning**: an attacker who can tamper with the state or reward signal an RL agent sees can steer the agent into taking harmful actions or ignoring specific traffic.
- **RLHF in LLMs**: modern chat models use RL (often PPO or related methods) to reward helpful, safe answers and penalize harmful ones. Jailbreaks and prompt injections try to steer the model into regions where those safety rewards break down.
